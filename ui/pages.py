from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from core import adb, catalog as catalog_mod, detection as detection_mod, package, recovery

if TYPE_CHECKING:
    from .window import ChessburnApp


def _format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size} B"


class BasePage(ttk.Frame):
    step_number = 1
    step_name = ""

    def __init__(self, parent: tk.Misc, app: "ChessburnApp") -> None:
        super().__init__(parent, padding=(28, 22))
        self.app = app
        self.status_var = tk.StringVar(value="")
        self.status_label: ttk.Label | None = None
        self._build()

    def _build(self) -> None:
        raise NotImplementedError

    def _make_status(self, parent: tk.Misc) -> ttk.Label:
        label = ttk.Label(parent, textvariable=self.status_var, style="Status.TLabel")
        self.status_label = label
        return label

    def set_status(self, text: str, error: bool = False, ok: bool = False) -> None:
        self.status_var.set(text)
        if self.status_label is not None:
            style = "Error.TLabel" if error else "Ok.TLabel" if ok else "Status.TLabel"
            self.status_label.configure(style=style)

    def on_show(self) -> None:
        pass


class StartPage(BasePage):
    step_number = 1
    step_name = "package"

    def _build(self) -> None:
        self.devices: dict[str, str] = {}
        self.fastboot_devices: dict[str, str] = {}
        self._busy = False
        self.catalog: catalog_mod.Catalog | None = None
        self.device_var = tk.StringVar(value="")
        self.fastboot_var = tk.StringVar(value="")
        self.catalog_var = tk.StringVar(value="Loading device catalog...")
        self.file_var = tk.StringVar(value="No ZIP package selected.")

        header = ttk.Frame(self)
        header.pack(fill="x")
        ttk.Label(header, text="chessburn", style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text="by bangkkuser", style="Muted.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="Choose a package, confirm the connected device, then sideload it from recovery.",
            style="Subtitle.TLabel",
            wraplength=640,
        ).pack(anchor="w", pady=(8, 0))

        package_frame = ttk.LabelFrame(self, text="1. Package", padding=16)
        package_frame.pack(fill="x", pady=(18, 10))
        ttk.Label(package_frame, textvariable=self.file_var, style="Body.TLabel", wraplength=620).pack(anchor="w")
        package_buttons = ttk.Frame(package_frame, style="Card.TFrame")
        package_buttons.pack(anchor="w", pady=(12, 0))
        self.choose_button = ttk.Button(
            package_buttons,
            text="Choose ZIP package",
            command=self.app.choose_package_dialog,
        )
        self.choose_button.pack(side="left")

        device_frame = ttk.LabelFrame(self, text="2. Connected device", padding=16)
        device_frame.pack(fill="x", pady=10)
        row = ttk.Frame(device_frame, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="ADB device:", style="Card.TLabel").pack(side="left")
        self.device_combo = ttk.Combobox(
            row,
            textvariable=self.device_var,
            state="readonly",
            width=46,
        )
        self.device_combo.pack(side="left", padx=(8, 8))
        self.refresh_button = ttk.Button(row, text="Refresh", command=self.app.refresh_devices_async)
        self.refresh_button.pack(side="left")
        self.device_status_var = tk.StringVar(value="Detecting devices...")
        ttk.Label(device_frame, textvariable=self.device_status_var, style="CardMuted.TLabel", wraplength=620).pack(
            anchor="w", pady=(10, 0)
        )

        fastboot_row = ttk.Frame(device_frame, style="Card.TFrame")
        fastboot_row.pack(fill="x", pady=(12, 0))
        ttk.Label(fastboot_row, text="Fastboot device:", style="Card.TLabel").pack(side="left")
        self.fastboot_combo = ttk.Combobox(
            fastboot_row,
            textvariable=self.fastboot_var,
            state="readonly",
            width=46,
        )
        self.fastboot_combo.pack(side="left", padx=(8, 0))
        fastboot_buttons = ttk.Frame(device_frame, style="Card.TFrame")
        fastboot_buttons.pack(anchor="w", pady=(8, 0))
        self.fastboot_recovery_button = ttk.Button(
            fastboot_buttons,
            text="Reboot to recovery",
            command=lambda: self.app.fastboot_reboot_async("recovery"),
            state="disabled",
        )
        self.fastboot_recovery_button.pack(side="left")
        self.fastboot_system_button = ttk.Button(
            fastboot_buttons,
            text="Reboot to Android",
            command=lambda: self.app.fastboot_reboot_async("system"),
            state="disabled",
        )
        self.fastboot_system_button.pack(side="left", padx=(8, 0))

        auto_frame = ttk.LabelFrame(self, text="Automatic download", padding=16)
        auto_frame.pack(fill="x", pady=10)
        ttk.Label(auto_frame, textvariable=self.catalog_var, style="CardMuted.TLabel", wraplength=620).pack(anchor="w")
        self.download_button = ttk.Button(
            auto_frame,
            text="Download latest package for this device",
            command=self.app.download_latest_async,
        )
        self.download_button.pack(anchor="w", pady=(10, 0))

        self._make_status(self).pack(anchor="w", pady=(14, 0))
        self._refresh_actions()

    def on_show(self) -> None:
        self.app.refresh_devices_async()
        self.app.load_catalog_async()

    def selected_serial(self) -> str | None:
        return self.devices.get(self.device_var.get())

    def selected_fastboot_serial(self) -> str | None:
        return self.fastboot_devices.get(self.fastboot_var.get())

    def selected_label(self) -> str | None:
        value = self.device_var.get()
        return value or None

    def set_file(self, info: package.PackageInfo) -> None:
        self.file_var.set(f"{info.filename} ({_format_size(info.size)})")

    def set_devices_loading(self) -> None:
        self.device_status_var.set("Detecting ADB and Fastboot devices...")

    def update_devices(self, result: detection_mod.Detection) -> None:
        previous = self.device_var.get()
        self.devices = {device.label: device.serial for device in result.adb_devices}
        labels = list(self.devices)
        self.device_combo.configure(values=labels)
        if previous in self.devices:
            self.device_var.set(previous)
        elif labels:
            self.device_var.set(labels[0])
        else:
            self.device_var.set("")

        previous_fastboot = self.fastboot_var.get()
        self.fastboot_devices = {device.label: device.serial for device in result.fastboot_devices}
        fastboot_labels = list(self.fastboot_devices)
        self.fastboot_combo.configure(values=fastboot_labels)
        if previous_fastboot in self.fastboot_devices:
            self.fastboot_var.set(previous_fastboot)
        elif fastboot_labels:
            self.fastboot_var.set(fastboot_labels[0])
        else:
            self.fastboot_var.set("")

        lines: list[str] = []
        if result.adb_devices:
            lines.append(f"{len(result.adb_devices)} ADB device(s) detected.")
        else:
            lines.append("No ADB device detected. Connect a device with USB debugging enabled, then refresh.")
        if result.fastboot_devices:
            serials = ", ".join(device.serial for device in result.fastboot_devices)
            lines.append(
                f"Fastboot device(s): {serials}. Use the fastboot buttons to reboot to recovery or Android."
            )
        if result.errors:
            lines.extend(result.errors)
        self.device_status_var.set("\n".join(lines))
        self._refresh_actions()

    def update_catalog(self, catalog_data: catalog_mod.Catalog) -> None:
        self.catalog = catalog_data
        if catalog_data.devices:
            self.catalog_var.set(f"Catalog ready: {len(catalog_data.devices)} device(s) available.")
        else:
            self.catalog_var.set("Catalog loaded, but it contains no devices.")
        self._refresh_actions()

    def set_catalog_loading(self) -> None:
        self.catalog_var.set("Loading device catalog...")

    def set_catalog_error(self, message: str) -> None:
        self.catalog = None
        self.catalog_var.set(f"Automatic downloads unavailable: {message}")
        self._refresh_actions()

    def set_busy(self, busy: bool, message: str | None = None, error: bool = False) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.choose_button.configure(state=state)
        self.refresh_button.configure(state=state)
        self._refresh_actions()
        if message:
            self.set_status(message, error=error)

    def _refresh_actions(self) -> None:
        can_download = not self._busy and bool(self.devices and self.catalog and self.catalog.devices)
        self.download_button.configure(state="normal" if can_download else "disabled")
        can_fastboot = not self._busy and bool(self.fastboot_devices)
        fastboot_state = "normal" if can_fastboot else "disabled"
        self.fastboot_recovery_button.configure(state=fastboot_state)
        self.fastboot_system_button.configure(state=fastboot_state)


