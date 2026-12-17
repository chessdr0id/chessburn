from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from typing import Sequence


class FastbootError(RuntimeError):
    pass


@dataclass(frozen=True)
class FastbootDevice:
    serial: str
    state: str = "fastboot"

    @property
    def label(self) -> str:
        return f"{self.serial} ({self.state})"


def fastboot_path() -> str:
    path = shutil.which("fastboot")
    if not path:
        raise FastbootError(
            "fastboot was not found. Install Android SDK Platform-Tools and add it to PATH."
        )
    return path


def parse_devices(output: str) -> list[FastbootDevice]:
    devices: list[FastbootDevice] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) == 1:
            devices.append(FastbootDevice(parts[0]))
        elif len(parts) >= 2:
            devices.append(FastbootDevice(parts[0], parts[1]))
    return devices


def run(
    args: Sequence[str],
    serial: str | None = None,
    timeout: float = 15,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    command = [fastboot_path()]
    if serial:
        command.extend(["-s", serial])
    command.extend(args)
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise FastbootError(
            "fastboot was not found. Install Android SDK Platform-Tools and add it to PATH."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise FastbootError(
            f"fastboot command timed out after {timeout:g}s: {' '.join(args)}"
        ) from exc
    if check and result.returncode != 0:
        message = (result.stderr or result.stdout or "fastboot command failed").strip()
        raise FastbootError(message)
    return result


def list_devices(timeout: float = 10) -> list[FastbootDevice]:
    result = run(["devices"], timeout=timeout)
    return parse_devices(result.stdout)


REBOOT_TARGETS = {
    "system": ("reboot",),
    "recovery": ("reboot", "recovery"),
    "bootloader": ("reboot", "bootloader"),
}


def reboot(serial: str, target: str = "system", timeout: float = 30) -> str:
    if not serial:
        raise FastbootError("A fastboot serial number is required.")
    args = REBOOT_TARGETS.get(target)
    if args is None:
        raise FastbootError(f"Unsupported fastboot reboot target: {target}")
    result = run(args, serial=serial, timeout=timeout)
    return (result.stdout or result.stderr or "").strip()
