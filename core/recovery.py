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


def guides() -> tuple[RecoveryGuide, ...]:
    return (
        RecoveryGuide("TWRP", TWRP_STEPS),
        RecoveryGuide("AOSP / LineageOS Recovery", LINEAGE_STEPS),
    )


def summary() -> str:
    return (
        "Enter sideload mode in recovery before installing. "
        "TWRP: Advanced -> ADB Sideload -> swipe to start. "
        "LineageOS Recovery: Apply update -> Apply from ADB."
    )
