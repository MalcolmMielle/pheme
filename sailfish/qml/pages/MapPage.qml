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
    function lonToX(lon, z) { return (lon + 180.0) / 360.0 * 256.0 * Math.pow(2, z) }
    function latToY(lat, z) {
        var r = lat * Math.PI / 180.0
        return (1.0 - Math.log(Math.tan(r) + 1.0 / Math.cos(r)) / Math.PI) / 2.0 * 256.0 * Math.pow(2, z)
    }
    function xToLon(px, z) { return px / (256.0 * Math.pow(2, z)) * 360.0 - 180.0 }
    function yToLat(py, z) {
        // Qt 5.6's JS engine has no Math.sinh — use exp.
        var r = Math.PI * (1 - 2 * py / (256.0 * Math.pow(2, z)))
        var sinh = (Math.exp(r) - Math.exp(-r)) / 2
        return Math.atan(sinh) * 180.0 / Math.PI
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
        map.addSource("reviews", {
            type: "geojson",
            data: JSON.stringify({ type: "FeatureCollection", features: features })
        })
        map.addLayer("review-pins", {
            type: "circle",
            source: "reviews",
            paint: {
                "circle-color": colorHex(Theme.highlightColor),
                "circle-radius": 11,
                "circle-stroke-width": 2,
                "circle-stroke-color": colorHex(Theme.primaryColor)
            }
        })
        map.addLayer("review-ratings", {
            type: "symbol",
            source: "reviews",
            layout: {
                "text-field": "{rating}",
                "text-size": 11,
                "text-font": ["Noto Sans Bold"],
                "text-allow-overlap": true
            },
            paint: { "text-color": "#ffffff" }
        })
    }

    // Map tap: within ~15 px of a review pin, open that review (mirrors
    // the old per-pin MouseArea); any other tap is ignored, like the old
    // slippy map's background.
    function onMapClicked(geocoordinate, degLatPerPixel, degLonPerPixel) {
        var nearbyLat = 15 * degLatPerPixel
        var nearbyLon = 15 * degLonPerPixel
        for (var i = 0; i < pinModel.count; i++) {
            var r = pinModel.get(i).review
            if (Math.abs(parseFloat(r.latitude) - geocoordinate.latitude) < nearbyLat &&
                Math.abs(parseFloat(r.longitude) - geocoordinate.longitude) < nearbyLon) {
                pageStack.push(Qt.resolvedUrl("ReviewDetailPage.qml"), { review: r })
                return
            }
        }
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
