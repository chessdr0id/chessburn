from __future__ import annotations

import hashlib
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


class PackageError(RuntimeError):
    pass


@dataclass(frozen=True)
class PackageInfo:
    path: Path
    filename: str
    size: int
    is_zip: bool
    sha256: str | None
    error: str | None = None

    @property
    def valid(self) -> bool:
        return self.error is None and self.is_zip


Progress = Callable[[int, int | None], None]


def sha256_file(path: str | Path, progress: Progress | None = None) -> str:
    file_path = Path(path).expanduser()
    digest = hashlib.sha256()
    total = file_path.stat().st_size
    done = 0
    with file_path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    return digest.hexdigest()


def inspect_package(path: str | Path, compute_sha256: bool = True) -> PackageInfo:
    package = Path(path).expanduser()
    if not package.is_file():
        return PackageInfo(package, package.name, 0, False, None, f"File not found: {package}")

    size = package.stat().st_size
    is_zip = zipfile.is_zipfile(package)
    if not is_zip:
        return PackageInfo(package, package.name, size, False, None, "The selected file is not a valid ZIP archive.")

    digest = sha256_file(package) if compute_sha256 else None
    return PackageInfo(package, package.name, size, True, digest)


def verify_sha256(path: str | Path, expected: str) -> bool:
    if not expected:
        return True
    return sha256_file(path).lower() == expected.strip().lower()
