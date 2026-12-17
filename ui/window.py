from __future__ import annotations

import json
import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, TypeVar

from core import adb, catalog as catalog_mod, detection as detection_mod, fastboot, installer, package
from .guides import GuidesWindow
from .pages import ConfirmPage, RecoveryPage, StartPage
from .styles import apply_theme


T = TypeVar("T")


def _settings_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "chessburn" / "settings.json"


def _load_dark_preference() -> bool:
    try:
        data = json.loads(_settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return data.get("dark_mode") is True if isinstance(data, dict) else False


def _save_dark_preference(enabled: bool) -> None:
    path = _settings_path()
    data: dict = {}
    try:
        existing = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(existing, dict):
            data = existing
    except (OSError, ValueError):
        pass
    data["dark_mode"] = enabled
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


class ChessburnApp(tk.Tk):
    def __init__(self, api_url: str = catalog_mod.DEFAULT_API_URL) -> None:
        super().__init__()
        self.dark_mode = _load_dark_preference()
        apply_theme(self, dark=self.dark_mode)
        self.title("chessburn 0.1 by bangkkuser")
        self.geometry("780x780")
        self.minsize(700, 740)
        self._icon_image: tk.PhotoImage | None = None
        icon_path = Path(__file__).resolve().parent.parent / "assets" / "icon.png"
        if icon_path.is_file():
            try:
                self._icon_image = tk.PhotoImage(file=str(icon_path))
                self.iconphoto(True, self._icon_image)
            except tk.TclError:
                self._icon_image = None

        self.api_url = api_url
        self.catalog: catalog_mod.Catalog | None = None
        self.detection: detection_mod.Detection | None = None
        self.selected_package: package.PackageInfo | None = None
        self.target_serial: str | None = None

        self._detecting = False
        self._catalog_loading = False
        self._checking_sideload = False
        self._installing = False
        self._fastboot_working = False
        self._current_page_name = ""
        self._guides_window: GuidesWindow | None = None
        self._ui_queue: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()

        footer = ttk.Frame(self, padding=(28, 8))
        footer.pack(side="bottom", fill="x")
        self.step_var = tk.StringVar(value="")
        ttk.Label(footer, textvariable=self.step_var, style="Step.TLabel").pack(side="left")
        ttk.Label(footer, text="chessburn 0.1", style="Step.TLabel").pack(side="right")
        self.theme_var = tk.StringVar(value="Light mode" if self.dark_mode else "Dark mode")
        self.theme_button = ttk.Button(
            footer,
            textvariable=self.theme_var,
            command=self.toggle_dark_mode,
        )
        self.theme_button.pack(side="right", padx=(0, 12))
        self.guides_button = ttk.Button(footer, text="Guides", command=self.show_guides)
        self.guides_button.pack(side="right", padx=(0, 12))

        self.container = ttk.Frame(self)
        self.container.pack(side="top", fill="both", expand=True)

        self.start_page = StartPage(self.container, self)
        self.confirm_page = ConfirmPage(self.container, self)
        self.recovery_page = RecoveryPage(self.container, self)
        self.pages = {
            "start": self.start_page,
            "confirm": self.confirm_page,
            "recovery": self.recovery_page,
        }
        self.after(50, self._drain_ui_queue)
        self.show_page("start")

    def show_guides(self) -> None:
        window = self._guides_window
        if window is not None:
            try:
                if window.winfo_exists():
                    window.lift()
                    window.focus_set()
                    return
            except tk.TclError:
                pass
        self._guides_window = GuidesWindow(self, dark=self.dark_mode)

    def toggle_dark_mode(self) -> None:
        self.dark_mode = not self.dark_mode
        apply_theme(self, dark=self.dark_mode)
        self.theme_var.set("Light mode" if self.dark_mode else "Dark mode")
        _save_dark_preference(self.dark_mode)
        window = self._guides_window
        if window is not None:
            try:
                if window.winfo_exists():
                    window.set_dark(self.dark_mode)
            except tk.TclError:
                pass

    def show_page(self, name: str) -> None:
        page = self.pages[name]
        if self._current_page_name:
            self.pages[self._current_page_name].pack_forget()
        page.pack(fill="both", expand=True)
        self._current_page_name = name
        self.step_var.set(f"Step {page.step_number} of 3  •  {page.step_name}")
        page.on_show()

    def _post(self, callback: Callable[[], None]) -> None:
        self._ui_queue.put(callback)

    def _drain_ui_queue(self) -> None:
        while True:
            try:
                callback = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            callback()
        self.after(50, self._drain_ui_queue)

    def _run_task(
        self,
        work: Callable[[], T],
        success: Callable[[T], None],
        error: Callable[[Exception], None],
    ) -> None:
        def runner() -> None:
            try:
                result = work()
            except Exception as exc:
                self._post(lambda exc=exc: error(exc))
            else:
                self._post(lambda result=result: success(result))

        threading.Thread(target=runner, daemon=True).start()

    def refresh_devices_async(self) -> None:
        if self._detecting:
            return
        self._detecting = True
        self.start_page.set_devices_loading()

        def success(result: detection_mod.Detection) -> None:
            self._detecting = False
            self.detection = result
            self.start_page.update_devices(result)
            if self.target_serial:
                device = result.adb_device(self.target_serial)
                self.confirm_page.update_target(device.label if device else None)

        def error(exc: Exception) -> None:
            self._detecting = False
            self.start_page.set_status(str(exc), error=True)

        self._run_task(detection_mod.detect, success, error)

    def load_catalog_async(self) -> None:
        if self.catalog is not None:
            self.start_page.update_catalog(self.catalog)
            return
        if self._catalog_loading:
            return
        self._catalog_loading = True
        self.start_page.set_catalog_loading()

        def success(result: catalog_mod.Catalog) -> None:
            self._catalog_loading = False
            self.catalog = result
            self.start_page.update_catalog(result)

        def error(exc: Exception) -> None:
            self._catalog_loading = False
            self.catalog = None
            self.start_page.set_catalog_error(str(exc))

        self._run_task(lambda: catalog_mod.fetch_catalog(self.api_url), success, error)

    def choose_package_dialog(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Choose ZIP package",
            filetypes=[("ZIP packages", "*.zip"), ("All files", "*.*")],
        )
        if path:
            self.select_package_async(path)

    def select_package_async(self, path: str, serial: str | None = None) -> None:
        target = serial or self.start_page.selected_serial()
        if not target:
            self.start_page.set_status(
                "Select a connected ADB device before choosing a package.",
                error=True,
            )
            return
        self.target_serial = target
        self.start_page.set_busy(True, "Checking the ZIP package and SHA-256...")

        def work() -> package.PackageInfo:
            info = package.inspect_package(path)
            if not info.valid:
                raise package.PackageError(info.error or "The selected package is not valid.")
            return info

        def success(info: package.PackageInfo) -> None:
            self.start_page.set_busy(False, "Package selected.")
            self.selected_package = info
            self.start_page.set_file(info)
            self._show_confirm()

        def error(exc: Exception) -> None:
            self.start_page.set_busy(False, str(exc), error=True)

        self._run_task(work, success, error)

    def download_latest_async(self) -> None:
        serial = self.start_page.selected_serial()
        if not serial:
            self.start_page.set_status("Select a connected ADB device first.", error=True)
            return
        if not self.catalog or not self.catalog.devices:
            self.start_page.set_status("The device catalog is not available.", error=True)
            return
        catalog_data = self.catalog
        self.target_serial = serial
        self.start_page.set_busy(True, "Looking up the connected device in the catalog...")

        def work() -> tuple[catalog_mod.CatalogDevice, catalog_mod.Release, package.PackageInfo]:
            props = adb.get_props(serial)
            device = catalog_data.match_props(props)
            if not device:
                codename = props.get("ro.product.device", "unknown")
                raise catalog_mod.CatalogError(
                    f"Connected device '{codename}' was not found in the catalog."
                )
            if not device.releases:
                self._post(
                    lambda: self.start_page.set_status(
                        f"Loading releases for {device.name}..."
                    )
                )
                device = catalog_mod.fetch_device(device)
            release = device.latest
            if not release:
                raise catalog_mod.CatalogError(f"No release is available for {device.id}.")
            catalog_file = release.system_package
            if not catalog_file:
                raise catalog_mod.CatalogError(f"No package is listed for {device.id}.")

            def progress(done: int, total: int | None) -> None:
                name = catalog_file.name
                if total:
                    percent = int(done * 100 / total)
                    message = f"Downloading {name}: {percent}%"
                else:
                    message = f"Downloading {name}: {done / (1024 * 1024):.1f} MiB"
                self._post(lambda message=message: self.start_page.set_status(message))

            path = catalog_mod.download_release(device, release, progress)
            info = package.inspect_package(path)
            if not info.valid:
                raise package.PackageError(info.error or "Downloaded package is not valid.")
            return device, release, info

        def success(result: tuple[catalog_mod.CatalogDevice, catalog_mod.Release, package.PackageInfo]) -> None:
            device, release, info = result
            self.start_page.set_busy(False)
            self.start_page.set_status(
                f"Downloaded {release.version} for {device.name}.",
                ok=True,
            )
            self.selected_package = info
            self.start_page.set_file(info)
            self._show_confirm()

        def error(exc: Exception) -> None:
            self.start_page.set_busy(False, str(exc), error=True)

        self._run_task(work, success, error)

    def _target_label(self) -> str | None:
        if self.detection and self.target_serial:
            device = self.detection.adb_device(self.target_serial)
            if device:
                return device.label
        if self.target_serial:
            return self.target_serial
        return self.start_page.selected_label()

    def _show_confirm(self) -> None:
        if not self.selected_package:
            return
        label = self._target_label()
        self.confirm_page.show_details(self.selected_package, label)
        self.show_page("confirm")

    def go_to_recovery(self) -> None:
        if not self.selected_package:
            return
        if not self.target_serial:
            serial = self.start_page.selected_serial()
            if serial:
                self.target_serial = serial
        if not self.target_serial:
            messagebox.showerror(
                "No device selected",
                "Select a connected ADB device before continuing.",
                parent=self,
            )
            return
        self.show_page("recovery")

    def check_sideload_async(self) -> None:
        if self._installing or self._checking_sideload:
            return
        if not self.target_serial:
            self.recovery_page.set_status("No target device selected.", error=True)
            return
        self._checking_sideload = True
        self.recovery_page.set_status("Checking ADB state...")

        def success(result: detection_mod.Detection) -> None:
            self._checking_sideload = False
            self.recovery_page.apply_detection(result)

        def error(exc: Exception) -> None:
            self._checking_sideload = False
            self.recovery_page.install_button.configure(state="disabled")
            self.recovery_page.fastboot_button.configure(state="disabled")
            self.recovery_page.set_status(str(exc), error=True)

        self._run_task(detection_mod.detect, success, error)

    def fastboot_reboot_async(self, target: str, serial: str | None = None) -> None:
        if self._fastboot_working:
            return
        target_serial = serial or self.start_page.selected_fastboot_serial()
        if not target_serial:
            message = "No fastboot device selected."
            self.start_page.set_status(message, error=True)
            if self._current_page_name == "recovery":
                self.recovery_page.set_status(message, error=True)
            return
        labels = {"system": "Android", "recovery": "recovery", "bootloader": "bootloader"}
        label = labels.get(target, target)
        if not messagebox.askyesno(
            "Reboot from fastboot",
            f"Reboot {target_serial} to {label}?\n\nKeep the device connected.",
            parent=self,
        ):
            return
        self._fastboot_working = True
        self.start_page.set_busy(True, f"Rebooting {target_serial} from fastboot to {label}...")
        if self._current_page_name == "recovery":
            self.recovery_page.fastboot_button.configure(state="disabled")
            self.recovery_page.set_status(
                f"Rebooting {target_serial} from fastboot to {label}..."
            )

        def work() -> str:
            return fastboot.reboot(target_serial, target)

        def success(_output: str) -> None:
            self._fastboot_working = False
            self.start_page.set_busy(False)
            self.start_page.set_status(
                f"Reboot command sent. Waiting for {target_serial} to leave fastboot...",
                ok=True,
            )
            if self._current_page_name == "recovery":
                self.recovery_page.set_status("Reboot command sent. Checking the device again...")
            self.after(1500, self._refresh_after_fastboot)

        def error(exc: Exception) -> None:
            self._fastboot_working = False
            self.start_page.set_busy(False)
            message = str(exc)
            if target == "recovery":
                message += (
                    " If fastboot reboot recovery is unsupported, select Recovery mode with the "
                    "bootloader volume keys. See Guides."
                )
            self.start_page.set_status(message, error=True)
            if self._current_page_name == "recovery":
                self.recovery_page.set_status(message, error=True)
                self.recovery_page.fastboot_button.configure(state="normal")

        self._run_task(work, success, error)

    def _refresh_after_fastboot(self) -> None:
        if self._current_page_name == "recovery":
            self.check_sideload_async()
        else:
            self.refresh_devices_async()

    def install_now_async(self) -> None:
        if self._installing:
            return
        if not self.selected_package or not self.target_serial:
            self.recovery_page.set_status("Package or target device is missing.", error=True)
            return
        self._installing = True
        self.recovery_page.set_installing(True)

        def work() -> installer.InstallResult:
            return installer.install_package(
                self.target_serial,
                self.selected_package.path,
                timeout=900,
            )

        def success(result: installer.InstallResult) -> None:
            self._installing = False
            self.recovery_page.show_result(result.output, error=False)

        def error(exc: Exception) -> None:
            self._installing = False
            self.recovery_page.set_installing(False)
            self.recovery_page.install_button.configure(state="disabled")
            self.recovery_page.set_status(str(exc), error=True)

        self._run_task(work, success, error)
