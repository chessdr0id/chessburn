from __future__ import annotations

import curses
import textwrap
import time
from pathlib import Path
from typing import Any

from core import adb, catalog, detection, fastboot, installer, package, recovery


def _key_char(key: Any) -> str:
    if isinstance(key, str):
        return key
    try:
        return chr(key)
    except (TypeError, ValueError):
        return ""


def _is_enter(key: Any) -> bool:
    return key == curses.KEY_ENTER or _key_char(key) in ("\n", "\r")


def _format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size} B"


class TuiApp:
    def __init__(self, api_url: str = catalog.DEFAULT_API_URL) -> None:
        self.api_url = api_url
        self.stdscr: Any = None
        self.has_colors = False

        self.screen = "main"
        self.menu_index = 0
        self.recovery_index = 0
        self.adb_index = 0
        self.fastboot_index = 0
        self.guide_scroll = 0
        self.guides_return = "main"

        self.catalog: catalog.Catalog | None = None
        self.detection = detection.Detection()
        self.selected_package: package.PackageInfo | None = None
        self.target_serial: str | None = None
        self.device_state = "Waiting for device check."
        self.output = ""

        self.status = "Ready."
        self.status_kind = "info"
        self.guide_sections = recovery.guide_sections()

    def run(self) -> None:
        curses.wrapper(self._run)

    def _run(self, stdscr: Any) -> None:
        self.stdscr = stdscr
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        stdscr.keypad(True)
        self._init_colors()
        self.refresh_devices(silent=True)
        self._draw()

        while True:
            try:
                key = stdscr.get_wch()
            except curses.error:
                continue
            if key == curses.KEY_RESIZE:
                self._draw()
                continue
            if self._handle_key(key):
                break

    def _init_colors(self) -> None:
        if not curses.has_colors():
            self.has_colors = False
            return
        self.has_colors = True
        curses.start_color()
        try:
            curses.use_default_colors()
            background = -1
        except curses.error:
            background = curses.COLOR_BLACK
        try:
            curses.init_pair(1, curses.COLOR_CYAN, background)
            curses.init_pair(2, curses.COLOR_RED, background)
            curses.init_pair(3, curses.COLOR_GREEN, background)
            curses.init_pair(4, curses.COLOR_YELLOW, background)
        except curses.error:
            self.has_colors = False

    def _color(self, name: str) -> int:
        if not self.has_colors:
            return 0
        pair = {"accent": 1, "error": 2, "ok": 3, "warning": 4}.get(name)
        if pair:
            try:
                return curses.color_pair(pair)
            except curses.error:
                return 0
        return 0

    def set_status(self, message: str, kind: str = "info") -> None:
        self.status = message
        self.status_kind = kind

    def _safe_add(self, y: int, x: int, text: str, attr: int = 0, max_width: int | None = None) -> None:
        if self.stdscr is None or not text:
            return
        height, width = self.stdscr.getmaxyx()
        if y < 0 or y >= height or x < 0 or x >= width:
            return
        limit = max_width if max_width is not None else width - x - 1
        if limit <= 0:
            return
        try:
            self.stdscr.addnstr(y, x, text, limit, attr)
        except curses.error:
            pass

    def _draw(self) -> None:
        if self.stdscr is None:
            return
        try:
            self.stdscr.erase()
            height, width = self.stdscr.getmaxyx()
            if height < 18 or width < 60:
                self._safe_add(0, 0, "chessburn-tui: terminal too small (need 60x18)", curses.A_BOLD, width - 1)
                self._safe_add(1, 0, "Press q to quit.", 0, width - 1)
                self.stdscr.refresh()
                return
            self._draw_header(width)
            if self.screen == "main":
                self._draw_main(height, width)
            elif self.screen == "confirm":
                self._draw_confirm(height, width)
            elif self.screen == "recovery":
                self._draw_recovery(height, width)
            elif self.screen == "guides":
                self._draw_guides(height, width)
            self._draw_status(height, width)
            self._draw_footer(height, width)
            self.stdscr.refresh()
        except curses.error:
            pass

    def _draw_header(self, width: int) -> None:
        title = f" chessburn-tui 0.1  |  {self._screen_title()}"
        line = title[: max(0, width - 1)].ljust(max(0, width - 1))
        self._safe_add(0, 0, line, curses.A_REVERSE | curses.A_BOLD, width - 1)

    def _screen_title(self) -> str:
        return {
            "main": "Package and device",
            "confirm": "Confirm installation",
            "recovery": "Recovery and sideload",
            "guides": "Guides",
        }.get(self.screen, self.screen)

    def _draw_status(self, height: int, width: int) -> None:
        attr = self._color(self.status_kind) if self.status_kind in ("error", "ok") else 0
        if self.status_kind == "info":
            attr = self._color("accent")
        self._safe_add(height - 2, 0, self.status.replace("\n", " "), attr, width - 1)

    def _draw_footer(self, height: int, width: int) -> None:
        hints = {
            "main": "Up/Down select  Enter run  r refresh  g guides  q quit",
            "confirm": "Enter continue  Esc back  r refresh  g guides  q quit",
            "recovery": "Up/Down select  Enter run  Esc back  g guides  q quit",
            "guides": "Up/Down/PgUp/PgDn scroll  Esc/q back",
        }.get(self.screen, "")
        line = hints[: max(0, width - 1)].ljust(max(0, width - 1))
        self._safe_add(height - 1, 0, line, curses.A_REVERSE, width - 1)

    def _menu_lines_start(self, height: int) -> int:
        return min(7, max(3, height // 3))

    def _draw_main(self, height: int, width: int) -> None:
        adb_count = len(self.detection.adb_devices)
        fb_count = len(self.detection.fastboot_devices)
        catalog_text = "not loaded" if self.catalog is None else f"{len(self.catalog.devices)} device(s)"
        self._safe_add(2, 2, f"ADB: {adb_count}   Fastboot: {fb_count}   Catalog: {catalog_text}", curses.A_BOLD, width - 4)

        lines: list[str] = []
        adb_device = self._selected_adb_device()
        fb_device = self._selected_fastboot_device()
        if adb_device:
            lines.append(f"Selected ADB: {adb_device.label}")
        if fb_device:
            lines.append(f"Selected fastboot: {fb_device.label}")
        if self.selected_package:
            lines.append(f"Selected package: {self.selected_package.filename}")
        if self.detection.errors and not self.detection.has_any_device:
            lines.extend(self.detection.errors)

        y = 4
        for line in lines:
            for chunk in textwrap.wrap(line, width=max(20, width - 4)) or [line]:
                if y >= self._menu_lines_start(height):
                    break
                self._safe_add(y, 2, chunk, self._color("warning") if "not found" in chunk else 0, width - 4)
                y += 1

        start_y = self._menu_lines_start(height)
        actions = self._main_actions()
        self.menu_index %= len(actions)
        for index, (_action, label) in enumerate(actions):
            y = start_y + index
            if y >= height - 2:
                break
            selected = index == self.menu_index
            prefix = "> " if selected else "  "
            attr = curses.A_REVERSE | curses.A_BOLD if selected else 0
            self._safe_add(y, 2, prefix + label, attr, width - 4)

    def _main_actions(self) -> list[tuple[str, str]]:
        adb_device = self._selected_adb_device()
        fb_device = self._selected_fastboot_device()
        adb_label = adb_device.label if adb_device else "(none)"
        fb_label = fb_device.label if fb_device else "(none)"
        return [
            ("refresh", "Refresh devices"),
            ("cycle_adb", f"ADB device: {adb_label}"),
            ("cycle_fastboot", f"Fastboot device: {fb_label}"),
            ("choose", "Choose ZIP package..."),
            ("download", "Download latest package for ADB device"),
            ("fb_recovery", "Fastboot: reboot selected to recovery"),
            ("fb_system", "Fastboot: reboot selected to Android"),
            ("guides", "Guides"),
            ("quit", "Quit"),
        ]

    def _draw_confirm(self, height: int, width: int) -> None:
        info = self.selected_package
        y = 2
        if info:
            details = [
                f"Package: {info.filename}",
                f"Size: {_format_size(info.size)}",
                f"SHA-256: {info.sha256 or 'not computed'}",
                f"Target: {self._target_label() or '(none)'}",
            ]
        else:
            details = ["No package selected.", f"Target: {self._target_label() or '(none)'}"]
        for line in details:
            for chunk in textwrap.wrap(line, width=max(20, width - 4)) or [line]:
                if y >= height - 5:
                    break
                attr = curses.A_BOLD if line.startswith("Package:") else 0
                self._safe_add(y, 2, chunk, attr, width - 4)
                y += 1
        y += 1
        if not info:
            self._safe_add(y, 2, "Go back and choose or download a package.", self._color("error"), width - 4)
        elif not self.target_serial:
            self._safe_add(y, 2, "No ADB target selected. Go back and refresh/select a device.", self._color("error"), width - 4)
        else:
            self._safe_add(y, 2, "Press Enter to continue to recovery.", self._color("accent"), width - 4)

    def _draw_recovery(self, height: int, width: int) -> None:
        y = 2
        lines = [
            f"Package: {self.selected_package.filename if self.selected_package else '(none)'}",
            f"Target: {self._target_label() or '(none)'}",
            f"State: {self.device_state}",
        ]
        for line in lines:
            for chunk in textwrap.wrap(line, width=max(20, width - 4)) or [line]:
                if y >= height - 8:
                    break
                self._safe_add(y, 2, chunk, curses.A_BOLD if line.startswith("Package:") else 0, width - 4)
                y += 1

        actions = ["Check sideload", "Install now", "Guides", "Back"]
        self.recovery_index %= len(actions)
        start_y = min(y + 1, height - 6)
        for index, label in enumerate(actions):
            row = start_y + index
            if row >= height - 2:
                break
            selected = index == self.recovery_index
            prefix = "> " if selected else "  "
            attr = curses.A_REVERSE | curses.A_BOLD if selected else 0
            self._safe_add(row, 2, prefix + label, attr, width - 4)

        if self.output:
            output_y = start_y + len(actions) + 1
            if output_y < height - 2:
                self._safe_add(output_y, 2, "Sideload output:", curses.A_BOLD, width - 4)
                output_y += 1
                cleaned = self.output.strip()
                for chunk in textwrap.wrap(cleaned, width=max(20, width - 4))[: max(0, height - 2 - output_y)]:
                    self._safe_add(output_y, 2, chunk, 0, width - 4)
                    output_y += 1

    def _guide_lines(self, width: int) -> list[tuple[str, str]]:
        result: list[tuple[str, str]] = []
        for section in self.guide_sections:
            if result:
                result.append(("", "body"))
            result.append((section.title, "heading"))
            for line in section.lines:
                chunks = textwrap.wrap(line, width=max(20, width - 6)) or [line]
                result.append((" - " + chunks[0], "body"))
                for chunk in chunks[1:]:
                    result.append(("   " + chunk, "body"))
        return result

    def _draw_guides(self, height: int, width: int) -> None:
        lines = self._guide_lines(width)
        visible = max(1, height - 4)
        max_scroll = max(0, len(lines) - visible)
        self.guide_scroll = max(0, min(self.guide_scroll, max_scroll))
        for offset in range(visible):
            index = self.guide_scroll + offset
            if index >= len(lines):
                break
            text, kind = lines[index]
            attr = curses.A_BOLD | self._color("accent") if kind == "heading" else 0
            self._safe_add(2 + offset, 2, text, attr, width - 4)

    def _selected_adb_device(self) -> adb.AdbDevice | None:
        devices = self.detection.adb_devices
        if not devices:
            return None
        self.adb_index %= len(devices)
        return devices[self.adb_index]

    def _selected_fastboot_device(self) -> fastboot.FastbootDevice | None:
        devices = self.detection.fastboot_devices
        if not devices:
            return None
        self.fastboot_index %= len(devices)
        return devices[self.fastboot_index]

    def _target_label(self) -> str | None:
        if not self.target_serial:
            return None
        device = self.detection.adb_device(self.target_serial)
        return device.label if device else self.target_serial

    def _handle_key(self, key: Any) -> bool:
        if self.screen == "guides":
            self._handle_guides_key(key)
            return False
        if key in ("q", "Q"):
            return True
        if key in ("g", "G", "?"):
            self._open_guides()
            return False
        if self.screen == "main":
            return self._handle_main_key(key)
        if self.screen == "confirm":
            self._handle_confirm_key(key)
        elif self.screen == "recovery":
            self._handle_recovery_key(key)
        return False

    def _handle_main_key(self, key: Any) -> bool:
        actions = self._main_actions()
        self.menu_index %= len(actions)
        char = _key_char(key)
        if key == curses.KEY_UP or char == "k":
            self.menu_index = (self.menu_index - 1) % len(actions)
            self._draw()
        elif key == curses.KEY_DOWN or char == "j":
            self.menu_index = (self.menu_index + 1) % len(actions)
            self._draw()
        elif _is_enter(key) or char == " ":
            action = actions[self.menu_index][0]
            return self._run_main_action(action)
        elif char == "r":
            self.refresh_devices()
            self._draw()
        return False

    def _handle_confirm_key(self, key: Any) -> None:
        char = _key_char(key)
        if _is_enter(key):
            self._continue_to_recovery()
        elif key == curses.KEY_BACKSPACE or char in ("\x1b", "b", "B"):
            self.screen = "main"
            self._draw()
        elif char == "r":
            self.refresh_devices()
            self._draw()

    def _handle_recovery_key(self, key: Any) -> None:
        char = _key_char(key)
        if key == curses.KEY_UP or char == "k":
            self.recovery_index = (self.recovery_index - 1) % 4
            self._draw()
        elif key == curses.KEY_DOWN or char == "j":
            self.recovery_index = (self.recovery_index + 1) % 4
            self._draw()
        elif _is_enter(key) or char == " ":
            self._run_recovery_action(self.recovery_index)
        elif char in ("c", "C"):
            self.check_sideload()
        elif char in ("i", "I"):
            self._install_now()
        elif key == curses.KEY_BACKSPACE or char in ("\x1b", "b", "B"):
            self.screen = "confirm"
            self._draw()

    def _handle_guides_key(self, key: Any) -> None:
        char = _key_char(key)
        height, width = self.stdscr.getmaxyx()
        visible = max(1, height - 4)
        lines = self._guide_lines(width)
        max_scroll = max(0, len(lines) - visible)
        if key == curses.KEY_UP or char == "k":
            self.guide_scroll = max(0, self.guide_scroll - 1)
        elif key == curses.KEY_DOWN or char == "j":
            self.guide_scroll = min(max_scroll, self.guide_scroll + 1)
        elif key == curses.KEY_PPAGE:
            self.guide_scroll = max(0, self.guide_scroll - visible)
        elif key == curses.KEY_NPAGE or char == " ":
            self.guide_scroll = min(max_scroll, self.guide_scroll + visible)
        elif key == curses.KEY_HOME:
            self.guide_scroll = 0
        elif key == curses.KEY_END:
            self.guide_scroll = max_scroll
        elif key == curses.KEY_BACKSPACE or char in ("\x1b", "q", "Q", "b", "B"):
            self.screen = self.guides_return
            self._draw()
            return
        self._draw()

    def _run_main_action(self, action: str) -> bool:
        if action == "refresh":
            self.refresh_devices()
            self._draw()
        elif action == "cycle_adb":
            if self.detection.adb_devices:
                self.adb_index = (self.adb_index + 1) % len(self.detection.adb_devices)
                device = self._selected_adb_device()
                if device:
                    self.set_status(f"Selected ADB device: {device.label}")
            else:
                self.set_status("No ADB devices detected.", "error")
            self._draw()
        elif action == "cycle_fastboot":
            if self.detection.fastboot_devices:
                self.fastboot_index = (self.fastboot_index + 1) % len(self.detection.fastboot_devices)
                device = self._selected_fastboot_device()
                if device:
                    self.set_status(f"Selected fastboot device: {device.label}")
            else:
                self.set_status("No fastboot devices detected.", "error")
            self._draw()
        elif action == "choose":
            self._choose_package()
        elif action == "download":
            self._download_latest()
        elif action == "fb_recovery":
            self._fastboot_reboot("recovery")
        elif action == "fb_system":
            self._fastboot_reboot("system")
        elif action == "guides":
            self._open_guides()
        elif action == "quit":
            return True
        return False

    def _open_guides(self) -> None:
        self.guides_return = self.screen
        self.guide_scroll = 0
        self.screen = "guides"
        self._draw()

    def refresh_devices(self, silent: bool = False) -> None:
        if not silent:
            self.set_status("Detecting ADB and fastboot devices...")
            self._draw()
        try:
            self.detection = detection.detect()
        except Exception as exc:
            self.detection = detection.Detection(errors=(str(exc),))
        if self.detection.adb_devices:
            self.adb_index %= len(self.detection.adb_devices)
        else:
            self.adb_index = 0
        if self.detection.fastboot_devices:
            self.fastboot_index %= len(self.detection.fastboot_devices)
        else:
            self.fastboot_index = 0
        if not self.detection.has_any_device and self.detection.errors:
            self.set_status(self.detection.errors[0], "error")
        elif not silent:
            self.set_status(
                f"Detection complete: {len(self.detection.adb_devices)} ADB, "
                f"{len(self.detection.fastboot_devices)} fastboot."
            )

    def _ensure_catalog(self) -> catalog.Catalog:
        if self.catalog is None:
            self.set_status("Loading device catalog...")
            self._draw()
            self.catalog = catalog.fetch_catalog(self.api_url)
            self.set_status(f"Catalog loaded: {len(self.catalog.devices)} device(s).", "ok")
        return self.catalog

    def _choose_package(self) -> None:
        path = self._prompt("ZIP path: ")
        if path is None:
            self.set_status("Package selection cancelled.")
            self._draw()
            return
        path = path.strip().strip('"').strip("'")
        if not path:
            self.set_status("No path entered.", "error")
            self._draw()
            return
        info = package.inspect_package(Path(path).expanduser())
        if not info.valid:
            self.set_status(info.error or "Invalid ZIP package.", "error")
            self._draw()
            return
        self.selected_package = info
        device = self._selected_adb_device()
        self.target_serial = device.serial if device else None
        self.set_status(f"Selected package: {info.filename}", "ok")
        self.screen = "confirm"
        self._draw()

    def _download_latest(self) -> None:
        device = self._selected_adb_device()
        if not device:
            self.set_status("No ADB device selected. Connect a device and refresh.", "error")
            self._draw()
            return
        if device.state != "device":
            self.set_status(
                f"ADB device {device.serial} is in '{device.state}' state. "
                "Need Android with USB debugging for automatic download.",
                "error",
            )
            self._draw()
            return
        try:
            catalog_data = self._ensure_catalog()
            self.set_status(f"Reading properties from {device.serial}...")
            self._draw()
            props = adb.get_props(device.serial)
            matched = catalog_data.match_props(props)
            if not matched:
                codename = props.get("ro.product.device", "unknown")
                raise catalog.CatalogError(f"Connected device '{codename}' was not found in the catalog.")
            if not matched.releases:
                self.set_status(f"Loading releases for {matched.name}...")
                self._draw()
                matched = catalog.fetch_device(matched)
            release = matched.latest
            if not release:
                raise catalog.CatalogError(f"No release is available for {matched.id}.")
            package_file = release.system_package
            if not package_file:
                raise catalog.CatalogError(f"No package is listed for {matched.id}.")

            last_draw = {"time": 0.0, "percent": -1}

            def progress(done: int, total: int | None) -> None:
                if total:
                    percent = int(done * 100 / total)
                    message = f"Downloading {package_file.name}: {percent}%"
                    if percent == last_draw["percent"] and time.monotonic() - last_draw["time"] < 0.15:
                        return
                    last_draw["percent"] = percent
                else:
                    message = f"Downloading {package_file.name}: {done / (1024 * 1024):.1f} MiB"
                last_draw["time"] = time.monotonic()
                self.set_status(message)
                self._draw()

            path = catalog.download_release(matched, release, progress=progress)
            info = package.inspect_package(path)
            if not info.valid:
                raise package.PackageError(info.error or "Downloaded package is not valid.")
            self.selected_package = info
            self.target_serial = device.serial
            self.set_status(f"Downloaded {release.version} for {matched.name}.", "ok")
            self.screen = "confirm"
            self._draw()
        except Exception as exc:
            self.set_status(str(exc), "error")
            self._draw()

    def _continue_to_recovery(self) -> None:
        if not self.selected_package:
            self.set_status("Choose or download a package first.", "error")
            self._draw()
            return
        if not self.target_serial:
            self.set_status("No ADB target selected. Go back and select a device.", "error")
            self._draw()
            return
        self.screen = "recovery"
        self.recovery_index = 0
        self.device_state = "Checking device state..."
        self.output = ""
        self._draw()
        self.check_sideload()

    def check_sideload(self) -> None:
        if not self.target_serial:
            self.device_state = "No target device selected."
            self.set_status(self.device_state, "error")
            self._draw()
            return
        self.set_status("Checking ADB and fastboot state...")
        self._draw()
        try:
            result = detection.detect()
            self.detection = result
            fastboot_device = result.fastboot_device(self.target_serial)
            adb_device = result.adb_device(self.target_serial)
            if fastboot_device:
                self.device_state = f"Fastboot: {fastboot_device.label}"
                self.set_status(
                    f"Device {self.target_serial} is in fastboot. Reboot it to recovery or Android first.",
                    "error",
                )
            elif not adb_device:
                self.device_state = "Not visible over ADB."
                self.set_status("Device not detected in sideload mode.", "error")
            elif adb_device.state == "sideload":
                self.device_state = f"ADB state: {adb_device.state}"
                self.set_status("Device is in sideload mode. Ready to install.", "ok")
            else:
                self.device_state = f"ADB state: {adb_device.state}"
                self.set_status(
                    f"Device is in '{adb_device.state}' state. Enter ADB sideload mode in recovery first.",
                    "error",
                )
        except Exception as exc:
            self.device_state = "Check failed."
            self.set_status(str(exc), "error")
        self._draw()

    def _run_recovery_action(self, index: int) -> None:
        if index == 0:
            self.check_sideload()
        elif index == 1:
            self._install_now()
        elif index == 2:
            self._open_guides()
        elif index == 3:
            self.screen = "confirm"
            self._draw()

    def _install_now(self) -> None:
        if not self.selected_package or not self.target_serial:
            self.set_status("Package or target device is missing.", "error")
            self._draw()
            return
        self.output = ""
        self.set_status("Running adb sideload. Keep the device connected and wait...")
        self._draw()
        try:
            result = installer.install_package(
                self.target_serial,
                self.selected_package.path,
                timeout=900,
            )
            self.output = result.output
            self.device_state = "Sideload command finished."
            self.set_status(
                "ADB sideload finished. Check the device screen to verify the result.",
                "ok",
            )
        except Exception as exc:
            self.device_state = "Sideload failed."
            self.set_status(str(exc), "error")
        self._draw()

    def _fastboot_reboot(self, target: str) -> None:
        device = self._selected_fastboot_device()
        if not device:
            self.set_status("No fastboot device detected. Refresh devices first.", "error")
            self._draw()
            return
        label = "recovery" if target == "recovery" else "Android"
        if not self._confirm(
            "Reboot from fastboot",
            [f"Reboot {device.serial} to {label}?", "", "Keep the device connected."],
        ):
            self.set_status("Reboot cancelled.")
            self._draw()
            return
        self.set_status(f"Rebooting {device.serial} from fastboot to {label}...")
        self._draw()
        try:
            fastboot.reboot(device.serial, target)
            time.sleep(1.2)
            self.refresh_devices(silent=True)
            self.set_status(f"Reboot command sent for {device.serial}.", "ok")
        except Exception as exc:
            message = str(exc)
            if target == "recovery":
                message += " If unsupported, select Recovery mode using the bootloader volume keys. See Guides."
            self.set_status(message, "error")
        self._draw()

    def _confirm(self, title: str, lines: list[str]) -> bool:
        height, width = self.stdscr.getmaxyx()
        inner_width = max([len(title)] + [len(line) for line in lines] + [len("Press y to confirm, n or Esc to cancel.")]) + 4
        box_width = min(max(44, inner_width), max(20, width - 4))
        wrapped: list[str] = []
        for line in lines:
            wrapped.extend(textwrap.wrap(line, width=max(10, box_width - 4)) or [""])
        box_height = len(wrapped) + 6
        y = max(0, (height - box_height) // 2)
        x = max(0, (width - box_width) // 2)
        self._draw()
        border = "+" + "-" * (box_width - 2) + "+"
        self._safe_add(y, x, border, curses.A_BOLD, box_width)
        title_line = "| " + title[: max(0, box_width - 4)].ljust(box_width - 4) + " |"
        self._safe_add(y + 1, x, title_line, curses.A_BOLD, box_width)
        self._safe_add(y + 2, x, border, curses.A_BOLD, box_width)
        for offset, line in enumerate(wrapped):
            content = "| " + line[: max(0, box_width - 4)].ljust(box_width - 4) + " |"
            self._safe_add(y + 3 + offset, x, content, 0, box_width)
        self._safe_add(y + 3 + len(wrapped), x, border, curses.A_BOLD, box_width)
        hint = "Press y to confirm, n or Esc to cancel."
        hint_line = "| " + hint[: max(0, box_width - 4)].ljust(box_width - 4) + " |"
        self._safe_add(y + 4 + len(wrapped), x, hint_line, 0, box_width)
        self._safe_add(y + 5 + len(wrapped), x, border, curses.A_BOLD, box_width)
        self.stdscr.refresh()
        while True:
            try:
                key = self.stdscr.get_wch()
            except curses.error:
                continue
            if key == curses.KEY_RESIZE:
                continue
            char = _key_char(key)
            if char in ("y", "Y"):
                return True
            if char in ("n", "N", "\x1b", "q", "Q"):
                return False

    def _prompt(self, label: str) -> str | None:
        buffer: list[str] = []
        height, width = self.stdscr.getmaxyx()
        try:
            curses.curs_set(1)
        except curses.error:
            pass
        try:
            while True:
                text = label + "".join(buffer)
                visible = text[-(max(1, width - 2)) :]
                try:
                    self.stdscr.move(height - 2, 0)
                    self.stdscr.clrtoeol()
                except curses.error:
                    pass
                self._safe_add(height - 2, 0, visible, curses.A_BOLD, width - 1)
                cursor_col = min(len(visible), width - 2)
                try:
                    self.stdscr.move(height - 2, cursor_col)
                except curses.error:
                    pass
                self.stdscr.refresh()
                try:
                    key = self.stdscr.get_wch()
                except curses.error:
                    continue
                if key == curses.KEY_RESIZE:
                    height, width = self.stdscr.getmaxyx()
                    continue
                if _is_enter(key):
                    return "".join(buffer)
                if key == 27 or _key_char(key) == "\x1b":
                    return None
                if key in (curses.KEY_BACKSPACE, 127, 8) or _key_char(key) == "\b":
                    if buffer:
                        buffer.pop()
                    continue
                char = _key_char(key)
                if char == "\x15":
                    buffer.clear()
                    continue
                if char and char.isprintable():
                    buffer.append(char)
        finally:
            try:
                curses.curs_set(0)
            except curses.error:
                pass
