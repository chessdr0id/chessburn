from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .package import sha256_file


DEFAULT_API_URL = os.environ.get(
    "CHESSBURN_API_URL",
    "https://chessdr0id.github.io/api/v1/devices.json",
)
USER_AGENT = "chessburn/0.1 (+https://github.com/chessdr0id/chessburn)"


class CatalogError(RuntimeError):
    pass


class DownloadError(RuntimeError):
    pass


@dataclass(frozen=True)
class CatalogFile:
    type: str
    name: str
    url: str
    sha256: str | None = None


@dataclass(frozen=True)
class Release:
    version: str
    date: str
    build: str
    files: tuple[CatalogFile, ...]

    @property
    def system_package(self) -> CatalogFile | None:
        for item in self.files:
            if "system" in item.type.lower() or "package" in item.type.lower():
                return item
        return self.files[0] if self.files else None

    @property
    def uninstaller(self) -> CatalogFile | None:
        for item in self.files:
            if "uninstall" in item.type.lower():
                return item
        return None


@dataclass(frozen=True)
class CatalogDevice:
    id: str
    name: str
    models: tuple[str, ...]
    maintainer: str
    releases: tuple[Release, ...]
    detail_url: str = ""

    @property
    def latest(self) -> Release | None:
        if not self.releases:
            return None
        return max(self.releases, key=lambda release: (_version_key(release.version), release.date))

    @property
    def system_package(self) -> CatalogFile | None:
        release = self.latest
        return release.system_package if release else None


@dataclass(frozen=True)
class Catalog:
    devices: tuple[CatalogDevice, ...]
    generated: str = ""
    source_url: str = ""

    def find(self, codename: str) -> CatalogDevice | None:
        wanted = codename.strip().lower()
        return next((device for device in self.devices if device.id.lower() == wanted), None)

    def match_props(self, props: dict[str, str]) -> CatalogDevice | None:
        codename = props.get("ro.product.device", "").strip().lower()
        if codename:
            device = self.find(codename)
            if device:
                return device
        model = props.get("ro.product.model", "").strip().lower()
        if model:
            for device in self.devices:
                for candidate in device.models:
                    value = candidate.strip().lower()
                    if value and (value == model or value in model or model in value):
                        return device
        return None


def _version_key(version: str) -> tuple[int, ...]:
    numbers = tuple(int(part) for part in re.findall(r"\d+", version))
    return numbers or (0,)


def _text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip()


def _file_from_raw(raw: dict[str, Any], base_url: str, default_type: str) -> CatalogFile:
    url = _text(raw.get("url") or raw.get("href") or raw.get("download"))
    if not url:
        raise CatalogError("Catalog file entry is missing a URL.")
    name = _text(raw.get("name")) or Path(urllib.parse.urlparse(url).path).name
    sha256 = _text(raw.get("sha256") or raw.get("checksum")) or None
    return CatalogFile(
        type=_text(raw.get("type"), default_type),
        name=name,
        url=urllib.parse.urljoin(base_url, url),
        sha256=sha256,
    )


def _release_from_raw(raw: dict[str, Any], base_url: str) -> Release:
    if not isinstance(raw, dict):
        raise CatalogError("Catalog release entry is not an object.")
    version = _text(raw.get("version"))
    if not version:
        raise CatalogError("Catalog release is missing a version.")
    date = _text(raw.get("date"))
    build = _text(raw.get("build") or raw.get("build_id"))
    files: list[CatalogFile] = []
    raw_files = raw.get("files")
    if isinstance(raw_files, list):
        for item in raw_files:
            if isinstance(item, dict):
                files.append(_file_from_raw(item, base_url, "system package"))
    package = raw.get("package")
    if isinstance(package, dict):
        files.append(_file_from_raw(package, base_url, "system package"))
    elif isinstance(package, str) and package:
        files.append(_file_from_raw({"url": package, "name": raw.get("name")}, base_url, "system package"))
    uninstall = raw.get("uninstall")
    if isinstance(uninstall, dict):
        files.append(_file_from_raw(uninstall, base_url, "uninstaller"))
    elif isinstance(uninstall, str) and uninstall:
        files.append(_file_from_raw({"url": uninstall}, base_url, "uninstaller"))
    if not files:
        raise CatalogError(f"Release {version} has no downloadable files.")
    return Release(version, date, build, tuple(files))


