# Agent notes — Sailfish OS client (harbour-pheme)

Operational gotchas learned while building/deploying this app. The
user-facing docs live in [README.md](README.md); this file is for
whoever (human or agent) runs builds and deploys next.

## Build

```bash
cd sailfish
~/SailfishOS/bin/sfdk build        # produces RPMS/harbour-pheme-*.rpm
```

## Deploy to the emulator

`sfdk deploy` **requires a method flag** — plain `sfdk deploy` fails with
`Fatal: Argument expected`:

```bash
~/SailfishOS/bin/sfdk deploy --pkcon
```

`--pkcon` also fails when the build engine cannot reach the emulator
(10.220.220.1 unreachable from the engine) — in practice the manual
scp + `pkcon install-local` below is the reliable path.

If that fails with `VBoxManage ... libstdc++.so.6: version 'CXXABI_1.3.15'
not found` / "Failed to start the emulator", the emulator is already
running but VirtualBox's binaries are broken by the desktop app's
polluted `LD_LIBRARY_PATH`. Deploy manually with a clean environment:

```bash
cd sailfish
env -i HOME="$HOME" PATH=/usr/bin:/bin scp -P 2223 \
    -i ~/SailfishOS/vmshare/ssh/private_keys/sdk \
    RPMS/harbour-pheme-*.rpm defaultuser@127.0.0.1:/tmp/
env -i HOME="$HOME" PATH=/usr/bin:/bin ssh -p 2223 \
    -i ~/SailfishOS/vmshare/ssh/private_keys/sdk root@127.0.0.1 \
    'pkcon install-local -y /tmp/harbour-pheme-*.rpm && pkill -f harbour-pheme'
```

Always `pkill -f harbour-pheme` after installing: the mapplauncherd
booster keeps the old process alive and the app icon would relaunch
the previous build.

## Gotchas

- **QML file permissions are preserved into the RPM.** A QML file created
  with mode `600` installs as `600 root:root` and the app (running as
  `nemo`) cannot read it — the page fails to load silently. Before
  `sfdk build`, ensure new QML files are world-readable:
  `chmod 644 qml/pages/*.qml qml/components/*.qml`
- **QtLocation's OSM plugin is broken on Sailfish 5.1** — the Qt 5.4.2
  `qt5-plugin-geoservices-osm` requests tiles over plain HTTP, OSM replies
  301 → HTTPS, and Qt 5.6 does not follow redirects, so the map is blank.
  The map is instead rendered on-device with **mapbox-gl-qml** (MapLibre
  Native bindings, vendored from the Chum package `mapboxgl-qml`, Qt 5.6-compatible) over
  **OpenFreeMap** vector tiles (`https://tiles.openfreemap.org/styles/<id>`,
  styles liberty/bright/positron/dark/fiord). The web app's tile service
  (tuiles.enliberte.fr) is pmtiles-only and the SFOS qmaplibregl build has
  no `pmtiles://` handler (verified on the emulator: requests are generated
  but no network I/O ever happens), so it cannot be used on-device.
- **The MapLibre engine + QML plugin are bundled inside the RPM**
  (`sailfish/vendor/`, see `vendor/README.md`) because `mapboxgl-qml` is not
  on Jolla's harbour allowlist; the spec's `# >> macros` block keeps the
  bundled libs out of Provides/Requires. Refresh the vendored binaries with
  `vendor/fetch.sh <arch>` (run inside the SDK build engine), verify on the
  emulator, update the SHA256 pins, commit. Only i486 is vendored so far —
  aarch64/armv7hl are needed for real devices. Validate locally inside the
  engine: `/usr/bin/rpmvalidation.sh -t SailfishOS-5.1.0.11-i486 RPMS/harbour-pheme-*.rpm`.
  QML imports must stick to the harbour `allowed_qmlimports.conf` — notably
  **QtPositioning 5.2 or 5.4, never 5.3**.
- **Legacy raster tile helpers are unused** since the vector map:
  `PhemeClient::fetchTile/tileCachePath/tileCacheDir` and `Api.tile` in
  `qml/js/api.js`. Safe to delete.

## Emulator control (input, screenshots, launching)

- **Run `sfdk`/`VBoxManage` with a clean `LD_LIBRARY_PATH`** (a desktop
  extension pollutes it): prefix VBoxManage with `env -i HOME="$HOME"
  PATH=/usr/bin:/bin XDG_RUNTIME_DIR=/tmp/runtime-malcolm`, or with
  `LD_LIBRARY_PATH=` when the command needs `DISPLAY`/`XAUTHORITY`
  (plain `env -i` loses X auth).
- **Screenshot the guest**: `VBoxManage controlvm "SailfishOS-5.1.0.11"
  screenshotpng /tmp/x.png` (guest-resolution PNG, 360x800).
- **Frozen display (byte-identical screenshots) = lipstick crashed**
  (llvmpipe; kernel log shows `QSGRenderThread ... segfault ...
  exe="/usr/bin/lipstick"`). Fix:
  `ssh defaultuser@... 'systemctl --user restart lipstick.service'`.
  The app dies with the compositor — relaunch it. Keep to ONE app instance.
- **Host mouse input dead**: the VM pointing device must be **USB Tablet**
  (`VBoxManage modifyvm "<vm>" --mouse usbtablet`, VM powered off) and mouse
  integration toggled with **Host+I** (Right Ctrl+I) while the VM window is
  focused — with integration on, pointer events go to devices lipstick never
  reads. After a VM restart the toggle may need repeating. lipstick's input
  fds are event0–4 + `/dev/vboxguest` (read by `libvboxtouchplugin.so`).
- **Launch the app via invoker** so lipstick focuses it (a plain ssh launch
  displays but may not receive input):
  ```bash
  ssh -p 2223 -i ~/SailfishOS/vmshare/ssh/private_keys/sdk defaultuser@127.0.0.1 \
    'export XDG_RUNTIME_DIR=/run/user/100000 \
     DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/100000/dbus/user_bus_socket; \
     nohup invoker -s --type=silica-qt5 /usr/bin/harbour-pheme >/tmp/app.out 2>&1 &'
  ```
- **Kill the app by pid, never `pkill -f harbour-pheme` from a script** —
  the script's own cmdline contains the pattern and pkill kills the ssh
  session (rc 255). Use `ps aux | grep "[h]arbour-pheme" | awk '{print $1}'`
  and `kill -9` those pids. Guest `ps aux` columns are `$1=PID $2=USER`
  (busybox); `pgrep -x` is unreliable on the guest.
- **Screen lock** (as defaultuser): `gdbus call --system --dest com.nokia.mce
  --object-path /com/nokia/mce/request --method
  com.nokia.mce.request.req_tklock_mode_change "unlocked"` (or `"locked"`).
- **Click coordinates**: capture the VM client window with
  `LD_LIBRARY_PATH= DISPLAY=:0 import -display :0 -window <id> win.png`
  (find the client id via `xwininfo -root -tree` — the "VirtualBox Machine"
  child; `xdotool getwindowgeometry` reports frame-relative coords). The
  guest display is letterboxed inside the client (bars are gray (42,42,42));
  detect its bbox with PIL and map guest→root linearly. Host root
  screenshots (ffmpeg x11grab / PIL ImageGrab) are black under Xwayland —
  capture the window instead.
- **Keyboard injection works**: `VBoxManage controlvm "<vm>"
  keyboardputscancode 1e 9e` (hex bytes WITHOUT the `0x` prefix) reaches the
  guest AT keyboard (event3), which lipstick reads.
