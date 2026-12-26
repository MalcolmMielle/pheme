import QtQuick 2.6
import Sailfish.Silica 1.0
import QtPositioning 5.3
import MapboxMap 1.0
import "../js/api.js" as Api

// Map view: on-device vector map (MapLibre Native through the
// mapbox-gl-qml bindings) over OpenFreeMap tiles, with one pin per
// geotagged review.
//
// Stack rationale:
// - QtLocation's osm plugin is broken on Sailfish (plain HTTP, and
//   Qt 5.6 does not follow the 301 -> HTTPS redirect), so it has never
//   been an option.
// - The previous hand-rolled raster slippy map (QML Images over the
//   backend's /api/tiles proxy) was replaced so the app can offer
//   switchable basemap styles like the web app.
// - OpenFreeMap was chosen as the tile provider because it serves plain
//   HTTPS z/x/y vector tiles, which this engine build can fetch
//   directly. tuiles.enliberte.fr (used by the web app) is pmtiles-only
//   and the SFOS qmaplibregl build has no pmtiles:// protocol handler
//   (verified on the emulator: requests are generated but no network
//   I/O ever happens).
//
// Requires the mapboxgl-qml package (Chum) — declared in the RPM spec.
Page {
    id: mapPage

    property string scope: "all"
    property bool loading: false

    // Cluster geometry, shared by the map style (refreshPins) and the tap
    // handler (onMapClicked) so the two can never drift apart.
    readonly property int clusterRadiusPx: 70        // engine clustering radius, logical px
    readonly property int clusterCircleRadiusPx: 46  // drawn cluster circle radius, logical px

    // Last tap pixel in map-item logical px, captured from the gesture
    // area's clicked(mouse) signal (fires just before clickedGeo).
    property real lastTapX: -1
    property real lastTapY: -1

    // Basemap styles offered by OpenFreeMap (all verified reachable at
    // https://tiles.openfreemap.org/styles/<id>). The selected id is
    // persisted by PhemeClient and applied through the map's styleUrl
    // binding below.
    readonly property var styleIds: ["liberty", "bright", "positron", "dark", "fiord"]
    readonly property var styleLabels: ["Liberty", "Bright", "Positron", "Dark", "Fiord"]
    function styleUrl(id) {
        return "https://tiles.openfreemap.org/styles/" + (id.length > 0 ? id : "liberty")
    }

    // --- Web Mercator helpers, kept for viewportBounds() ---
    // MapLibre uses 512px tiles (verified on the emulator via
    // queryCoordinateForPixel: degLonPerPixel at zoom 6 = 360/(512*2^6)),
    // so the world size at zoom z is 512 * 2^z px.
    function lonToX(lon, z) { return (lon + 180.0) / 360.0 * 512.0 * Math.pow(2, z) }
    function latToY(lat, z) {
        var r = lat * Math.PI / 180.0
        return (1.0 - Math.log(Math.tan(r) + 1.0 / Math.cos(r)) / Math.PI) / 2.0 * 512.0 * Math.pow(2, z)
    }
    function xToLon(px, z) { return px / (512.0 * Math.pow(2, z)) * 360.0 - 180.0 }
    function yToLat(py, z) {
        // Qt 5.6's JS engine has no Math.sinh — use exp.
        var r = Math.PI * (1 - 2 * py / (512.0 * Math.pow(2, z)))
        var sinh = (Math.exp(r) - Math.exp(-r)) / 2
        return Math.atan(sinh) * 180.0 / Math.PI
    }

    // Center the view on a geocoordinate and zoom about the center pixel.
    // (This binding version ignores the anchor argument of setZoomLevel —
    // verified on the emulator: zoom always happens about the map center —
    // so anchoring is done by setting the center explicitly.)
    function zoomToCenter(newZoom, geo) {
        map.center = QtPositioning.coordinate(geo.latitude, geo.longitude)
        map.setZoomLevel(newZoom, Qt.point(map.width / 2, map.height / 2))
    }

    // Geographic bounds of the currently visible map area, for bounding
    // the place search to what is on screen.
    function viewportBounds() {
        var z = map.zoomLevel
        var cx = lonToX(map.center.longitude, z)
        var cy = latToY(map.center.latitude, z)
        return {
            minLat: yToLat(cy + viewport.height / 2, z),
            maxLat: yToLat(cy - viewport.height / 2, z),
            minLng: xToLon(cx - viewport.width / 2, z),
            maxLng: xToLon(cx + viewport.width / 2, z)
        }
    }

    // QML color -> "#rrggbb" string for style paint properties.
    function colorHex(c) { return String(c) }

    // (Re)add the review pins source and layers. addSource/addLayer are
    // upserts in these bindings, and runtime sources/layers survive style
    // changes — so calling this after every reviews fetch and on every
    // style load keeps the pins correct in all cases.
    function refreshPins() {
        var features = []
        for (var i = 0; i < pinModel.count; i++) {
            var r = pinModel.get(i).review
            features.push({
                type: "Feature",
                properties: { rating: String(r.rating || "") },
                geometry: {
                    type: "Point",
                    coordinates: [parseFloat(r.longitude), parseFloat(r.latitude)]
                }
            })
        }
        // Sizes are in Qt logical pixels: the map is pinned to pixelRatio 1
        // (see MapboxMap below), so one style px = one logical px — the same
        // unit the Silica UI lays out in. Nearby pins are clustered by the
        // engine so overlapping circles never stack digits on top of each
        // other; a cluster shows its review count instead of a rating.
        map.addSource("reviews", {
            type: "geojson",
            data: JSON.stringify({ type: "FeatureCollection", features: features }),
            cluster: true,
            clusterRadius: mapPage.clusterRadiusPx,
            clusterMaxZoom: 18
        })
        map.addLayer("review-clusters", {
            type: "circle",
            source: "reviews",
            filter: ["has", "point_count"],
            paint: {
                // Clusters deliberately look different from review pins:
                // a pin's digit is a rating (1-5), a cluster's digit is a
                // review count — same numeral, different meaning, so color
                // (contrasting blue vs ambience highlight), ring (light vs
                // dark) and size must all differ. Pins keep the dark ring.
                "circle-color": "#3D7EBB",
                "circle-radius": mapPage.clusterCircleRadiusPx,
                "circle-stroke-width": 3,
                "circle-stroke-color": "rgba(255,255,255,0.9)"
            }
        })
        map.addLayer("review-cluster-counts", {
            type: "symbol",
            source: "reviews",
            filter: ["has", "point_count"],
            layout: {
                "text-field": "{point_count_abbreviated}",
                "text-size": 26,
                "text-font": ["Noto Sans Bold"],
                "text-allow-overlap": false,
                "text-halo-color": "rgba(0,0,0,0.55)",
                "text-halo-width": 3
            },
            paint: { "text-color": "#ffffff" }
        })
        map.addLayer("review-pins", {
            type: "circle",
            source: "reviews",
            filter: ["!", ["has", "point_count"]],
            paint: {
                "circle-color": colorHex(Theme.highlightColor),
                "circle-radius": 36,
                "circle-stroke-width": 3,
                "circle-stroke-color": "rgba(0,0,0,0.35)"
            }
        })
        map.addLayer("review-ratings", {
            type: "symbol",
            source: "reviews",
            filter: ["!", ["has", "point_count"]],
            layout: {
                "text-field": "{rating}",
                "text-size": 26,
                "text-font": ["Noto Sans Bold"],
                // Hide digits that would collide rather than stacking them
                // into an unreadable pile.
                "text-allow-overlap": false,
                // Dark halo keeps the white digit readable on the highlight
                // fill (white on salmon is only ~2.4:1 contrast without it).
                "text-halo-color": "rgba(0,0,0,0.55)",
                "text-halo-width": 3
            },
            paint: { "text-color": "#ffffff" }
        })
    }

    // Map tap behaviour:
    // - empty map: ignored (old slippy map background behaviour);
    // - single review pin: open that review;
    // - cluster (several reviews within clusterRadiusPx of each other):
    //   center the view on the cluster and zoom so it splits. The zoom step
    //   comes from the members' minimum spanning tree: the engine's
    //   clustering disconnects the group once the MST's largest edge exceeds
    //   clusterRadiusPx at the new zoom (screen distances double per level),
    //   which guarantees at least one fewer review in the cluster. The step
    //   is capped at 5 levels per tap so extremely co-located groups split
    //   over a few taps instead of one jarring jump. Centering on the
    //   centroid (where the engine draws the cluster circle) keeps the
    //   splitting pins on screen — anchoring at the raw tap pixel would
    //   throw them off-screen, since the tap can be a full circle radius
    //   away from the reviews.
    // Distances use the engine's own degrees-per-pixel at the tapped point
    // and the raw tap pixel from the gesture area's clicked(mouse) signal —
    // no projection math, so no tile-scale assumptions (MapLibre uses
    // 512px tiles; see the helpers above). Cluster membership is recomputed
    // client-side (the binding exposes no cluster query API) as a transitive
    // grouping at clusterRadiusPx — an approximation of the engine's
    // supercluster, exact for the tight groups that matter.
    function onMapClicked(geocoordinate, degLatPerPixel, degLonPerPixel) {
        if (!degLatPerPixel || !degLonPerPixel) return

        // Tap pixel from the gesture area's clicked(mouse) signal
        // (map-item logical px).
        var tx = mapPage.lastTapX
        var ty = mapPage.lastTapY
        if (tx < 0 || ty < 0) return

        // Review offsets from the tap in logical px, using the engine's own
        // degrees-per-pixel at the tapped point. The tap is the origin (0,0);
        // the y axis points north-up (screen y grows southward).
        var pts = []
        for (var i = 0; i < pinModel.count; i++) {
            var r = pinModel.get(i).review
            var lat = parseFloat(r.latitude)
            var lon = parseFloat(r.longitude)
            if (isNaN(lat) || isNaN(lon)) continue
            pts.push({
                review: r,
                x: (lon - geocoordinate.longitude) / degLonPerPixel,
                y: (geocoordinate.latitude - lat) / degLatPerPixel
            })
        }
        if (pts.length === 0) return

        // Nearest review to the tap (the tap is the origin).
        var nearest = 0
        var nearestD2 = Infinity
        for (var j = 0; j < pts.length; j++) {
            var d2 = pts[j].x * pts[j].x + pts[j].y * pts[j].y
            if (d2 < nearestD2) { nearestD2 = d2; nearest = j }
        }
        var reach = mapPage.clusterRadiusPx + mapPage.clusterCircleRadiusPx
        if (nearestD2 > reach * reach) return  // empty map

        // Grow the cluster containing the nearest review (BFS): any review
        // within clusterRadiusPx of a member joins, transitively.
        var inCluster = {}
        inCluster[nearest] = true
        var queue = [nearest]
        while (queue.length > 0) {
            var cur = queue.shift()
            for (var k = 0; k < pts.length; k++) {
                if (inCluster[k]) continue
                var kdx = pts[k].x - pts[cur].x
                var kdy = pts[k].y - pts[cur].y
                if (kdx * kdx + kdy * kdy <= mapPage.clusterRadiusPx * mapPage.clusterRadiusPx) {
                    inCluster[k] = true
                    queue.push(k)
                }
            }
        }

        var members = []
        for (var key in inCluster) members.push(pts[key])

        if (members.length === 1) {
            // Individual pin: open the review if the tap is on it.
            if (nearestD2 <= mapPage.clusterRadiusPx * mapPage.clusterRadiusPx)
                pageStack.push(Qt.resolvedUrl("ReviewDetailPage.qml"), { review: members[0].review })
            return
        }

        // Cluster: centroid (tap-relative), used for the hit test.
        var sumX = 0, sumY = 0
        for (var a = 0; a < members.length; a++) {
            sumX += members[a].x
            sumY += members[a].y
        }
        var ccx = sumX / members.length
        var ccy = sumY / members.length

        // Only zoom when the tap (origin) is on the drawn cluster circle (+ slack).
        var hitRadius = mapPage.clusterCircleRadiusPx + 20
        if (ccx * ccx + ccy * ccy > hitRadius * hitRadius) return

        // Zoom step from the members' minimum spanning tree (Prim): the
        // largest MST edge is the last link the engine's clustering breaks,
        // so zooming until it exceeds clusterRadiusPx splits the group.
        var n = members.length
        var inMst = {}
        inMst[0] = true
        var mstMaxD2 = 0
        for (var added = 1; added < n; added++) {
            var bestD2 = Infinity, bestJ = -1
            for (var i2 = 0; i2 < n; i2++) {
                if (inMst[i2]) continue
                for (var j2 = 0; j2 < n; j2++) {
                    if (!inMst[j2]) continue
                    var edx = members[i2].x - members[j2].x
                    var edy = members[i2].y - members[j2].y
                    var ed2 = edx * edx + edy * edy
                    if (ed2 < bestD2) { bestD2 = ed2; bestJ = i2 }
                }
            }
            if (bestJ >= 0) {
                inMst[bestJ] = true
                if (bestD2 > mstMaxD2) mstMaxD2 = bestD2
            }
        }
        var mstMax = Math.sqrt(mstMaxD2)
        var dz
        if (mstMax <= 0)
            dz = 5  // identical positions: zoom progressively
        else
            dz = Math.max(1, Math.min(5, Math.floor(Math.log(mapPage.clusterRadiusPx / mstMax) / Math.LN2) + 1))
        var newZoom = Math.min(map.zoomLevel + dz, map.maximumZoomLevel)
        if (newZoom <= map.zoomLevel) {
            // Already at maximum zoom and still clustered (identical
            // coordinates): fall back to opening the nearest review.
            pageStack.push(Qt.resolvedUrl("ReviewDetailPage.qml"), { review: pts[nearest].review })
            return
        }

        // Center on the cluster centroid (the mean of the member reviews —
        // where the engine draws the cluster circle) so the splitting pins
        // stay on screen, then zoom about the center pixel.
        var sumLat = 0, sumLon = 0
        for (var m = 0; m < n; m++) {
            sumLat += parseFloat(members[m].review.latitude)
            sumLon += parseFloat(members[m].review.longitude)
        }
        mapPage.zoomToCenter(newZoom, QtPositioning.coordinate(sumLat / n, sumLon / n))
    }

    ListModel { id: pinModel }

    Column {
        anchors.fill: parent

        // Gap kept clear of the screen's top edge so the system top-edge
        // swipe (Events view) still works.
        Item {
            id: topGap
            width: parent.width
            height: Theme.paddingLarge
        }

        // Header strip hosting the pull-down menu and the search field.
        // The map consumes all drag gestures for panning, so the pulley
        // cannot live on the map itself — the strip is a separate
        // flickable above the map surface, and any drag starting on the
        // header (or the search field's label area) pulls the menu down.
        SilicaFlickable {
            id: headerStrip
            width: parent.width
            height: stripContent.height
            contentHeight: stripContent.height

            PullDownMenu {
                MenuItem {
                    text: "Add review"
                    onClicked: openNewReview()
                }
                MenuItem {
                    text: "Map style"
                    onClicked: pageStack.push(Qt.resolvedUrl("MapStylePage.qml"), {
                        styleIds: mapPage.styleIds,
                        styleLabels: mapPage.styleLabels
                    })
                }
                MenuItem {
                    text: "All reviews"
                    onClicked: pageStack.push(Qt.resolvedUrl("ReviewsPage.qml"))
                }
                MenuItem {
                    text: "Profile"
                    onClicked: pageStack.push(Qt.resolvedUrl("ProfilePage.qml"))
                }
                // Further pulley entries can be added here later.
            }

            Column {
                id: stripContent
                width: parent.width

                PageHeader {
                    title: ""
                    Label {
                        anchors {
                            left: parent.left
                            leftMargin: Theme.horizontalPageMargin
                            verticalCenter: parent.verticalCenter
                        }
                        text: "Pheme"
                        color: Theme.primaryColor
                        font.pixelSize: Theme.fontSizeLarge
                    }
                }

                SearchField {
                    id: searchField
                    width: parent.width
                    placeholderText: "Search places…"
                    EnterKey.iconSource: "image://theme/icon-m-enter-accept"
                    EnterKey.onClicked: {
                        var q = text.trim()
                        focus = false
                        if (q.length > 0)
                            pageStack.push(Qt.resolvedUrl("SearchResultsPage.qml"), {
                                query: q,
                                bounds: mapPage.viewportBounds()
                            })
                    }
                }
            }
        }

        Item {
            id: viewport
            width: parent.width
            height: parent.height - topGap.height - headerStrip.height
            clip: true

            // --- vector basemap + gestures ---
            MapboxMap {
                id: map
                anchors.fill: parent

                // Render 1 engine px = 1 Qt logical px. The binding otherwise
                // defaults pixelRatio to the window's devicePixelRatio, which
                // on HiDPI screens shrinks all style sizes (pins, basemap
                // labels) relative to the Silica UI laid out in logical px.
                pixelRatio: 1

                // Fixed default view: France.
                center: QtPositioning.coordinate(46.6, 2.3)
                zoomLevel: 6
                minimumZoomLevel: 1
                maximumZoomLevel: 18

                // On-disk tile cache (QStandardPaths::CacheLocation) so
                // repeat views do not re-hit OpenFreeMap.
                cacheDatabaseDefaultPath: true
                cacheDatabaseMaximalSize: 50 * 1024 * 1024

                styleUrl: mapPage.styleUrl(phemeClient.mapStyle)

                // Style finished loading -> (re)add the pins on top of it.
                onStyleJsonChanged: mapPage.refreshPins()

                MapboxMapGestureArea {
                    map: map
                    activeClickedGeo: true
                    // clicked(mouse) fires just before clickedGeo for the
                    // same tap — capture the raw pixel for the zoom anchor.
                    onClicked: function(mouse) {
                        mapPage.lastTapX = mouse.x
                        mapPage.lastTapY = mouse.y
                    }
                    onClickedGeo: function(geocoordinate, degLatPerPixel, degLonPerPixel) {
                        mapPage.onMapClicked(geocoordinate, degLatPerPixel, degLonPerPixel)
                    }
                }
            }

            // --- aim target ---
            // Marks the exact point that "Add review" (pulley / + button)
            // uses: the map center. Purely visual — no MouseArea, so taps
            // and drags still reach the map's gesture area below.
            Item {
                anchors.centerIn: parent
                width: Theme.iconSizeMedium + Theme.paddingSmall
                height: width
                Rectangle {
                    anchors.fill: parent
                    radius: width / 2
                    color: "transparent"
                    border.color: Theme.highlightColor
                    border.width: 2
                    opacity: 0.9
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width * 0.45
                    height: 2
                    color: Theme.highlightColor
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: 2
                    height: parent.height * 0.45
                    color: Theme.highlightColor
                }
            }

            // Required attribution (OpenFreeMap: "OpenFreeMap © OpenMapTiles.
            // Data from OpenStreetMap"). Background keeps it readable over
            // any basemap style, including Dark.
            Rectangle {
                anchors { left: parent.left; bottom: parent.bottom; margins: Theme.paddingSmall }
                width: attributionLabel.width + 2 * Theme.paddingSmall
                height: attributionLabel.height + Theme.paddingSmall
                radius: Theme.paddingSmall
                color: "#99000000"
                Label {
                    id: attributionLabel
                    anchors.centerIn: parent
                    text: "© OpenFreeMap · © OpenMapTiles · © OpenStreetMap contributors"
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: "#ffffff"
                }
            }
        }
    }

    BusyIndicator {
        anchors.centerIn: parent
        running: loading
        size: BusyIndicatorSize.Large
    }

    // Floating action button to add a review at the current map center —
    // much easier to reach than the pulley entry.
    IconButton {
        id: addReviewButton
        anchors {
            right: parent.right
            bottom: parent.bottom
            margins: Theme.paddingLarge
        }
        icon.source: "image://theme/icon-m-add"
        onClicked: openNewReview()
    }

    // Zoom controls on the right edge, just above the FAB — each button
    // has its own background so the symbols stay readable over the map.
    Column {
        anchors {
            right: parent.right
            bottom: addReviewButton.top
            bottomMargin: Theme.paddingMedium
            rightMargin: Theme.paddingLarge
        }
        spacing: Theme.paddingSmall
        Repeater {
            model: ["+", "−"]
            delegate: Item {
                width: Theme.iconSizeLarge
                height: Theme.iconSizeLarge
                Rectangle {
                    anchors.fill: parent
                    radius: width / 2
                    color: Theme.highlightColor
                    border.color: Theme.primaryColor
                    border.width: 2
                }
                Label {
                    anchors.centerIn: parent
                    text: modelData
                    color: Theme.primaryColor
                    font.pixelSize: Theme.fontSizeLarge
                    font.bold: true
                }
                MouseArea {
                    anchors.fill: parent
                    onClicked: {
                        // Zoom around the map center pixel.
                        var centerPx = Qt.point(map.width / 2, map.height / 2)
                        if (modelData === "+" && map.zoomLevel < map.maximumZoomLevel)
                            map.setZoomLevel(map.zoomLevel + 1, centerPx)
                        else if (modelData === "−" && map.zoomLevel > map.minimumZoomLevel)
                            map.setZoomLevel(map.zoomLevel - 1, centerPx)
                    }
                }
            }
        }
    }

    onStatusChanged: {
        if (status === PageStatus.Active)
            load()
    }

    // Open the new-review page with the current map center as the
    // review's location.
    function openNewReview() {
        pageStack.push(Qt.resolvedUrl("NewReviewPage.qml"), {
            hasPreset: true,
            latitude: map.center.latitude,
            longitude: map.center.longitude,
            hasFix: true
        })
    }

    function load() {
        loading = true
        Api.reviews(500, 0, scope, "", function(items) {
            pinModel.clear()
            for (var i = 0; i < items.length; i++) {
                var r = items[i]
                var lat = parseFloat(r.latitude)
                var lon = parseFloat(r.longitude)
                if (!isNaN(lat) && !isNaN(lon))
                    pinModel.append({ review: r })
            }
            loading = false
            refreshPins()
        }, function(err) {
            loading = false
            console.warn("fetch reviews for map failed: " + err)
        })
    }
}
