from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, TypeVar

from core import adb, catalog as catalog_mod, detection as detection_mod, installer, package
from .pages import ConfirmPage, RecoveryPage, StartPage
from .styles import apply_theme


T = TypeVar("T")


class ChessburnApp(tk.Tk):
    def __init__(self, api_url: str = catalog_mod.DEFAULT_API_URL) -> None:
        super().__init__()
        apply_theme(self)
        self.title("chessburn 0.1 by bangkkuser")
        self.geometry("760x620")
        self.minsize(680, 600)

        self.api_url = api_url
        self.catalog: catalog_mod.Catalog | None = None
        self.detection: detection_mod.Detection | None = None
        self.selected_package: package.PackageInfo | None = None
        self.target_serial: str | None = None

        self._detecting = False
        self._catalog_loading = False
        self._checking_sideload = False
        self._installing = False
        self._current_page_name = ""
        self._ui_queue: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()

        footer = ttk.Frame(self, padding=(28, 8))
        footer.pack(side="bottom", fill="x")
        self.step_var = tk.StringVar(value="")
        ttk.Label(footer, textvariable=self.step_var, style="Step.TLabel").pack(side="left")
        ttk.Label(footer, text="chessburn 0.1", style="Step.TLabel").pack(side="right")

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

        def success(devices: list[adb.AdbDevice]) -> None:
            self._checking_sideload = False
            self.recovery_page.apply_devices(devices)

        def error(exc: Exception) -> None:
            self._checking_sideload = False
            self.recovery_page.install_button.configure(state="disabled")
            self.recovery_page.set_status(str(exc), error=True)

        self._run_task(adb.list_devices, success, error)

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
