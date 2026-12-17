from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from core import adb, catalog, detection, fastboot, installer, package
from tui.app import TuiApp


class TuiTests(unittest.TestCase):
    def sample_catalog(self) -> catalog.Catalog:
        return catalog.parse_catalog(
            {
                "schema": 1,
                "devices": [
                    {
                        "codename": "harpia",
                        "name": "Moto G4 Play",
                        "models": ["XT1600"],
                        "releases": [
                            {
                                "version": "2.0",
                                "date": "2026-12-16",
                                "files": [
                                    {
                                        "type": "system package",
                                        "name": "system.zip",
                                        "url": "https://example.com/system.zip",
                                        "sha256": "aaa",
                                    }
                                ],
                            }
                        ],
                    }
                ],
            },
            "https://example.com/api/devices.json",
        )

    def test_guide_lines_include_fastboot_and_sideload(self) -> None:
        app = TuiApp()
        text = "\n".join(line for line, _kind in app._guide_lines(80))
        self.assertIn("Fastboot / bootloader", text)
        self.assertIn("Recovery sideload", text)
        self.assertIn("Volume Down + Power", text)

    def test_choose_package_sets_target_and_confirm_screen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "package.zip"
            with zipfile.ZipFile(archive, "w") as handle:
                handle.writestr("file.txt", "hello")
            app = TuiApp()
            app.detection = detection.Detection(adb_devices=(adb.AdbDevice("abc123", "device"),))
            with mock.patch.object(app, "_prompt", return_value=str(archive)):
                app._choose_package()
        self.assertEqual(app.screen, "confirm")
        self.assertEqual(app.target_serial, "abc123")
        self.assertIsNotNone(app.selected_package)
        assert app.selected_package is not None
        self.assertTrue(app.selected_package.valid)

    def test_download_flow_uses_catalog_and_selects_package(self) -> None:
        app = TuiApp()
        app.detection = detection.Detection(adb_devices=(adb.AdbDevice("abc123", "device"),))
        catalog_data = self.sample_catalog()
        info = package.PackageInfo(
            Path("/tmp/system.zip"),
            "system.zip",
            10,
            True,
            "a" * 64,
        )
        with (
            mock.patch("tui.app.catalog.fetch_catalog", return_value=catalog_data) as fetch_catalog,
            mock.patch("tui.app.adb.get_props", return_value={"ro.product.device": "harpia"}),
            mock.patch("tui.app.catalog.download_release", return_value=Path("/tmp/system.zip")) as download,
            mock.patch("tui.app.package.inspect_package", return_value=info),
        ):
            app._download_latest()
        fetch_catalog.assert_called_once_with(app.api_url)
        download.assert_called_once()
        self.assertEqual(app.screen, "confirm")
        self.assertEqual(app.target_serial, "abc123")
        self.assertIs(app.selected_package, info)
        self.assertEqual(app.status_kind, "ok")

    def test_check_sideload_detects_sideload_and_fastboot(self) -> None:
        app = TuiApp()
        app.target_serial = "abc123"
        with mock.patch(
            "tui.app.detection.detect",
            return_value=detection.Detection(adb_devices=(adb.AdbDevice("abc123", "sideload"),)),
        ):
            app.check_sideload()
        self.assertIn("sideload", app.device_state)
        self.assertEqual(app.status_kind, "ok")

        with mock.patch(
            "tui.app.detection.detect",
            return_value=detection.Detection(fastboot_devices=(fastboot.FastbootDevice("abc123"),)),
        ):
            app.check_sideload()
        self.assertIn("Fastboot", app.device_state)
        self.assertEqual(app.status_kind, "error")

    def test_install_now_reports_result(self) -> None:
        app = TuiApp()
        app.target_serial = "abc123"
        app.selected_package = package.PackageInfo(Path("/tmp/system.zip"), "system.zip", 10, True, "a" * 64)
        with mock.patch(
            "tui.app.installer.install_package",
            return_value=installer.InstallResult("abc123", "Total xfer: 1.00x"),
        ):
            app._install_now()
        self.assertEqual(app.status_kind, "ok")
        self.assertIn("Total xfer", app.output)


if __name__ == "__main__":
    unittest.main()
