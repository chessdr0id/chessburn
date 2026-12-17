from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from core import adb, catalog, detection, fastboot, installer, package, recovery


class AdbTests(unittest.TestCase):
    def test_parse_devices(self) -> None:
        output = (
            "List of devices attached\n"
            "abc123\tdevice usb:1-1 product:harpia model:XT1600\n"
            "def456\tsideload\n"
            "* daemon started successfully\n"
        )
        devices = adb.parse_devices(output)
        self.assertEqual(len(devices), 2)
        self.assertEqual(devices[0].serial, "abc123")
        self.assertEqual(devices[0].state, "device")
        self.assertIn("product:harpia", devices[0].details)
        self.assertEqual(devices[1].state, "sideload")


class FastbootTests(unittest.TestCase):
    def test_parse_devices(self) -> None:
        devices = fastboot.parse_devices("serial1\tfastboot\n")
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0].serial, "serial1")
        self.assertEqual(devices[0].state, "fastboot")

    def test_reboot_targets(self) -> None:
        with mock.patch("core.fastboot.run", return_value=mock.Mock(stdout="", stderr="")) as run:
            self.assertEqual(fastboot.reboot("serial1", "recovery"), "")
            run.assert_called_once_with(("reboot", "recovery"), serial="serial1", timeout=30)
        with mock.patch("core.fastboot.run", return_value=mock.Mock(stdout="ok", stderr="")) as run:
            self.assertEqual(fastboot.reboot("serial1", "system"), "ok")
            run.assert_called_once_with(("reboot",), serial="serial1", timeout=30)
        with self.assertRaises(fastboot.FastbootError):
            fastboot.reboot("serial1", "partition")
        with self.assertRaises(fastboot.FastbootError):
            fastboot.reboot("", "system")


class RecoveryGuideTests(unittest.TestCase):
    def test_guide_sections_cover_fastboot_and_sideload(self) -> None:
        sections = recovery.guide_sections()
        titles = [section.title for section in sections]
        self.assertIn("Fastboot / bootloader", titles)
        self.assertIn("Recovery sideload", titles)
        fastboot_lines = " ".join(
            line
            for section in sections
            if section.title == "Fastboot / bootloader"
            for line in section.lines
        )
        self.assertIn("fastboot devices", fastboot_lines)
        self.assertIn("Volume Down + Power", fastboot_lines)


class PackageTests(unittest.TestCase):
    def test_valid_and_invalid_zip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good = root / "good.zip"
            with zipfile.ZipFile(good, "w") as archive:
                archive.writestr("file.txt", "hello")
            info = package.inspect_package(good)
            self.assertTrue(info.valid)
            self.assertEqual(info.filename, "good.zip")
            self.assertIsNotNone(info.sha256)
            self.assertTrue(package.verify_sha256(good, info.sha256 or ""))

            bad = root / "bad.zip"
            bad.write_text("not a zip", encoding="utf-8")
            bad_info = package.inspect_package(bad)
            self.assertFalse(bad_info.valid)
            self.assertIsNotNone(bad_info.error)

            missing = package.inspect_package(root / "missing.zip")
            self.assertFalse(missing.valid)


