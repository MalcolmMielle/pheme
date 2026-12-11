import QtQuick 2.6
import Sailfish.Silica 1.0
import "../js/api.js" as Api

// Map view: a self-contained slippy map (Web Mercator) over OpenStreetMap
// tiles fetched directly over HTTPS, with one pin per geotagged review.
//
// We deliberately do NOT use QtLocation's Map/osm plugin: the Qt 5.4.2
// plugin shipped on Sailfish requests tiles over plain HTTP, OSM answers
// 301 -> HTTPS, and Qt 5.6 does not follow redirects, so the map renders
// blank. Plain QML Images over HTTPS sidestep the plugin entirely.
Page {
    id: mapPage

    property string scope: "all"
    property bool loading: false
    // When the configured server does not offer /api/tiles (older backend),
    // fall back to fetching tiles directly from OSM.
    property bool useProxy: true

    // Fixed default view: France.
    property real centerLat: 46.6
    property real centerLon: 2.3
    property int zoom: 6

    function lonToX(lon, z) { return (lon + 180.0) / 360.0 * 256.0 * Math.pow(2, z) }
    function latToY(lat, z) {
        var r = lat * Math.PI / 180.0
        return (1.0 - Math.log(Math.tan(r) + 1.0 / Math.cos(r)) / Math.PI) / 2.0 * 256.0 * Math.pow(2, z)
    }

    // Tile source priority: the Pheme server's /api/tiles proxy (when the
    // server offers it), else OSM directly — in the direct case the tile is
    // downloaded by PhemeClient with a policy-compliant User-Agent and cached
    // on disk, and the Image loads the local file.
    function proxyUrl(z, x, y) {
        return phemeClient.serverUrl + "/api/tiles/" + z + "/" + x + "/" + y + ".png"
    }

    function refreshTiles() {
        tileModel.clear()
        var z = zoom
        var cx = lonToX(centerLon, z)
        var cy = latToY(centerLat, z)
        var x0 = Math.floor((cx - viewport.width / 2) / 256)
        var x1 = Math.floor((cx + viewport.width / 2) / 256)
        var y0 = Math.floor((cy - viewport.height / 2) / 256)
        var y1 = Math.floor((cy + viewport.height / 2) / 256)
        var maxTile = Math.pow(2, z) - 1
        for (var ty = Math.max(0, y0); ty <= Math.min(maxTile, y1); ty++)
            for (var tx = Math.max(0, x0); tx <= Math.min(maxTile, x1); tx++)
                addTile(z, tx, ty)
    }

    function addTile(z, tx, ty) {
        var src = ""
        if (useProxy && phemeClient.serverUrl.length > 0) {
            src = proxyUrl(z, tx, ty)
        } else {
            var cached = phemeClient.tileCachePath(z, tx, ty)
            if (cached.length > 0) {
                src = "file://" + cached
            } else {
                Api.tile(z, tx, ty, function(path) { setTileSrc(z, tx, ty, "file://" + path) },
                         function(err) { console.warn("tile fetch failed: " + err) })
            }
        }
        tileModel.append({ z: z, tx: tx, ty: ty, px: tx * 256, py: ty * 256, src: src })
    }

    function setTileSrc(z, tx, ty, src) {
        for (var i = 0; i < tileModel.count; i++) {
            var it = tileModel.get(i)
            if (it.z === z && it.tx === tx && it.ty === ty)
                tileModel.setProperty(i, "src", src)
        }
    }

    Column {
        anchors.fill: parent

        PageHeader {
            id: mapHeader
            title: ""
            Label {
                anchors {
                    left: parent.left
                    leftMargin: Theme.horizontalPageMargin
                    verticalCenter: parent.verticalCenter
                }
                text: "Map"
                color: Theme.primaryColor
                font.pixelSize: Theme.fontSizeLarge
            }
        }

        Item {
            id: viewport
            width: parent.width
            height: parent.height - mapHeader.height
            clip: true

            // --- tile layer ---
            Repeater {
                model: ListModel { id: tileModel }
                delegate: Image {
                    width: 256; height: 256
                    x: model.px - mapPage.lonToX(mapPage.centerLon, mapPage.zoom) + viewport.width / 2
                    y: model.py - mapPage.latToY(mapPage.centerLat, mapPage.zoom) + viewport.height / 2
                    source: model.src
                    cache: true
                    asynchronous: true
                    onStatusChanged: {
                        // Proxy missing/unreachable on this server → switch to
                        // direct OSM tiles fetched with an identifying User-Agent.
                        if (status === Image.Error && mapPage.useProxy) {
                            mapPage.useProxy = false
                            tileRefresh.restart()
                        }
                    }
                }
            }

            // --- pan (below the pins so pin taps still work) ---
            MouseArea {
                anchors.fill: parent
                drag.target: null
                property real startX: 0
                property real startY: 0
                property real startLon: 0
                property real startLat: 0
                onPressed: {
                    startX = mouse.x; startY = mouse.y
                    startLon = mapPage.centerLon; startLat = mapPage.centerLat
                }
                onPositionChanged: {
                    if (!pressed) return
                    var z = mapPage.zoom
                    var scale = 256.0 * Math.pow(2, z)
                    var dLon = (startX - mouse.x) / scale * 360.0
                    var dLatPx = (startY - mouse.y) / scale * 256.0
                    mapPage.centerLon = startLon + dLon
                    // latitude from pixel delta (inverse mercator, approximate)
                    var y0 = mapPage.latToY(startLat, z)
                    var r = Math.PI * (1 - 2 * (y0 + dLatPx) / (256.0 * Math.pow(2, z)))
                    mapPage.centerLat = Math.atan(Math.sinh(r)) * 180.0 / Math.PI
                }
            }

            // --- pins ---
            Repeater {
                model: ListModel { id: pinModel }
                delegate: Item {
                    property real px: mapPage.lonToX(model.review.longitude, mapPage.zoom)
                    property real py: mapPage.latToY(model.review.latitude, mapPage.zoom)
                    x: px - mapPage.lonToX(mapPage.centerLon, mapPage.zoom) + viewport.width / 2 - width / 2
                    y: py - mapPage.latToY(mapPage.centerLat, mapPage.zoom) + viewport.height / 2 - height
                    width: pinCircle.width
                    height: pinCircle.height + Theme.paddingSmall
                    Rectangle {
                        id: pinCircle
                        width: Theme.iconSizeMedium
                        height: width
                        radius: width / 2
                        color: Theme.highlightColor
                        border.color: Theme.primaryColor
                        border.width: 2
                        Label {
                            anchors.centerIn: parent
                            text: model.review.rating || ""
                            color: Theme.primaryColor
                            font.pixelSize: Theme.fontSizeSmall
                            font.bold: true
                        }
                    }
                    Rectangle {
                        anchors { top: pinCircle.bottom; horizontalCenter: pinCircle.horizontalCenter }
                        width: 4
                        height: Theme.paddingSmall
                        color: Theme.highlightColor
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: pageStack.push(Qt.resolvedUrl("ReviewDetailPage.qml"), { review: model.review })
                    }
                }
            }

            // Required attribution (OSM tile usage policy).
            Label {
                anchors { left: parent.left; bottom: parent.bottom; margins: Theme.paddingSmall }
                text: "© OpenStreetMap contributors"
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryColor
                opacity: 0.8
            }
        }
    }

    BusyIndicator {
        anchors.centerIn: parent
        running: loading
        size: BusyIndicatorSize.Large
    }

    // Switch to the review list (logout lives in the list's pull-down menu).
    IconButton {
        anchors {
            top: parent.top
            right: parent.right
            topMargin: Theme.paddingMedium
            rightMargin: Theme.horizontalPageMargin
        }
        icon.source: "image://theme/icon-m-menu"
        onClicked: pageStack.push(Qt.resolvedUrl("ReviewsPage.qml"))
    }

    // Zoom controls on the right edge, bottom — each button has its own
    // background so the symbols stay readable over map tiles.
    Column {
        anchors {
            right: parent.right
            bottom: parent.bottom
            margins: Theme.paddingLarge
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
                        if (modelData === "+" && mapPage.zoom < 19) mapPage.zoom++
                        else if (modelData === "−" && mapPage.zoom > 1) mapPage.zoom--
                    }
                }
            }
        }
    }

    // Rebuild the visible tile set whenever center/zoom/size changes —
    // debounced so a drag does not fire a burst of tile requests (OSM's
    // tile policy rate-limits abusive clients).
    Timer {
        id: tileRefresh
        interval: 250
        repeat: false
        onTriggered: refreshTiles()
    }

    onCenterLatChanged: tileRefresh.restart()
    onCenterLonChanged: tileRefresh.restart()
    onZoomChanged: tileRefresh.restart()
    onStatusChanged: {
        if (status === PageStatus.Active) {
            load()
            refreshTiles()
        }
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
        }, function(err) {
            loading = false
            console.warn("fetch reviews for map failed: " + err)
        })
    }
}