class ConfirmPage(BasePage):
    step_number = 2
    step_name = "confirm"

    def _build(self) -> None:
        self.package_var = tk.StringVar(value="")
        self.sha_var = tk.StringVar(value="")
        self.target_var = tk.StringVar(value="")

        ttk.Label(self, text="Confirm package and device", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            self,
            text="The package is flashed only after you explicitly start the install on the next screen.",
            style="Subtitle.TLabel",
            wraplength=640,
        ).pack(anchor="w", pady=(6, 16))

        details = ttk.LabelFrame(self, text="Selected package", padding=16)
        details.pack(fill="x")
        ttk.Label(details, textvariable=self.package_var, style="Body.TLabel", wraplength=620).pack(anchor="w")
        ttk.Label(details, textvariable=self.sha_var, style="CardMuted.TLabel", wraplength=620).pack(
            anchor="w", pady=(8, 0)
        )

        target = ttk.LabelFrame(self, text="Target device", padding=16)
        target.pack(fill="x", pady=12)
        ttk.Label(target, textvariable=self.target_var, style="Body.TLabel", wraplength=620).pack(anchor="w")

        ttk.Label(
            self,
            text=(
                "Only continue if this package was built for the target device. "
                "Flashing the wrong package can damage the device."
            ),
            style="Warning.TLabel",
        ).pack(fill="x", pady=(2, 14))

        buttons = ttk.Frame(self)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Back", command=lambda: self.app.show_page("start")).pack(side="left")
        self.next_button = ttk.Button(
            buttons,
            text="Continue to recovery",
            style="Primary.TButton",
            command=self.app.go_to_recovery,
        )
        self.next_button.pack(side="right")

        self._make_status(self).pack(anchor="w", pady=(14, 0))

    def show_details(self, info: package.PackageInfo, target_label: str | None) -> None:
        self.package_var.set(f"{info.filename} ({_format_size(info.size)})")
        sha = info.sha256 or "SHA-256 not computed"
        self.sha_var.set(f"SHA-256: {sha}")
        self.target_var.set(target_label or "No target device selected.")
        self.next_button.configure(state="normal" if target_label else "disabled")
        self.set_status("")

    def update_target(self, target_label: str | None) -> None:
        self.target_var.set(target_label or "No target device selected.")
        self.next_button.configure(state="normal" if target_label else "disabled")


