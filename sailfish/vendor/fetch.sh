#!/bin/sh
# Vendored MapLibre engine + QML plugin — check for updates or refresh the
# vendored copies from SailfishOS:Chum (testing repo).
#
# Usage:
#   vendor/fetch.sh --check [arch]    List pinned vs available versions
#                                     (needs only curl; runs on the host).
#   vendor/fetch.sh [arch]            Download the pinned RPMs, verify SHA256,
#                                     refresh vendor/<arch>/ (needs curl +
#                                     rpm2cpio+cpio or bsdtar).
#
# arch: i486 (default), aarch64, armv7hl.
# See vendor/README.md for the full update procedure, including how to run
# the fetch on a host without rpm2cpio by using the SDK build engine.
set -eu

MODE=fetch
ARCH=i486
for arg in "$@"; do
  case "$arg" in
    --check)               MODE=check ;;
    i486|aarch64|armv7hl)  ARCH="$arg" ;;
    *) echo "unknown argument: $arg (want --check and/or i486|aarch64|armv7hl)" >&2; exit 1 ;;
  esac
done

case "$ARCH" in
  i486)    SUFFIX="5.1_i486" ;;
  aarch64) SUFFIX="5.1_aarch64" ;;
  armv7hl) SUFFIX="5.1_armv7hl" ;;
esac
REPO="https://repo.sailfishos.org/obs/sailfishos:/chum:/testing/${SUFFIX}/${ARCH}"

# Pinned versions — bump these to update (see vendor/README.md).
MAPBOXGL_VERSION="3.2.2-1.16.1.bso"
QMAPLIBRE_VERSION="3.0.0+git2-1.18.1.bso"
MAPBOXGL_RPM="mapboxgl-qml-${MAPBOXGL_VERSION}.${ARCH}.rpm"
QMAPLIBRE_RPM="qmaplibregl-${QMAPLIBRE_VERSION}.${ARCH}.rpm"

# SHA256 pins, keyed by exact RPM filename. When you bump a version, run the
# fetch once, then copy the printed hash into a new entry here and into the
# provenance table in vendor/README.md.
pin_for() {
  case "$1" in
    mapboxgl-qml-3.2.2-1.16.1.bso.i486.rpm)     echo "474305bf39314c2d0f12ef496718bfcc423cd96643bdc57ab66cf4b06b5f1c58" ;;
    qmaplibregl-3.0.0+git2-1.18.1.bso.i486.rpm) echo "fbb0cdbecbcd72504d5104f35f27e45a65b28ba689c8bf79b8b000ae237c2226" ;;
    *)                                           echo "" ;;
  esac
}

if [ "$MODE" = check ]; then
  echo "repo:     $REPO"
  echo "pinned:   $MAPBOXGL_RPM"
  echo "pinned:   $QMAPLIBRE_RPM"
  echo "available (excluding -devel/-debuginfo/-debugsource):"
  curl -fSsL --max-time 30 "$REPO/" \
    | grep -oE 'href="[^"]+\.rpm"' | sed 's/^href="//; s/"$//' \
    | grep -E "^(mapboxgl-qml|qmaplibregl)-" \
    | grep -vE -- "-devel|-debuginfo|-debugsource" \
    | sort -u
  echo
  echo "If a newer version is listed: bump the *_VERSION variables at the top"
  echo "of this script, re-run the fetch, and pin the printed SHA256."
  exit 0
fi

cd "$(dirname "$0")"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

for rpm in "$MAPBOXGL_RPM" "$QMAPLIBRE_RPM"; do
  echo "fetching $REPO/$rpm"
  curl -fSsL --max-time 120 -o "$TMP/$rpm" "$REPO/$rpm"
  pin=$(pin_for "$rpm")
  if [ -n "$pin" ]; then
    echo "$pin  $TMP/$rpm" | sha256sum -c - >/dev/null \
      || { echo "SHA256 mismatch: $rpm" >&2; exit 1; }
    echo "  sha256 OK (pinned)"
  else
    echo "  no pin for this file yet — computed SHA256 (add it to pin_for() and vendor/README.md):"
    sha256sum "$TMP/$rpm" | sed 's/^/    /'
  fi
done

extract() {
  if command -v rpm2cpio >/dev/null 2>&1; then
    rpm2cpio "$1" | (cd "$2" && cpio -idm --quiet)
  elif command -v bsdtar >/dev/null 2>&1; then
    bsdtar -xf "$1" -C "$2"
  else
    echo "need rpm2cpio+cpio or bsdtar to extract RPMs." >&2
    echo "Options: 'sudo apt install rpm2cpio' on the host, or run this script" >&2
    echo "inside the SDK build engine — see vendor/README.md, 'How to update'." >&2
    exit 1
  fi
}

mkdir -p "$TMP/m" "$TMP/q"
extract "$TMP/$MAPBOXGL_RPM" "$TMP/m"
extract "$TMP/$QMAPLIBRE_RPM" "$TMP/q"

rm -rf "${ARCH:?}/MapboxMap" "${ARCH:?}/lib"
mkdir -p "$ARCH/MapboxMap" "$ARCH/lib"
cp -a "$TMP/m/usr/lib/qt5/qml/MapboxMap/." "$ARCH/MapboxMap/"
# Harbour allowlists QtPositioning 5.2/5.4 but not 5.3 (allowed_qmlimports.conf);
# upstream's gesture area imports 5.3 — patch the vendored copy (see README).
sed -i 's/^import QtPositioning 5\.3$/import QtPositioning 5.2/' "$ARCH/MapboxMap/MapboxMapGestureArea.qml"
cp -a "$TMP/q/usr/lib/libQMapLibre.so.3.0.0" "$ARCH/lib/"
cp -a "$TMP/q/usr/lib/libQMapLibre.so.3" "$ARCH/lib/" 2>/dev/null \
  || ln -s libQMapLibre.so.3.0.0 "$ARCH/lib/libQMapLibre.so.3"
chmod 755 "$ARCH/MapboxMap/libqmlmapboxglplugin.so" "$ARCH/lib/libQMapLibre.so.3.0.0"
chmod 644 "$ARCH/MapboxMap/qmldir" "$ARCH/MapboxMap/MapboxMapGestureArea.qml"

echo "refreshed vendor/$ARCH/"
echo "next: rebuild + deploy to the emulator and verify the map, update the"
echo "provenance table in vendor/README.md if versions changed, then commit."