def _device_from_raw(raw: dict[str, Any], base_url: str) -> CatalogDevice:
    if not isinstance(raw, dict):
        raise CatalogError("Catalog device entry is not an object.")
    device_id = _text(raw.get("id") or raw.get("codename"))
    if not device_id:
        raise CatalogError("Catalog device is missing an id.")
    models_raw = raw.get("models", [])
    if isinstance(models_raw, str):
        models = tuple(part.strip() for part in re.split(r"[,/ ]+", models_raw) if part.strip())
    elif isinstance(models_raw, list):
        models = tuple(_text(item) for item in models_raw if _text(item))
    else:
        models = ()
    raw_releases = raw.get("releases", [])
    if isinstance(raw_releases, dict):
        raw_releases = [raw_releases]
    releases = tuple(_release_from_raw(item, base_url) for item in raw_releases if isinstance(item, dict))
    detail_url = _text(raw.get("url") or raw.get("detail_url") or raw.get("api_url"))
    if detail_url:
        detail_url = urllib.parse.urljoin(base_url, detail_url)
    return CatalogDevice(
        id=device_id,
        name=_text(raw.get("name"), device_id),
        models=models,
        maintainer=_text(raw.get("maintainer")),
        releases=releases,
        detail_url=detail_url,
    )


def parse_catalog(data: Any, base_url: str = "") -> Catalog:
    if isinstance(data, list):
        raw_devices = data
        generated = ""
    elif isinstance(data, dict):
        raw_devices = data.get("devices", [])
        generated = _text(data.get("generated"))
    else:
        raise CatalogError("Catalog JSON must be an object or a list.")
    if not isinstance(raw_devices, list):
        raise CatalogError("Catalog 'devices' field must be a list.")
    devices = tuple(_device_from_raw(item, base_url) for item in raw_devices)
    return Catalog(devices, generated, base_url)


def _fetch_json(url: str, timeout: float) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            payload = response.read().decode(charset, errors="replace")
    except urllib.error.HTTPError as exc:
        raise CatalogError(f"Catalog request failed with HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise CatalogError(f"Could not load the device catalog: {exc.reason}") from exc
    except TimeoutError as exc:
        raise CatalogError("The device catalog request timed out.") from exc
    try:
        return json.loads(payload)
    except json.JSONDecodeError as exc:
        raise CatalogError("The device catalog is not valid JSON.") from exc


def fetch_catalog(url: str = DEFAULT_API_URL, timeout: float = 20) -> Catalog:
    return parse_catalog(_fetch_json(url, timeout), url)


def fetch_device(device: CatalogDevice, timeout: float = 20) -> CatalogDevice:
    if not device.detail_url:
        if device.releases:
            return device
        raise CatalogError(f"No device details URL is available for {device.id}.")
    data = _fetch_json(device.detail_url, timeout)
    if not isinstance(data, dict):
        raise CatalogError(f"Device details for {device.id} are not a JSON object.")
    detailed = _device_from_raw(data, device.detail_url)
    if not detailed.releases:
        raise CatalogError(f"No releases are available for {device.id}.")
    return detailed


def cache_dir() -> Path:
    configured = os.environ.get("CHESSBURN_CACHE")
    if configured:
        path = Path(configured).expanduser()
    elif os.name == "nt":
        path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "chessburn"
    else:
        path = Path.home() / ".cache" / "chessburn"
    path.mkdir(parents=True, exist_ok=True)
    return path


Progress = Callable[[int, int | None], None]


def download_file(
    url: str,
    destination: str | Path,
    expected_sha256: str | None = None,
    progress: Progress | None = None,
    cancel: Callable[[], bool] | None = None,
) -> Path:
    target = Path(destination).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response, partial.open("wb") as handle:
            total_raw = response.headers.get("Content-Length")
            total = int(total_raw) if total_raw and total_raw.isdigit() else None
            done = 0
            while True:
                if cancel and cancel():
                    raise DownloadError("Download cancelled.")
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        if expected_sha256:
            actual = sha256_file(partial)
            if actual.lower() != expected_sha256.strip().lower():
                raise DownloadError("Downloaded file failed SHA-256 verification.")
        partial.replace(target)
        return target
    except urllib.error.HTTPError as exc:
        partial.unlink(missing_ok=True)
        raise DownloadError(f"Download failed with HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        partial.unlink(missing_ok=True)
        raise DownloadError(f"Download failed: {exc.reason}") from exc
    except (OSError, DownloadError):
        partial.unlink(missing_ok=True)
        raise


def download_release(
    device: CatalogDevice,
    release: Release | None = None,
    progress: Progress | None = None,
    cancel: Callable[[], bool] | None = None,
) -> Path:
    selected = release or device.latest
    if not selected:
        raise DownloadError(f"No release is available for {device.id}.")
    package = selected.system_package
    if not package:
        raise DownloadError(f"No system package is available for {device.id}.")
    filename = Path(package.name).name
    if not filename:
        raise DownloadError("The catalog package has no filename.")
    target = cache_dir() / filename
    if target.is_file() and package.sha256 and sha256_file(target).lower() == package.sha256.lower():
        return target
    return download_file(package.url, target, package.sha256, progress, cancel)
