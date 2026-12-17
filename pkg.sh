#!/bin/sh
set -eu
set -o pipefail 2>/dev/null || true
umask 022

ROOT="$(cd "$(dirname "$0")" && pwd)"
APP="chessburn"
VERSION="${VERSION:-0.1.0}"
VERSION="${VERSION#v}"
REVISION="${REVISION:-1}"
OUT_DIR="${OUT_DIR:-$ROOT/dist}"
BUILD_DATE="${SOURCE_DATE_EPOCH:-$(date +%s)}"
MAINTAINER="${MAINTAINER:-bangkkuser <bangkkuser@users.noreply.github.com>}"
HOMEPAGE="${HOMEPAGE:-https://github.com/chessdr0id/chessburn}"
DESCRIPTION="ADB sideload installer for Android devices"
LICENSE_NAME="GPL-3.0-or-later"

usage() {
  cat <<'EOF'
Usage: ./pkg.sh [--arch arm64|amd64|armhf] [pacman|apt|dnf|alpine|xbps|all] ...

Builds chessburn packages into dist/. With no targets, builds all formats.
EOF
}

ARCH_REQUEST="${TARGET_ARCH:-$(uname -m)}"
TARGETS=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --arch)
      if [ "$#" -lt 2 ] || [ -z "$2" ]; then
        echo "--arch requires arm64, amd64 or armhf" >&2
        exit 2
      fi
      ARCH_REQUEST="$2"
      shift 2
      ;;
    --arch=*)
      ARCH_REQUEST="${1#--arch=}"
      if [ -z "$ARCH_REQUEST" ]; then
        echo "--arch requires arm64, amd64 or armhf" >&2
        exit 2
      fi
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    --)
      shift
      while [ "$#" -gt 0 ]; do
        TARGETS="$TARGETS $1"
        shift
      done
      ;;
    -*)
      echo "unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
    *)
      TARGETS="$TARGETS $1"
      shift
      ;;
  esac
done

set -f
set -- $TARGETS
set +f

TARGET_ARCH="$(printf '%s' "$ARCH_REQUEST" | tr 'A-Z' 'a-z')"
case "$TARGET_ARCH" in
  amd64|x86_64)
    ARCH_DEB="amd64"; ARCH_ARCH="x86_64"; ARCH_RPM="x86_64"; ARCH_ALPINE="x86_64"; ARCH_XBPS="x86_64"
    ;;
  arm64|aarch64)
    ARCH_DEB="arm64"; ARCH_ARCH="aarch64"; ARCH_RPM="aarch64"; ARCH_ALPINE="aarch64"; ARCH_XBPS="aarch64"
    ;;
  armhf|armv7l|armv7hl|armv7)
    ARCH_DEB="armhf"; ARCH_ARCH="armv7h"; ARCH_RPM="armv7hl"; ARCH_ALPINE="armv7"; ARCH_XBPS="armv7l"
    ;;
  i386|i486|i586|i686|x86)
    ARCH_DEB="i386"; ARCH_ARCH="i686"; ARCH_RPM="i686"; ARCH_ALPINE="x86"; ARCH_XBPS="i686"
    ;;
  *)
    echo "unsupported architecture: $TARGET_ARCH (use arm64, amd64 or armhf)" >&2
    exit 1
    ;;
esac

need() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "missing required command: $1" >&2
    exit 1
  }
}

need python3
need tar
need gzip

WORK="$(mktemp -d)"
BASE="$WORK/base"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$OUT_DIR"

