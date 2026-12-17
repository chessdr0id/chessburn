from __future__ import annotations

import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence


class AdbError(RuntimeError):
    pass


@dataclass(frozen=True)
class AdbDevice:
    serial: str
    state: str
    details: str = ""

    @property
    def label(self) -> str:
        suffix = f" ({self.state})"
        if self.details:
            return f"{self.serial}{suffix} - {self.details}"
        return f"{self.serial}{suffix}"


def adb_path() -> str:
    path = shutil.which("adb")
    if not path:
        raise AdbError("adb was not found. Install Android SDK Platform-Tools and add it to PATH.")
    return path


def parse_devices(output: str) -> list[AdbDevice]:
    devices: list[AdbDevice] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        devices.append(AdbDevice(parts[0], parts[1], " ".join(parts[2:])))
    return devices


def run(
    args: Sequence[str],
    serial: str | None = None,
    timeout: float = 15,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    command = [adb_path()]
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
        raise AdbError("adb was not found. Install Android SDK Platform-Tools and add it to PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise AdbError(f"adb command timed out after {timeout:g}s: {' '.join(args)}") from exc
    if check and result.returncode != 0:
        message = (result.stderr or result.stdout or "adb command failed").strip()
        raise AdbError(message)
    return result


def list_devices(timeout: float = 10) -> list[AdbDevice]:
    result = run(["devices", "-l"], timeout=timeout)
    return parse_devices(result.stdout)


def get_props(serial: str) -> dict[str, str]:
    props: dict[str, str] = {}
    for prop in ("ro.product.device", "ro.product.model", "ro.product.manufacturer"):
        try:
            result = run(["shell", "getprop", prop], serial=serial, timeout=8)
        except AdbError:
            continue
        value = result.stdout.strip()
        if value:
            props[prop] = value
    return props


def wait_for_state(
    serial: str,
    state: str,
    timeout: float = 120,
    interval: float = 1.5,
    cancel: Callable[[], bool] | None = None,
) -> AdbDevice:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cancel and cancel():
            raise AdbError("Operation cancelled.")
        try:
            devices = list_devices()
        except AdbError:
            devices = []
        for device in devices:
            if device.serial == serial and device.state == state:
                return device
        time.sleep(interval)
    raise AdbError(f"Timed out waiting for {serial} to enter {state} mode.")


def sideload(serial: str, package_path: str | Path, timeout: float = 900) -> str:
    package = Path(package_path).expanduser()
    if not package.is_file():
        raise AdbError(f"Package not found: {package}")
    result = run(["sideload", str(package)], serial=serial, timeout=timeout, check=False)
    output = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
    if result.returncode != 0:
        raise AdbError(output or f"adb sideload failed with exit code {result.returncode}")
    return output


def reboot(serial: str, target: str = "") -> None:
    args = ["reboot"]
    if target:
        args.append(target)
    run(args, serial=serial, timeout=20)
