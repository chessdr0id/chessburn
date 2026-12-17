# chessburn

Tkinter app for detecting ADB devices, selecting a ZIP package, and running `adb sideload` with explicit confirmation.

## Requirements

- Python 3.10+ with Tkinter
- Android SDK Platform-Tools (`adb` on `PATH`; `fastboot` optional for detection and reboot)
- No external Python dependencies

## Run

```bash
python main.py
```

Optionally, point to another catalog:

```bash
python main.py --api-url https://chessdr0id.github.io/api/v1/devices.json
```

You can also use the `CHESSBURN_API_URL` environment variable.

## TUI (`chessburn-tui`)

Terminal client with the same detection, catalog, fastboot, and sideload logic:

```bash
python3 tui/main.py
# or, after installing the package:
chessburn-tui
```

Options: `--api-url` or `CHESSBURN_API_URL`. Keys: `Up/Down` navigates, `Enter` runs, `r` refreshes devices, `g`/`?` opens the guides, `Esc` goes back, and `q` quits. The TUI does not need X11 or Wayland.

Separate packaging:

```bash
./tui/pkg.sh --arch arm64 all
```

Builds `chessburn-tui` packages into `dist/` for pacman, apt, dnf, alpine, and xbps, with the `/usr/bin/chessburn-tui` binary.

## Flow

1. Connect a device with USB debugging enabled and choose a local ZIP or download the latest release from the catalog.
2. Review the package, SHA-256, and target device.
3. Enter sideload mode in recovery and use **Check sideload** before **Install now**.

If the device shows up in fastboot, use **Reboot to recovery** or **Reboot to Android** with explicit confirmation. The **Guides** button opens ADB, fastboot, recovery, and sideload instructions.

The app does not wipe data and does not modify partitions beyond the explicitly confirmed `adb sideload`. Fastboot reboot only runs `fastboot reboot`/`fastboot reboot recovery` after confirmation. Check the device screen and recovery itself to verify the result.

Use the **Dark mode**/**Light mode** button in the footer to switch themes; the preference is saved in `~/.config/chessburn/settings.json` (or `$XDG_CONFIG_HOME/chessburn/settings.json`).

## Catalog `/api/v1/devices.json`

The app uses `https://chessdr0id.github.io/api/v1/devices.json` by default. It identifies the connected device by `ro.product.device` (codename), fetches the JSON from `url`, and downloads the latest release's `system package`, verifying its `sha256`.

```json
{
  "schema": 1,
  "generated": "2026-12-17T03:49:45Z",
  "count": 11,
  "devices": [
    {
      "codename": "harpia",
      "name": "Motorola Moto G4 Play",
      "arch": "armv7",
      "latest": {
        "version": "2.0",
        "date": "2026-12-16",
        "build": "chessdr0id-2.0-20261216-harpia"
      },
      "url": "https://chessdr0id.github.io/api/v1/devices/harpia.json"
    }
  ]
}
```

The device JSON contains releases and files:

```json
{
  "codename": "harpia",
  "name": "Motorola Moto G4 Play",
  "models": ["XT1600", "XT1601"],
  "releases": [
    {
      "version": "2.0",
      "date": "2026-12-16",
      "build": "chessdr0id-2.0-20261216-harpia",
      "files": [
        {
          "name": "chessdr0id-2.0-20261216-harpia.zip",
          "type": "system package",
          "sha256": "...",
          "url": "https://chessdr0id.github.io/downloads/device/harpia/chessdr0id-2.0-20261216-harpia.zip"
        }
      ]
    }
  ]
}
```

The parser also accepts a device list or embedded `releases` in the index. Downloads are saved to `~/.cache/chessburn` (or `CHESSBURN_CACHE`). Without a catalog or network, manual ZIP selection still works.

## Packages

```bash
./pkg.sh
./pkg.sh --arch arm64 pacman apt
./pkg.sh --arch armhf dnf alpine xbps
./pkg.sh --arch amd64 all
```

Formats: `pacman` (`.pkg.tar.zst`), `apt` (`.deb`), `dnf` (`.rpm`), `alpine` (`.apk`), and `xbps` (`.xbps`). With no arguments, all formats are built in `dist/`.

Architectures: `arm64`/`aarch64`, `amd64`/`x86_64`, and `armhf`/`armv7l`. You can also set `VERSION`, `REVISION`, `MAINTAINER`, and `OUT_DIR` as environment variables.

The generated APK is unsigned; install it locally with `apk add --allow-untrusted`. For official distribution, sign it with the distro key.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Structure

```text
main.py
core/
  adb.py
  fastboot.py
  detection.py
  package.py
  catalog.py
  recovery.py
  installer.py
ui/
  window.py
  pages.py
  guides.py
  styles.py
tui/
  main.py
  app.py
  pkg.sh
assets/
  icon.svg
  icon.png
tests/
  test_core.py
  test_tui.py
```
