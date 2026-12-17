from __future__ import annotations

from dataclasses import dataclass

from . import adb, fastboot


@dataclass(frozen=True)
class Detection:
    adb_devices: tuple[adb.AdbDevice, ...] = ()
    fastboot_devices: tuple[fastboot.FastbootDevice, ...] = ()
    errors: tuple[str, ...] = ()

    @property
    def has_any_device(self) -> bool:
        return bool(self.adb_devices or self.fastboot_devices)

    @property
    def adb_sideload_devices(self) -> tuple[adb.AdbDevice, ...]:
        return tuple(device for device in self.adb_devices if device.state == "sideload")

    def adb_device(self, serial: str) -> adb.AdbDevice | None:
        return next((device for device in self.adb_devices if device.serial == serial), None)

    def fastboot_device(self, serial: str) -> fastboot.FastbootDevice | None:
        return next((device for device in self.fastboot_devices if device.serial == serial), None)


def detect() -> Detection:
    errors: list[str] = []
    adb_devices: tuple[adb.AdbDevice, ...] = ()
    fastboot_devices: tuple[fastboot.FastbootDevice, ...] = ()

    try:
        adb_devices = tuple(adb.list_devices())
    except adb.AdbError as exc:
        errors.append(str(exc))

    try:
        fastboot_devices = tuple(fastboot.list_devices())
    except fastboot.FastbootError as exc:
        errors.append(str(exc))

    return Detection(adb_devices, fastboot_devices, tuple(errors))