install_base() {
  mkdir -p \
    "$BASE/usr/bin" \
    "$BASE/usr/lib/$APP/assets" \
    "$BASE/usr/lib/$APP/core" \
    "$BASE/usr/lib/$APP/ui" \
    "$BASE/usr/share/applications" \
    "$BASE/usr/share/doc/$APP" \
    "$BASE/usr/share/icons/hicolor/256x256/apps" \
    "$BASE/usr/share/icons/hicolor/scalable/apps"
  install -m 644 "$ROOT/main.py" "$BASE/usr/lib/$APP/main.py"
  install -m 644 "$ROOT"/core/*.py "$BASE/usr/lib/$APP/core/"
  install -m 644 "$ROOT"/ui/*.py "$BASE/usr/lib/$APP/ui/"
  install -m 644 "$ROOT"/assets/* "$BASE/usr/lib/$APP/assets/"
  install -m 644 "$ROOT/assets/icon.png" "$BASE/usr/share/icons/hicolor/256x256/apps/$APP.png"
  install -m 644 "$ROOT/assets/icon.svg" "$BASE/usr/share/icons/hicolor/scalable/apps/$APP.svg"
  install -m 644 "$ROOT/README.md" "$BASE/usr/share/doc/$APP/README.md"
  install -m 644 "$ROOT/LICENSE" "$BASE/usr/share/doc/$APP/LICENSE"

  cat > "$BASE/usr/bin/$APP" <<'SH'
#!/bin/sh
exec python3 /usr/lib/chessburn/main.py "$@"
SH
  chmod 755 "$BASE/usr/bin/$APP"

  cat > "$BASE/usr/share/applications/$APP.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=chessburn
Comment=ADB sideload installer for Android devices
Exec=chessburn
Icon=chessburn
Terminal=false
Categories=Utility;System;
EOF
  chmod 644 "$BASE/usr/share/applications/$APP.desktop"
}

copy_rootfs() {
  local dest="$1"
  mkdir -p "$dest"
  cp -a "$BASE/." "$dest/"
}

installed_bytes() {
  python3 - "$1" <<'PY'
import os
import sys

total = 0
for base, _dirs, files in os.walk(sys.argv[1]):
    for name in files:
        path = os.path.join(base, name)
        if os.path.isfile(path) and not os.path.islink(path):
            total += os.path.getsize(path)
print(total)
PY
}

build_pacman() {
  need zstd
  local root="$WORK/pacman"
  local out="$OUT_DIR/$APP-$VERSION-$REVISION-$ARCH_ARCH.pkg.tar.zst"
  local size_bytes
  copy_rootfs "$root"
  size_bytes="$(installed_bytes "$root/usr")"

  cat > "$root/.PKGINFO" <<EOF
pkgname = $APP
pkgbase = $APP
pkgver = $VERSION
pkgrel = $REVISION
epoch = 0
pkgdesc = $DESCRIPTION
url = $HOMEPAGE
builddate = $BUILD_DATE
packager = $MAINTAINER
size = $size_bytes
arch = $ARCH_ARCH
license = $LICENSE_NAME
depend = python
depend = tk
depend = android-tools
EOF

  python3 - "$root" "$BUILD_DATE" <<'PY'
import gzip
import hashlib
import os
import stat
import sys

root = sys.argv[1]
build_date = int(sys.argv[2])


def escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(" ", "\\040").replace("#", "\\043")


entries = []
for dirpath, dirnames, filenames in os.walk(root):
    dirnames.sort()
    filenames.sort()
    for name in dirnames:
        full = os.path.join(dirpath, name)
        rel = os.path.relpath(full, root).replace(os.sep, "/")
        entries.append((rel, full, True))
    for name in filenames:
        if dirpath == root and name == ".MTREE":
            continue
        full = os.path.join(dirpath, name)
        rel = os.path.relpath(full, root).replace(os.sep, "/")
        entries.append((rel, full, False))
entries.sort(key=lambda item: item[0])

lines = ["#mtree"]
for rel, full, is_dir in entries:
    st = os.lstat(full)
    mode = stat.S_IMODE(st.st_mode)
    path = escape("./" + rel)
    time = int(st.st_mtime)
    if is_dir:
        lines.append(
            f"{path} type=dir uid=0 gid=0 mode={mode:o} time={time}"
        )
    else:
        digest = hashlib.sha256(open(full, "rb").read()).hexdigest()
        lines.append(
            f"{path} type=file uid=0 gid=0 mode={mode:o} time={time} "
            f"size={st.st_size} sha256digest={digest}"
        )
data = ("\n".join(lines) + "\n").encode("utf-8")
with open(os.path.join(root, ".MTREE"), "wb") as handle:
    handle.write(gzip.compress(data, mtime=0))
PY

  tar -C "$root" --owner=0 --group=0 --numeric-owner -cf - . \
    | zstd -q -T0 -f -o "$out" -
  echo "built pacman: $out"
}

build_apt() {
  local root="$WORK/deb"
  local out="$OUT_DIR/${APP}_${VERSION}-${REVISION}_${ARCH_DEB}.deb"
  local size_kib
  copy_rootfs "$root"
  mkdir -p "$root/DEBIAN"
  chmod 755 "$root/DEBIAN"
  size_kib="$(du -sk "$root/usr" | awk '{print $1}')"

  cat > "$root/DEBIAN/control" <<EOF
Package: $APP
Version: $VERSION-$REVISION
Section: utils
Priority: optional
Architecture: $ARCH_DEB
Maintainer: $MAINTAINER
Installed-Size: $size_kib
Depends: python3, python3-tk, adb
Homepage: $HOMEPAGE
Description: $DESCRIPTION
EOF

  if command -v dpkg-deb >/dev/null 2>&1; then
    dpkg-deb --root-owner-group -Zgzip --build "$root" "$out" >/dev/null
  else
    python3 - "$root" "$out" "$BUILD_DATE" <<'PY'
import gzip
import io
import os
import sys
import tarfile
import time

root, out, build_date = sys.argv[1], sys.argv[2], int(sys.argv[3])


def add_path(tar, full, arcname):
    info = tar.gettarinfo(full, arcname=arcname)
    info.uid = 0
    info.gid = 0
    info.uname = "root"
    info.gname = "root"
    if info.isfile():
        with open(full, "rb") as handle:
            tar.addfile(info, handle)
    else:
        tar.addfile(info)


def make_tar_gz(include_control):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.GNU_FORMAT) as tar:
        if include_control:
            full = os.path.join(root, "DEBIAN", "control")
            add_path(tar, full, "./control")
        else:
            entries = []
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = sorted(d for d in dirnames if d != "DEBIAN")
                for name in sorted(dirnames):
                    full = os.path.join(dirpath, name)
                    entries.append((full, "./" + os.path.relpath(full, root).replace(os.sep, "/")))
                for name in sorted(filenames):
                    full = os.path.join(dirpath, name)
                    entries.append((full, "./" + os.path.relpath(full, root).replace(os.sep, "/")))
            for full, arcname in sorted(entries, key=lambda item: item[1]):
                add_path(tar, full, arcname)
    return gzip.compress(buffer.getvalue(), mtime=build_date)


def ar_member(name, data):
    header = (
        f"{name:<16}{build_date:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n"
    ).encode("ascii")
    return header + data + (b"\n" if len(data) % 2 else b"")


with open(out, "wb") as handle:
    handle.write(b"!<arch>\n")
    handle.write(ar_member("debian-binary", b"2.0\n"))
    handle.write(ar_member("control.tar.gz", make_tar_gz(True)))
    handle.write(ar_member("data.tar.gz", make_tar_gz(False)))
PY
  fi
  echo "built apt: $out"
}

build_dnf() {
  local root="$WORK/rpm"
  local out="$OUT_DIR/$APP-$VERSION-$REVISION.$ARCH_RPM.rpm"
  copy_rootfs "$root"

  python3 - "$root" "$out" "$VERSION" "$REVISION" "$ARCH_RPM" "$BUILD_DATE" \
    "$DESCRIPTION" "$HOMEPAGE" "$LICENSE_NAME" "$MAINTAINER" "$APP" <<'PY'
import gzip
import hashlib
import os
import posixpath
import socket
import stat
import struct
import sys

root, out, version, release, arch, build_date, summary, homepage, license_name, maintainer, app = sys.argv[1:12]
build_date = int(build_date)

entries = []
for dirpath, dirnames, filenames in os.walk(root):
    dirnames.sort()
    filenames.sort()
    for name in dirnames:
        full = os.path.join(dirpath, name)
        rel = os.path.relpath(full, root).replace(os.sep, "/")
        entries.append((rel, full, True))
    for name in filenames:
        full = os.path.join(dirpath, name)
        rel = os.path.relpath(full, root).replace(os.sep, "/")
        entries.append((rel, full, False))
entries.sort(key=lambda item: item[0])

file_data = []
for rel, full, is_dir in entries:
    st = os.lstat(full)
    path = "/" + rel
    mode = st.st_mode & 0xFFFF
    if is_dir:
        size = 0
        digest = ""
    else:
        size = st.st_size
        with open(full, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
    file_data.append({
        "rel": rel,
        "full": full,
        "is_dir": is_dir,
        "path": path,
        "size": size,
        "mode": mode,
        "mtime": int(st.st_mtime),
        "digest": digest,
    })


def pad4(data):
    return data + b"\0" * ((4 - len(data) % 4) % 4)


cpio = bytearray()
for inode, item in enumerate(file_data, start=1):
    name = ("./" + item["rel"]).encode("utf-8") + b"\0"
    nlink = 2 if item["is_dir"] else 1
    fields = (
        inode,
        item["mode"],
        0,
        0,
        nlink,
        item["mtime"],
        item["size"],
        0,
        0,
        0,
        0,
        len(name),
        0,
    )
    header = ("070701" + "".join(f"{value:08X}" for value in fields)).encode("ascii")
    cpio.extend(header)
    cpio.extend(pad4(name))
    if not item["is_dir"] and item["size"]:
        with open(item["full"], "rb") as handle:
            data = handle.read()
        cpio.extend(pad4(data))
trailer_name = b"TRAILER!!!\0"
trailer_fields = (0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(trailer_name), 0)
cpio.extend(("070701" + "".join(f"{value:08X}" for value in trailer_fields)).encode("ascii"))
cpio.extend(pad4(trailer_name))
cpio_bytes = bytes(cpio)
payload = gzip.compress(cpio_bytes, compresslevel=9, mtime=0)

T_INT16 = 3
T_INT32 = 4
T_STRING = 6
T_BIN = 7
T_STRING_ARRAY = 8
T_I18NSTRING = 9


def make_header(items):
    items = sorted(items, key=lambda item: item[0])
    data = bytearray()
    index = []
    for tag, kind, count, value in items:
        align = {T_INT16: 2, T_INT32: 4}.get(kind, 1)
        if len(data) % align:
            data.extend(b"\0" * (align - len(data) % align))
        index.append((tag, kind, len(data), count))
        data.extend(value)
    out_bytes = bytearray()
    out_bytes.extend(b"\x8e\xad\xe8\x01\x00\x00\x00\x00")
    out_bytes.extend(struct.pack(">II", len(index), len(data)))
    for tag, kind, offset, count in index:
        out_bytes.extend(struct.pack(">IIII", tag, kind, offset, count))
    out_bytes.extend(data)
    return bytes(out_bytes)


def add_string(items, tag, value):
    items.append((tag, T_STRING, 1, value.encode("utf-8") + b"\0"))


def add_i18n(items, tag, value):
    items.append((tag, T_I18NSTRING, 1, value.encode("utf-8") + b"\0"))


def add_i32(items, tag, values):
    values = [int(value) for value in values]
    items.append((tag, T_INT32, len(values), struct.pack(f">{len(values)}I", *values)))


def add_i16(items, tag, values):
    values = [int(value) & 0xFFFF for value in values]
    items.append((tag, T_INT16, len(values), struct.pack(f">{len(values)}H", *values)))


def add_strings(items, tag, values):
    values = list(values)
    data = b"".join(value.encode("utf-8") + b"\0" for value in values)
    items.append((tag, T_STRING_ARRAY, len(values), data))


paths = [item["path"] for item in file_data]
dir_names_set = set()
basenames = []
dir_indexes = []
for path in paths:
    parent = posixpath.dirname(path)
    dirname = "/" if parent == "/" else parent + "/"
    dir_names_set.add(dirname)
    basenames.append(posixpath.basename(path))
dir_names = sorted(dir_names_set)
dir_lookup = {name: index for index, name in enumerate(dir_names)}
for path in paths:
    parent = posixpath.dirname(path)
    dirname = "/" if parent == "/" else parent + "/"
    dir_indexes.append(dir_lookup[dirname])

installed_size = sum(item["size"] for item in file_data)
sizes = [item["size"] for item in file_data]
modes = [item["mode"] for item in file_data]
mtimes = [item["mtime"] for item in file_data]
digests = [item["digest"] for item in file_data]
inodes = list(range(1, len(file_data) + 1))
requires = ["python3", "python3-tkinter", "android-tools"]

main_tags = []
add_string(main_tags, 1000, app)
add_string(main_tags, 1001, version)
add_string(main_tags, 1002, release)
add_i18n(main_tags, 1004, summary)
add_i18n(main_tags, 1005, summary)
add_i32(main_tags, 1006, [build_date])
add_string(main_tags, 1007, socket.gethostname())
add_i32(main_tags, 1009, [installed_size])
add_string(main_tags, 1014, license_name)
add_string(main_tags, 1015, maintainer)
add_i18n(main_tags, 1016, "Applications/System")
add_string(main_tags, 1020, homepage)
add_string(main_tags, 1021, "linux")
add_string(main_tags, 1022, arch)
add_i32(main_tags, 1028, sizes)
add_i16(main_tags, 1030, modes)
add_i32(main_tags, 1034, mtimes)
add_strings(main_tags, 1035, digests)
add_strings(main_tags, 1036, [""] * len(file_data))
add_i32(main_tags, 1037, [0] * len(file_data))
add_strings(main_tags, 1039, ["root"] * len(file_data))
add_strings(main_tags, 1040, ["root"] * len(file_data))
add_string(main_tags, 1044, f"{app}-{version}-{release}.src.rpm")
add_i32(main_tags, 1046, [len(cpio_bytes)])
add_strings(main_tags, 1047, [app])
add_i32(main_tags, 1048, [0] * len(requires))
add_strings(main_tags, 1049, requires)
add_strings(main_tags, 1050, [""] * len(requires))
add_string(main_tags, 1094, f"{app}-{version}-{release}-{arch}")
add_i32(main_tags, 1095, [1] * len(file_data))
add_i32(main_tags, 1096, inodes)
add_strings(main_tags, 1097, [""] * len(file_data))
add_i32(main_tags, 1112, [8])
add_strings(main_tags, 1113, [f"{version}-{release}"])
add_i32(main_tags, 1116, dir_indexes)
add_strings(main_tags, 1117, basenames)
add_strings(main_tags, 1118, dir_names)
add_string(main_tags, 1124, "cpio")
add_string(main_tags, 1125, "gzip")
add_string(main_tags, 1126, "9")
add_i32(main_tags, 5011, [8])
main_header = make_header(main_tags)
header_and_payload = main_header + payload

sig_tags = []
add_string(sig_tags, 269, hashlib.sha1(header_and_payload).hexdigest())
add_string(sig_tags, 273, hashlib.sha256(header_and_payload).hexdigest())
add_i32(sig_tags, 1000, [len(header_and_payload)])
sig_tags.append((1004, T_BIN, 16, hashlib.md5(header_and_payload).digest()))
add_i32(sig_tags, 1007, [len(cpio_bytes)])
signature_header = make_header(sig_tags)

archnum = 19 if arch == "aarch64" else 12 if arch.startswith("arm") else 1
lead = bytearray()
lead.extend(b"\xed\xab\xee\xdb")
lead.extend(bytes([3, 0]))
lead.extend(struct.pack(">HH", 0, archnum))
lead_name = f"{app}-{version}-{release}".encode("utf-8")[:65]
lead.extend(lead_name.ljust(66, b"\0"))
lead.extend(struct.pack(">HH", 1, 5))
lead.extend(b"\0" * 16)

signature_region = bytes(lead) + signature_header
if len(signature_region) % 8:
    signature_region += b"\0" * (8 - len(signature_region) % 8)

with open(out, "wb") as handle:
    handle.write(signature_region)
    handle.write(main_header)
    handle.write(payload)
PY
  echo "built dnf: $out"
}

build_alpine() {
  local root="$WORK/alpine"
  local out="$OUT_DIR/$APP-$VERSION-r$REVISION-$ARCH_ALPINE.apk"
  local size_bytes
  copy_rootfs "$root"
  size_bytes="$(installed_bytes "$root/usr")"

  cat > "$root/.PKGINFO" <<EOF
# Generated by $APP pkg.sh
pkgname = $APP
pkgver = $VERSION-r$REVISION
pkgdesc = $DESCRIPTION
url = $HOMEPAGE
builddate = $BUILD_DATE
packager = $MAINTAINER
size = $size_bytes
arch = $ARCH_ALPINE
license = $LICENSE_NAME
origin = $APP
depend = python3
depend = tk
depend = android-tools
EOF

  tar -C "$root" --owner=0 --group=0 --numeric-owner -cf - .PKGINFO usr \
    | gzip -n -9 > "$out"
  echo "built alpine: $out"
}

build_xbps() {
  need zstd
  local root="$WORK/xbps"
  local out="$OUT_DIR/${APP}-${VERSION}_${REVISION}.${ARCH_XBPS}.xbps"
  copy_rootfs "$root"

  python3 - "$root" "$out" "$VERSION" "$REVISION" "$ARCH_XBPS" "$BUILD_DATE" \
    "$DESCRIPTION" "$HOMEPAGE" "$LICENSE_NAME" "$MAINTAINER" "$APP" <<'PY'
import hashlib
import io
import os
import plistlib
import subprocess
import sys
import tarfile
import tempfile

root, out, version, release, arch, build_date, short_desc, homepage, license_name, maintainer, app = sys.argv[1:12]
build_date = int(build_date)

dirs = []
files = []
for dirpath, dirnames, filenames in os.walk(root):
    dirnames.sort()
    filenames.sort()
    for name in dirnames:
        full = os.path.join(dirpath, name)
        rel = os.path.relpath(full, root).replace(os.sep, "/")
        dirs.append((rel, full))
    for name in filenames:
        full = os.path.join(dirpath, name)
        rel = os.path.relpath(full, root).replace(os.sep, "/")
        files.append((rel, full))
dirs.sort(key=lambda item: item[0])
files.sort(key=lambda item: item[0])

file_entries = []
for rel, full in files:
    with open(full, "rb") as handle:
        data = handle.read()
    file_entries.append({
        "file": "/" + rel,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    })

files_plist = {
    "files": file_entries,
    "dirs": [{"file": "/" + rel} for rel, _full in dirs],
}
props_plist = {
    "architecture": arch,
    "pkgname": app,
    "version": f"{version}_{release}",
    "pkgver": f"{app}-{version}_{release}",
    "short_desc": short_desc,
    "long_desc": short_desc,
    "homepage": homepage,
    "license": license_name,
    "maintainer": maintainer,
    "packaged-with": "chessburn-pkg.sh",
    "installed_size": sum(entry["size"] for entry in file_entries),
    "run_depends": ["python3", "python3-tkinter", "android-tools"],
}
props_xml = plistlib.dumps(props_plist, fmt=plistlib.FMT_XML, sort_keys=True)
files_xml = plistlib.dumps(files_plist, fmt=plistlib.FMT_XML, sort_keys=True)

with tempfile.TemporaryDirectory() as tmp:
    tar_path = os.path.join(tmp, "package.tar")
    with tarfile.open(tar_path, "w", format=tarfile.PAX_FORMAT) as tar:
        for name, data in (("./props.plist", props_xml), ("./files.plist", files_xml)):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            info.uid = 0
            info.gid = 0
            info.uname = "root"
            info.gname = "root"
            info.mtime = build_date
            tar.addfile(info, io.BytesIO(data))
        for rel, full in files:
            info = tar.gettarinfo(full, arcname="./" + rel)
            info.uid = 0
            info.gid = 0
            info.uname = "root"
            info.gname = "root"
            with open(full, "rb") as handle:
                tar.addfile(info, handle)
    subprocess.run(["zstd", "-q", "-T0", "-f", "-o", out, tar_path], check=True)
PY
  echo "built xbps: $out"
}

install_base

if [ "$#" -eq 0 ]; then
  set -- all
fi

for target in "$@"; do
  case "$target" in
    all)
      build_pacman
      build_apt
      build_dnf
      build_alpine
      build_xbps
      ;;
    pacman)
      build_pacman
      ;;
    apt)
      build_apt
      ;;
    dnf)
      build_dnf
      ;;
    alpine)
      build_alpine
      ;;
    xbps)
      build_xbps
      ;;
    *)
      echo "unknown target: $target" >&2
      echo "usage: $0 [pacman|apt|dnf|alpine|xbps|all] ..." >&2
      exit 2
      ;;
  esac
done
