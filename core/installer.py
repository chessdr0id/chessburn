from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import adb
from .package import inspect_package


class InstallError(RuntimeError):
    pass


@dataclass(frozen=True)
class InstallResult:
    serial: str
    output: str


def ensure_sideload(serial: str, devices: list[adb.AdbDevice] | None = None) -> adb.AdbDevice:
    current = devices if devices is not None else adb.list_devices()
    device = next((item for item in current if item.serial == serial), None)
    if not device:
        raise InstallError(f"Device {serial} is not connected over ADB.")
    if device.state != "sideload":
        raise InstallError(
            f"Device {serial} is in '{device.state}' state. "
            "Enter ADB sideload mode in recovery first."
        )
    return device


def install_package(serial: str, package_path: str | Path, timeout: float = 900) -> InstallResult:
    info = inspect_package(package_path)
    if not info.valid:
        raise InstallError(info.error or "The selected package is not valid.")
    ensure_sideload(serial)
    output = adb.sideload(serial, info.path, timeout=timeout)
    return InstallResult(serial, output)