class RecoveryPage(BasePage):
    step_number = 3
    step_name = "recovery"

    def _build(self) -> None:
        self.package_var = tk.StringVar(value="")
        self.target_var = tk.StringVar(value="")
        self.device_state_var = tk.StringVar(value="Waiting for device check.")
        self.output_var = tk.StringVar(value="")

        ttk.Label(self, text="Recovery and ADB sideload", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            self,
            text=recovery.summary(),
            style="Subtitle.TLabel",
            wraplength=640,
        ).pack(anchor="w", pady=(6, 14))

        guide = ttk.LabelFrame(self, text="Recovery steps", padding=16)
        guide.pack(fill="x")
        for item in recovery.guides():
            ttk.Label(guide, text=item.title, style="Body.TLabel", font=("TkDefaultFont", 10, "bold")).pack(
                anchor="w", pady=(4, 0)
            )
            for step in item.steps:
                ttk.Label(guide, text=f"  • {step}", style="Body.TLabel", wraplength=600).pack(anchor="w")

        details = ttk.LabelFrame(self, text="Target", padding=16)
        details.pack(fill="x", pady=12)
        ttk.Label(details, textvariable=self.package_var, style="Body.TLabel", wraplength=620).pack(anchor="w")
        ttk.Label(details, textvariable=self.target_var, style="CardMuted.TLabel", wraplength=620).pack(
            anchor="w", pady=(6, 0)
        )
        ttk.Label(details, textvariable=self.device_state_var, style="CardMuted.TLabel", wraplength=620).pack(
            anchor="w", pady=(6, 0)
        )

        buttons = ttk.Frame(self)
        buttons.pack(fill="x")
        self.back_button = ttk.Button(buttons, text="Back", command=lambda: self.app.show_page("confirm"))
        self.back_button.pack(side="left")
        self.check_button = ttk.Button(buttons, text="Check sideload", command=self.app.check_sideload_async)
        self.check_button.pack(side="left", padx=(8, 0))
        self.fastboot_button = ttk.Button(
            buttons,
            text="Fastboot: reboot to recovery",
            command=lambda: self.app.fastboot_reboot_async("recovery", serial=self.app.target_serial),
            state="disabled",
        )
        self.fastboot_button.pack(side="left", padx=(8, 0))
        self.install_button = ttk.Button(
            buttons,
            text="Install now",
            style="Primary.TButton",
            command=self.app.install_now_async,
            state="disabled",
        )
        self.install_button.pack(side="right")

        self._make_status(self).pack(anchor="w", pady=(14, 0))
        ttk.Label(self, textvariable=self.output_var, style="Muted.TLabel", wraplength=640).pack(
            anchor="w", pady=(8, 0)
        )

    def on_show(self) -> None:
        self.update_details()
        self.install_button.configure(state="disabled")
        self.fastboot_button.configure(state="disabled")
        self.set_status("Checking the connected device...")
        self.app.check_sideload_async()

    def update_details(self) -> None:
        info = self.app.selected_package
        if info:
            self.package_var.set(f"Package: {info.filename} ({_format_size(info.size)})")
        else:
            self.package_var.set("Package: not selected")
        self.target_var.set(f"Device: {self.app.target_serial or 'not selected'}")
        self.output_var.set("")

    def apply_detection(self, result: detection_mod.Detection) -> None:
        serial = self.app.target_serial or ""
        fastboot_device = result.fastboot_device(serial) if serial else None
        if fastboot_device:
            self.device_state_var.set(f"Fastboot state: {fastboot_device.state}")
            self.install_button.configure(state="disabled")
            self.fastboot_button.configure(state="normal")
            self.set_status(
                f"Device {serial} is in fastboot. Reboot it to recovery or Android before sideloading.",
                error=True,
            )
            return
        self.fastboot_button.configure(state="disabled")
        self.apply_devices(list(result.adb_devices))
        if not result.adb_devices and result.errors:
            self.device_state_var.set(" ".join(result.errors))

    def apply_devices(self, devices: list[adb.AdbDevice]) -> None:
        self.fastboot_button.configure(state="disabled")
        serial = self.app.target_serial
        device = next((item for item in devices if item.serial == serial), None)
        if not device:
            self.device_state_var.set(f"Device {serial} is not visible over ADB. Reconnect it in recovery.")
            self.install_button.configure(state="disabled")
            self.set_status("Device not detected in sideload mode.", error=True)
            return
        self.device_state_var.set(f"ADB state: {device.state}")
        if device.state == "sideload":
            self.install_button.configure(state="normal")
            self.set_status("Device is in sideload mode. Ready to install.", ok=True)
        else:
            self.install_button.configure(state="disabled")
            self.set_status(
                f"Device is in '{device.state}' state. Enter ADB sideload mode in recovery first.",
                error=True,
            )

    def set_installing(self, installing: bool) -> None:
        state = "disabled" if installing else "normal"
        self.back_button.configure(state=state)
        self.check_button.configure(state=state)
        if installing:
            self.install_button.configure(state="disabled")
            self.fastboot_button.configure(state="disabled")
            self.set_status("Running adb sideload. Keep the device connected and wait for it to finish...")
        else:
            self.install_button.configure(state="normal")

    def show_result(self, output: str, error: bool = False) -> None:
        self.set_installing(False)
        if error:
            self.set_status(output or "Install failed.", error=True)
            self.output_var.set("")
            return
        self.set_status(
            "ADB sideload finished. Check the device screen to verify the result; do not assume success from this window alone.",
            ok=True,
        )
        cleaned = output.strip()
        self.output_var.set(cleaned[-1200:] if cleaned else "")
        self.install_button.configure(state="disabled")
