from __future__ import annotations

from dataclasses import dataclass


TWRP_STEPS = (
    "Boot TWRP on the device.",
    "Open Advanced -> ADB Sideload.",
    "Swipe to start sideload mode.",
)

LINEAGE_STEPS = (
    "Boot LineageOS Recovery on the device.",
    "Open Apply update -> Apply from ADB.",
    "Leave the device on that screen.",
)


@dataclass(frozen=True)
class RecoveryGuide:
    title: str
    steps: tuple[str, ...]


@dataclass(frozen=True)
class GuideSection:
    title: str
    lines: tuple[str, ...]


def guides() -> tuple[RecoveryGuide, ...]:
    return (
        RecoveryGuide("TWRP", TWRP_STEPS),
        RecoveryGuide("AOSP / LineageOS Recovery", LINEAGE_STEPS),
    )


def guide_sections() -> tuple[GuideSection, ...]:
    return (
        GuideSection(
            "Before you start",
            (
                "Back up important data first. Unlocking the bootloader or replacing the system can erase the device.",
                "Charge the device and use a reliable USB data cable.",
                "Enable Developer options and USB debugging to use ADB.",
            ),
        ),
        GuideSection(
            "ADB",
            (
                "Run adb devices and approve the RSA prompt on the device if it shows unauthorized.",
                'A normal boot shows the device as "device"; recovery sideload mode shows "sideload".',
                "Enter recovery with adb reboot recovery, or the bootloader with adb reboot bootloader.",
            ),
        ),
        GuideSection(
            "Fastboot / bootloader",
            (
                "From Android, run adb reboot bootloader.",
                "With the device powered off, most Motorola devices enter the bootloader by holding Volume Down + Power.",
                "In the bootloader, use the volume keys to highlight Recovery mode, then press Power to confirm.",
                "fastboot devices should list the serial number while the device is in fastboot.",
                "If fastboot reboot recovery is not supported, use the volume keys in the bootloader to select Recovery mode.",
                "Use the chessburn fastboot buttons to reboot to recovery or back to Android; avoid flashing random partitions.",
            ),
        ),
        GuideSection(
            "Recovery sideload",
            (
                "TWRP: open Advanced -> ADB Sideload and swipe to start.",
                "LineageOS Recovery: open Apply update -> Apply from ADB.",
                "Leave the device on the sideload screen while chessburn installs the package.",
            ),
        ),
        GuideSection(
            "If the device is not detected",
            (
                "Confirm adb devices or fastboot devices lists the target serial.",
                "Try another USB cable or port; on Windows install the correct USB driver.",
                "If ADB is stuck, run adb kill-server then adb start-server and refresh.",
                "If the device is in fastboot, reboot it from the bootloader or use chessburn's fastboot buttons before sideloading.",
            ),
        ),
        GuideSection(
            "Safety",
            (
                "Verify the package SHA-256 and make sure it matches the connected device.",
                "Do not unplug the device while adb sideload is running.",
                "A finished sideload command does not prove success by itself; check the device screen.",
            ),
        ),
    )


def summary() -> str:
    return (
        "Enter sideload mode in recovery before installing. "
        "TWRP: Advanced -> ADB Sideload -> swipe to start. "
        "LineageOS Recovery: Apply update -> Apply from ADB."
    )