class CatalogTests(unittest.TestCase):
    def sample(self) -> dict:
        return {
            "schema": 1,
            "generated": "2026-12-16",
            "devices": [
                {
                    "id": "harpia",
                    "name": "Moto G4 Play",
                    "models": ["XT1600", "XT1601"],
                    "maintainer": "bangkkuser",
                    "releases": [
                        {
                            "version": "1.0",
                            "date": "2026-12-01",
                            "files": [
                                {
                                    "type": "system package",
                                    "name": "old.zip",
                                    "url": "downloads/old.zip",
                                    "sha256": "aaa",
                                }
                            ],
                        },
                        {
                            "version": "2.0",
                            "date": "2026-12-16",
                            "build": "chessdr0id-2.0-20261216-harpia",
                            "files": [
                                {
                                    "type": "uninstaller",
                                    "name": "uninstall.zip",
                                    "url": "/downloads/uninstall.zip",
                                    "sha256": "bbb",
                                },
                                {
                                    "type": "system package",
                                    "name": "system.zip",
                                    "url": "https://example.com/system.zip",
                                    "sha256": "ccc",
                                },
                            ],
                        },
                    ],
                }
            ],
        }

    def test_parse_catalog_latest_and_urls(self) -> None:
        result = catalog.parse_catalog(
            self.sample(),
            "https://chessdr0id.github.io/api/v1/devices.json",
        )
        self.assertEqual(len(result.devices), 1)
        device = result.find("HARPIA")
        self.assertIsNotNone(device)
        assert device is not None
        latest = device.latest
        self.assertIsNotNone(latest)
        assert latest is not None
        self.assertEqual(latest.version, "2.0")
        package_file = latest.system_package
        self.assertIsNotNone(package_file)
        assert package_file is not None
        self.assertEqual(package_file.name, "system.zip")
        self.assertIsNotNone(latest.uninstaller)
        assert latest.uninstaller is not None
        self.assertEqual(
            latest.uninstaller.url,
            "https://chessdr0id.github.io/downloads/uninstall.zip",
        )

    def test_match_props(self) -> None:
        result = catalog.parse_catalog(self.sample(), "https://example.com/api/")
        self.assertEqual(result.match_props({"ro.product.device": "harpia"}).id, "harpia")
        self.assertEqual(result.match_props({"ro.product.model": "XT1600"}).id, "harpia")
        self.assertIsNone(result.match_props({"ro.product.device": "other"}))

    def test_accepts_top_level_list(self) -> None:
        data = self.sample()["devices"]
        result = catalog.parse_catalog(data, "https://example.com/")
        self.assertEqual(len(result.devices), 1)

    def test_summary_device_detail_url_and_fetch(self) -> None:
        summary = catalog.parse_catalog(
            {
                "schema": 1,
                "devices": [
                    {
                        "codename": "harpia",
                        "name": "Moto G4 Play",
                        "url": "devices/harpia.json",
                    }
                ],
            },
            "https://chessdr0id.github.io/api/v1/devices.json",
        )
        device = summary.find("harpia")
        self.assertIsNotNone(device)
        assert device is not None
        self.assertEqual(device.detail_url, "https://chessdr0id.github.io/api/v1/devices/harpia.json")
        self.assertIsNone(device.latest)

        with mock.patch("core.catalog._fetch_json", return_value=self.sample()["devices"][0]) as fetch:
            detailed = catalog.fetch_device(device)
        fetch.assert_called_once_with(device.detail_url, 20)
        self.assertEqual(detailed.id, "harpia")
        self.assertEqual(detailed.latest.version, "2.0")
        self.assertEqual(detailed.latest.system_package.name, "system.zip")


class DetectionTests(unittest.TestCase):
    def test_detection_collects_errors(self) -> None:
        with (
            mock.patch("core.adb.list_devices", side_effect=adb.AdbError("no adb")),
            mock.patch("core.fastboot.list_devices", side_effect=fastboot.FastbootError("no fastboot")),
        ):
            result = detection.detect()
        self.assertFalse(result.has_any_device)
        self.assertEqual(len(result.errors), 2)
        self.assertIsNone(result.fastboot_device("missing"))

        result = detection.Detection(
            fastboot_devices=(fastboot.FastbootDevice("fb123"),)
        )
        self.assertEqual(result.fastboot_device("fb123").serial, "fb123")


class InstallerTests(unittest.TestCase):
    def test_ensure_sideload(self) -> None:
        devices = [adb.AdbDevice("abc", "recovery")]
        with self.assertRaises(installer.InstallError):
            installer.ensure_sideload("abc", devices)
        sideload = [adb.AdbDevice("abc", "sideload")]
        self.assertEqual(installer.ensure_sideload("abc", sideload).state, "sideload")


class DownloadTests(unittest.TestCase):
    def test_download_file_verifies_sha(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.bin"
            source.write_bytes(b"chessburn test payload")
            expected = package.sha256_file(source)
            destination = root / "dest.bin"
            progress: list[tuple[int, int | None]] = []
            result = catalog.download_file(
                source.as_uri(),
                destination,
                expected_sha256=expected,
                progress=lambda done, total: progress.append((done, total)),
            )
            self.assertEqual(result, destination)
            self.assertEqual(destination.read_bytes(), source.read_bytes())
            self.assertTrue(progress)

            with self.assertRaises(catalog.DownloadError):
                catalog.download_file(
                    source.as_uri(),
                    root / "bad.bin",
                    expected_sha256="0" * 64,
                )
            self.assertFalse((root / "bad.bin").exists())


if __name__ == "__main__":
    unittest.main()
