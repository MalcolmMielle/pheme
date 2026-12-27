# Vendored MapLibre engine + QML plugin

Prebuilt MapLibre Native engine + `MapboxMap` QML bindings, bundled inside
the RPM so it passes Jolla Harbour validation — the Chum packages they come
from (`mapboxgl-qml`, `qmaplibregl`) are not on the harbour allowlist, so a
`Requires:` on them can never pass. The app loads these copies; the Chum
packages do **not** need to be installed on the device. Wiring:
`rpm/harbour-pheme.spec`.

## When to update

Only when you want a newer engine or bindings: Chum publishes a fix or
feature release, MapLibre Native ships a security fix, or `MapPage.qml`
starts using newer binding APIs. Ordinary app changes never require it —
the vendored copy is independent of what is installed on the device.

Check for newer versions (runs on the host, needs only `curl`):

    sailfish/vendor/fetch.sh --check

It prints the pinned RPMs next to everything available in the Chum repo.

## How to update

1. Run `sailfish/vendor/fetch.sh --check`. If a newer RPM is listed, bump
   `MAPBOXGL_VERSION` / `QMAPLIBRE_VERSION` at the top of `fetch.sh`.
2. Run the fetch. Verified way on this machine (no installs — uses the
   running SDK build engine, which has `curl` + `rpm2cpio`; container name
   from `docker ps`):

       docker exec -u "$(id -u):$(id -g)" sailfish-sdk-build-engine_malcolm \
         sh /host_home/Projects/federated-reviews/sailfish/vendor/fetch.sh i486

   `/host_home` is the engine's mount of your home directory, and
   `-u "$(id -u):$(id -g)"` keeps file ownership yours. Alternatively, on
   any host with `rpm2cpio` installed (e.g. after
   `sudo apt install rpm2cpio`):

       sailfish/vendor/fetch.sh i486

3. The script downloads the pinned RPMs and verifies their SHA256. For a
   **new** version it prints the computed hash instead — paste it into
   `pin_for()` in `fetch.sh` and into the provenance table below.
4. Rebuild the RPM, deploy to the emulator, and check the map still works
   (commands in `AGENTS.md`). Update the provenance table if versions
   changed, then commit.

Verified 2026-12-27: the engine fetch reproduces the committed
`vendor/i486/` byte-for-byte (`git status` stays clean) with correct file
ownership.

## Reference

### Provenance (i486)

Repo: `https://repo.sailfishos.org/obs/sailfishos:/chum:/testing/5.1_i486/i486/`

| Vendored files | Chum package | RPM SHA256 |
|---|---|---|
| `i486/MapboxMap/` (plugin, qmldir, gesture area) | mapboxgl-qml-3.2.2-1.16.1.bso | `474305bf39314c2d0f12ef496718bfcc423cd96643bdc57ab66cf4b06b5f1c58` |
| `i486/lib/libQMapLibre.so.3.0.0` (+ `.so.3` symlink) | qmaplibregl-3.0.0+git2-1.18.1.bso | `fbb0cdbecbcd72504d5104f35f27e45a65b28ba689c8bf79b8b000ae237c2226` |

Upstream: [rinigus/mapbox-gl-qml](https://github.com/rinigus/mapbox-gl-qml)
(bindings, LGPL-3.0) and MapLibre Native / its Qt bindings (BSD-2-Clause).
License texts in `licenses/`, shipped in the RPM at
`/usr/share/harbour-pheme/licenses/`.

### Install mapping

- `i486/MapboxMap/` → `/usr/share/harbour-pheme/MapboxMap/` — QML module;
  libsailfishapp adds `/usr/share/harbour-pheme` to the QML import path.
- `i486/lib/` → `/usr/share/harbour-pheme/lib/` — engine; resolved through
  the binary's transitive `DT_RPATH` (no patchelf needed).

### Harbour compliance

- Every system library the bundle needs (libcurl, libcrypto, Qt5Sql/Svg/
  Positioning, libz, …) is in the harbour `allowed_libraries.conf`.
- `MapboxMap` matches no `disallowed_qmlimport_patterns.conf` pattern.
- The spec's `# >> macros` block keeps the bundle out of Provides/Requires.

### Local patches

- `MapboxMapGestureArea.qml`: upstream imports `QtPositioning 5.3`, which is
  not harbour-allowlisted (only 5.2/5.4) — `fetch.sh` rewrites it to 5.2
  after extraction. `qml/pages/MapPage.qml` was bumped the same way.

### Architectures

Only **i486** (emulator + CI target) is vendored. Real devices need
`aarch64`/`armv7hl`: `fetch.sh <arch>` fetches them, and the spec's
`%install` then needs `%ifarch` blocks to pick `vendor/<arch>/` per target.
