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
  The app therefore renders its own slippy map in plain QML
  (`qml/pages/MapPage.qml`): HTTPS tile `Image`s + Web-Mercator-projected
  pins, no QtLocation dependency.
