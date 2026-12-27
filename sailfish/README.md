# Pheme for Sailfish OS

## Description

**Pheme for Sailfish OS** is a native Qt/QML (Silica) client for
[Pheme](https://forge.mielle.dev/MielleLabs/pheme), the decentralised,
ActivityPub-federated review platform. It lets you browse location-based
reviews from any federated Pheme server, read review details, and publish
your own reviews with a star rating and your current GPS position.

The app talks to the server's public JSON API:

| Feature | Endpoint |
| --- | --- |
| Login / session | `POST /login` (form) with `Accept: application/json` → 200 JSON (so the session cookie is on the final response; browsers still get the 303), session cookie |
| Current user | `GET /api/me` |
| List reviews | `GET /api/reviews?limit=&offset=&scope=&q=` |
| Review detail | `GET /api/reviews/{id}` |
| Publish review | `POST /api/reviews` (JSON, `X-CSRFToken` header) |
| Delete own review | `DELETE /api/reviews/{id}` |
| Place search | `GET /api/geocode?q=` |
| Server metadata | `GET /api/meta` |

Authentication uses the server's session cookie plus the double-submit
CSRF scheme: the `csrftoken` cookie value is sent back as the
`X-CSRFToken` header on every unsafe request. Both are handled
automatically by the C++ `PhemeClient` (`src/phemeclient.{h,cpp}`); the
server URL, username and session survive restarts via `QSettings`.

The main screen is an on-device **vector map**: MapLibre Native through
the `mapbox-gl-qml` QML bindings (Chum package `mapboxgl-qml`,
Qt 5.6-compatible) over [OpenFreeMap](https://openfreemap.org) vector
tiles (free, no API key). Five basemap styles — Liberty, Bright, Positron,
Dark, Fiord — are switchable from the pull-down menu and persisted via
`QSettings`. Review pins are GeoJSON circle + rating-symbol layers added
on top of the style, so they survive style changes; tapping a pin opens
the review. Required attribution (© OpenFreeMap · © OpenMapTiles · ©
OpenStreetMap contributors) is drawn on the map. Packaging note: the
MapLibre engine + QML plugin are **bundled inside the RPM** (vendored from
the Chum packages `mapboxgl-qml`/`qmaplibregl`, see `vendor/README.md`) —
`mapboxgl-qml` is not on Jolla's harbour allowlist, so a `Requires:` on it
can never pass validation. The bundle installs to
`/usr/share/harbour-pheme/{MapboxMap,lib}` and the RPM passes harbour
validation (verified with the pinned CI validator).

Qt 5.6 notes (Sailfish 5.1): the QML JS engine has **no `Promise`** —
`qml/js/api.js` is callback-based for that reason. And Qt follows redirects
automatically, dropping intermediate `Set-Cookie`, so the client sends
`Accept: application/json` on `POST /login` and the server answers with a
200 JSON (cookie on the final response) instead of the browser's 303.

Screens:

1. **Login** — server URL + credentials (skipped when a saved session is
   still valid).
2. **Map** (main screen after login) — on-device vector basemap with one
   pin per geotagged review, an aim target marking the map center, zoom
   buttons, a ＋ button and pull-down entries to add a review at the
   center, and place search bounded to the visible viewport. Tapping a
   pin opens that review.
3. **Map style** — pull-down → *Map style*: five basemap styles, current
   one highlighted; the choice is persisted and applied on the next launch.
4. **Reviews** — pull-down menu (refresh, search, scope all/local/
   following, logout), list of review cards with star rating, place name
   and author.
5. **Review detail** — full text, rating, place, author, date; authors can
   delete their own review.
6. **New review** — GPS position via `PositionSource`, place search through
   the server's Nominatim proxy, 1–5 star rating, text.

## Test cases

Run these against a local dev server (`uv run pheme` with `uv run
bootstrap` seed data) or any reachable Pheme instance. Expected results
assume the seeded `alice` account.

| ID | Test case | Steps | Expected result |
| --- | --- | --- | --- |
| TC-01 | Login with valid credentials | Enter server URL, `alice`, correct password → **Sign in** | Map page opens with review pins; `GET /api/me` returns 200 |
| TC-02 | Login with wrong password | `alice` + wrong password → **Sign in** | Error banner "Invalid username or password."; stays on Login page; `GET /api/me` returns 401 |
| TC-03 | Session persistence | Log in, close the app, relaunch | Map page opens directly (saved session validated via `/api/me`); no login prompt |
| TC-04 | Fetch review list | On Reviews page, pull down → **Refresh** | Cards appear for seeded reviews; each shows ★ rating, place name, author `alice`, relative date |
| TC-05 | Search filter | Type "sourdough" in search field | Only matching reviews listed (`q=sourdough`); clearing restores full list |
| TC-06 | Scope filter | Pull down → **Scope: local** then **Scope: all** | `local` shows only local actors' reviews; `all` shows federated ones too |
| TC-07 | Review detail | Tap a review card | Detail page shows full content, stars, place name/address, author, date |
| TC-08 | Create review (logged in) | ＋ → GPS fix acquired → search place "Ferry Building" → pick result → 4★ → text → **Publish** | New card appears at top of list; `GET /api/reviews` contains it with correct `latitude`/`longitude`/`place_name`; `POST` sent `X-CSRFToken` |
| TC-09 | Create review validation | Publish with empty text or no GPS fix | Publish button disabled / error shown; no request sent |
| TC-10 | Delete own review | Open own review → pull down → **Delete** → confirm | Review removed from list; `DELETE /api/reviews/{id}` returned 200 |
| TC-11 | Cannot delete others' review | Open a federated/other review | No **Delete** menu item offered |
| TC-12 | Logout | Pull down → **Log out** | Back on Login page; `GET /api/me` now 401; saved session cleared |
| TC-13 | Server unreachable | Set server URL to `http://10.255.255.1:8000` → Refresh | "Cannot reach server" error shown; app does not crash |
| TC-14 | Suspended account | Log in as a suspended user | Error "This account has been suspended." shown |

## How to test

### 1. Prepare a Pheme server

```bash
git clone https://forge.mielle.dev/MielleLabs/pheme.git pheme-server
cd pheme-server
uv sync
cp .env.example .env          # set SECRET_KEY at minimum
uv run bootstrap               # creates actor "alice" + sample reviews
uv run pheme                   # serves on http://localhost:8000
```

If testing on a physical device, use the machine's LAN IP instead of
`localhost` (e.g. `http://192.168.1.20:8000`) and make sure the phone and
the server are on the same network.

### 2. Build the app

Requires the [Sailfish OS SDK](https://docs.sailfishos.org/Tools/Sailfish_SDK/Installation/)
(Sailfish IDE, a customised Qt Creator — see also
[Your First App](https://docs.sailfishos.org/Develop/Apps/Your_First_App/)).
The SDK binary lives at `~/SailfishOS/bin/sfdk`.

On first use, pick a build target (list the installed ones with
`sfdk tools list`; the emulator target is the `i486` one) and make it
persistent:

```bash
~/SailfishOS/bin/sfdk config --global target=SailfishOS-5.1.0.11-i486
```

Then build:

```bash
cd sailfish
~/SailfishOS/bin/sfdk build
```

> [!Tip]
> The SDK build engine can run in **Docker instead of VirtualBox** on
> Linux/Windows (Docker ≥ 19.03): re-run the SDK installer with
> `build-engine-type=docker` (non-interactive:
> `./SailfishOSSDK-*.run non-interactive=1 accept-licenses=1 build-engine-type=docker`).
> With a Docker engine, VirtualBox is only needed for the emulator —
> `sfdk build`/`sfdk deploy` to a physical phone work without it.

This produces `rpm/RPMS/<arch>/harbour-pheme-<version>-<release>.<arch>.rpm`.

### 3. Deploy to the emulator or a device

`sfdk deploy` installs the freshly built RPM over SSH, but it needs a
registered, running device (`sfdk device list` must show one — there is
no `--device` flag; select it via config):

```bash
~/SailfishOS/bin/sfdk device list                      # shows registered devices
~/SailfishOS/bin/sfdk config --global device="<name>"  # e.g. the emulator
cd sailfish
~/SailfishOS/bin/sfdk deploy --sdk
```

**Emulator:** the Sailfish emulator needs VirtualBox. Install it, then
start the emulator from Sailfish IDE (Qt Creator → *Devices* → Sailfish
OS Emulator → ▶); it registers itself as a device automatically.

> [!Tip]
> If `sfdk deploy` fails with "Failed to start the emulator" while the
> emulator is already running (e.g. `VBoxManage` broken by a polluted
> `LD_LIBRARY_PATH`), deploy manually instead:
>
> ```bash
> scp -P 2223 -i ~/SailfishOS/vmshare/ssh/private_keys/sdk \
>     RPMS/harbour-pheme-*.rpm defaultuser@127.0.0.1:/tmp/
> ssh -p 2223 -i ~/SailfishOS/vmshare/ssh/private_keys/sdk root@127.0.0.1 \
>     'pkcon install-local -y /tmp/harbour-pheme-*.rpm && pkill -f harbour-pheme'
> ```
>
> Always `pkill -f harbour-pheme` after installing: the mapplauncherd
> booster keeps the old process alive, so without killing it the app
> icon relaunches the previous build.
> Also make sure the source tree is world-readable before building —
> `sailfishapp` preserves file modes into the RPM, and QML files installed
> as `600` make the app crash on launch with "File not found".

**Physical phone:** enable *Settings → System → Developer mode*, connect
via USB or the same WLAN, and add the device in Qt Creator's *Devices*
page (or it appears once developer mode is on). Then set `device` as
above and deploy.

The app icon **Pheme** then appears in the app grid.

### 4. Run the test cases

Launch the app and execute TC-01 … TC-14 from the table above on the
emulator first, then on a physical device (GPS-dependent cases TC-08/TC-09
need real hardware or the emulator's mocked position: *Emulator →
VirtualBox/Qt Creator device settings → set a GPS fix*).

### 5. API-level tests without a device (build engine harness)

`tests/api-harness/` compiles the app's real `PhemeClient` against the SDK
target Qt inside the build engine and runs the login → list → search →
create → delete → logout sequence against a live server (covers TC-01,
TC-02, TC-04, TC-05, TC-08, TC-10, TC-12 at the API layer):

```bash
# Terminal 1: dev server reachable from the engine (Docker gateway IP)
cd .. && HOST=0.0.0.0 uv run pheme

# Terminal 2: build + run the harness in the build engine
~/SailfishOS/bin/sfdk engine exec sailfish/tests/api-harness/build-and-run.sh \
    172.17.0.1 alice <password>
# (first arg = host IP as seen from the engine: 172.17.0.1 for the Docker
#  engine, 10.0.2.2 for the VirtualBox engine)
```

Expected output: `PASS` lines for each test case, ending in
`ALL TESTS PASSED`. Note: `POST /login` is rate-limited to 5/min — wait a
minute between harness runs.

The same harness binary can also run **on the emulator** (build it with
`sfdk engine exec`, `scp` it over, run with `QT_QPA_PLATFORM=offscreen`), e.g.
against the host dev server via `http://10.0.2.2:8000` — that is how the
Qt 5.6-on-device quirks (303 redirect cookie loss, UI hang on failed
login) were found and fixed.

### 6. API-level smoke test with curl (no SDK needed)

Verify the exact requests the app makes, with `curl`:

```bash
BASE=http://localhost:8000
# TC-01/02 login (form-encoded, cookie jar keeps session + csrftoken)
curl -c jar.txt -b jar.txt -d "username=alice&password=<pw>" -o /dev/null -w "%{http_code}\n" $BASE/login
# CSRF token = csrftoken cookie; send it as X-CSRFToken on unsafe requests
CSRF=$(grep csrftoken jar.txt | awk '{print $NF}')
curl -b jar.txt -H "X-CSRFToken: $CSRF" $BASE/api/me                 # {"username":"alice",...}
curl -b jar.txt "$BASE/api/reviews?limit=5&scope=all"                 # JSON array
curl -b jar.txt -H "X-CSRFToken: $CSRF" -H "Content-Type: application/json" \
  -d '{"content":"Great app test","rating":5,"latitude":37.7955,"longitude":-122.3937,"place_name":"Test POI","place_address":""}' \
  $BASE/api/reviews                                                    # 200 + review JSON
```

## Project layout

```
sailfish/
├── README.md                  ← this file
├── harbour-pheme.pro          ← qmake project
├── harbour-pheme.desktop      ← launcher entry
├── rpm/harbour-pheme.spec     ← RPM packaging for Jolla Harbour
├── icons/                     ← app grid icons (86x86 … 172x172)
├── src/
│   ├── main.cpp               ← registers PhemeClient, loads QML
│   ├── phemeclient.h/.cpp     ← JSON API client (cookies + CSRF handled here)
└── qml/
    ├── harbour-pheme.qml      ← ApplicationWindow, page stack
    ├── js/api.js              ← thin JS wrapper around PhemeClient
    ├── pages/                 ← LoginPage, MapPage, MapStylePage, ReviewsPage, ReviewDetailPage, NewReviewPage, SearchResultsPage, PlacePage, ProfilePage, AdminPage
    └── components/            ← ReviewCard, RatingStars
```

## Licence

GNU Affero General Public License v3.0 only (AGPL-3.0-only) — see the
top-level [LICENSE](../LICENSE).
