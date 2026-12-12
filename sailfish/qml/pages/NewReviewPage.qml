import QtQuick 2.6
import QtPositioning 5.2
import Sailfish.Silica 1.0
import "../js/api.js" as Api
import "../components"

Page {
    id: newReviewPage
    allowedOrientations: Orientation.Portrait

    property real latitude: 0
    property real longitude: 0
    property bool hasFix: false
    // When pushed from the map, the map center is the review location and
    // the GPS fix must not overwrite it.
    property bool hasPreset: false
    property int rating: 5
    property bool sending: false
    // Place picked from the server's reverse-geocode candidate list.
    property string placeName: ""
    property string placeAddress: ""
    property int selectedPlace: -1
    property bool placesLoading: false
    property string placesError: ""
    // When set, the page edits this review instead of creating a new one
    // (author-only; the server enforces it). The place stays as-is.
    property var editReview: null

    PositionSource {
        id: positionSource
        active: true
        updateInterval: 5000
        onPositionChanged: {
            if (newReviewPage.hasPreset) return
            var c = positionSource.position.coordinate
            if (c.isValid) {
                newReviewPage.latitude = c.latitude
                newReviewPage.longitude = c.longitude
                newReviewPage.hasFix = true
            }
        }
    }

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height

        Column {
            id: column
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader { title: newReviewPage.editReview ? "Edit review" : "New review" }

            Label {
                visible: !newReviewPage.editReview
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                color: (hasPreset || hasFix) ? Theme.secondaryColor : Theme.errorColor
                font.pixelSize: Theme.fontSizeSmall
                wrapMode: Text.Wrap
                text: hasPreset
                    ? "Location: " + latitude.toFixed(5) + ", " + longitude.toFixed(5)
                    : hasFix
                        ? "GPS: " + latitude.toFixed(5) + ", " + longitude.toFixed(5)
                        : "Waiting for GPS fix…"
            }

            // Place picker, like the web app: the server reverse-geocodes
            // the review's coordinates (GET /api/reverse-geocode) and
            // returns the reviewable places near the point; the user picks
            // one, then writes the review. Hidden when editing — the
            // review keeps its original place.
            Label {
                visible: !newReviewPage.editReview
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                text: "Place"
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
            }

            Label {
                visible: !newReviewPage.editReview
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeSmall
                color: placesError.length > 0 ? Theme.errorColor : Theme.primaryColor
                text: placesLoading
                    ? "Looking up places here…"
                    : placesError.length > 0
                        ? placesError + " — tap to retry"
                        : placeName.length > 0 ? placeName : "No place selected"
                MouseArea {
                    anchors.fill: parent
                    enabled: placesError.length > 0 && !placesLoading
                    onClicked: loadPlaces()
                }
            }

            Column {
                width: parent.width
                visible: placeModel.count > 0 && !newReviewPage.editReview
                Repeater {
                    model: ListModel { id: placeModel }
                    delegate: ListItem {
                        width: parent.width
                        contentHeight: Theme.itemSizeSmall
                        highlighted: index === newReviewPage.selectedPlace
                        Label {
                            anchors {
                                left: parent.left; right: parent.right
                                leftMargin: Theme.horizontalPageMargin
                                rightMargin: Theme.horizontalPageMargin
                                top: parent.top; topMargin: Theme.paddingSmall
                            }
                            text: model.name
                            color: highlighted ? Theme.highlightColor : Theme.primaryColor
                            truncationMode: TruncationMode.Fade
                            font.pixelSize: Theme.fontSizeSmall
                        }
                        Label {
                            anchors {
                                left: parent.left; right: parent.right
                                leftMargin: Theme.horizontalPageMargin
                                rightMargin: Theme.horizontalPageMargin
                                bottom: parent.bottom; bottomMargin: Theme.paddingSmall
                            }
                            text: model.detail
                            color: Theme.secondaryColor
                            font.pixelSize: Theme.fontSizeExtraSmall
                            truncationMode: TruncationMode.Fade
                        }
                        onClicked: newReviewPage.selectPlace(index)
                    }
                }
            }

            // Plain Item (not a Row positioner) so the children's anchors
            // are honoured: the MouseArea fills starsBox and actually gets
            // the taps, and the label and stars center-align.
            Item {
                anchors.horizontalCenter: parent.horizontalCenter
                width: ratingLabel.width + Theme.paddingMedium + starsBox.width
                height: starsBox.height
                Label {
                    id: ratingLabel
                    anchors { left: parent.left; verticalCenter: parent.verticalCenter }
                    text: "Rating:"
                    color: Theme.secondaryColor
                }
                Item {
                    id: starsBox
                    anchors { left: ratingLabel.right; leftMargin: Theme.paddingMedium; verticalCenter: parent.verticalCenter }
                    width: starsRow.width
                    height: starsRow.height
                    RatingStars {
                        id: starsRow
                        rating: newReviewPage.rating
                        size: Theme.fontSizeLarge
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: function(mouse) {
                            var idx = Math.floor(mouse.x / (starsRow.width / 5)) + 1
                            newReviewPage.rating = Math.max(1, Math.min(5, idx))
                        }
                    }
                }
            }

            TextArea {
                id: contentArea
                width: parent.width
                label: "Review"
                placeholderText: "What did you think?"
            }

            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: sending ? "Publishing…" : "Publish"
                // Block publishing without text, a position or a chosen place.
                enabled: !sending && contentArea.text.trim().length > 0
                         && hasFix && placeName.length > 0
                onClicked: publish()
            }
        }

        VerticalScrollDecorator {}
    }

    // Ask the server which reviewable places are near the review's
    // coordinates (same endpoint the web app uses on a map click).
    function loadPlaces() {
        if (!hasFix) return
        placesLoading = true
        placesError = ""
        Api.reverseGeocode(latitude, longitude, function(result) {
            placesLoading = false
            placeModel.clear()
            var cands = result.candidates || []
            placeAddress = result.address || result.display_name || ""
            if (cands.length === 0) {
                // No reviewable POI here — offer the plain address instead.
                placeModel.append({
                    name: (result.display_name || "").split(",")[0],
                    detail: placeAddress,
                    lat: newReviewPage.latitude,
                    lon: newReviewPage.longitude
                })
            } else {
                for (var i = 0; i < cands.length; i++) {
                    var c = cands[i]
                    var detail = ""
                    if (c.distance_m !== undefined && c.distance_m !== null)
                        detail = Math.round(c.distance_m) + " m"
                    if (c.type)
                        detail += (detail.length > 0 ? " · " : "")
                            + c.type + (c.value ? "=" + String(c.value).replace(/_/g, " ") : "")
                    placeModel.append({ name: c.name, detail: detail,
                                        lat: c.lat, lon: c.lon })
                }
            }
            // Auto-select the closest place, like the web app does.
            selectPlace(0)
        }, function(err) {
            placesLoading = false
            placesError = "Place lookup failed: " + err
        })
    }

    function selectPlace(index) {
        if (index < 0 || index >= placeModel.count) return
        selectedPlace = index
        var p = placeModel.get(index)
        placeName = p.name
        // Snap the review to the chosen place's coordinates, so reviews of
        // the same place land in the same bucket (as in the web app).
        latitude = parseFloat(p.lat)
        longitude = parseFloat(p.lon)
        hasFix = true
    }

    function publish() {
        sending = true
        var payload = {
            content: contentArea.text.trim(),
            rating: newReviewPage.rating,
            latitude: newReviewPage.latitude,
            longitude: newReviewPage.longitude,
            place_name: newReviewPage.placeName,
            place_address: newReviewPage.placeAddress
        }
        var done = function() {
            sending = false
            pageStack.pop()   // back to the previous page, which refreshes on activation
        }
        var fail = function(err) {
            sending = false
            console.warn("publish failed: " + err)
        }
        if (newReviewPage.editReview)
            Api.updateReview(newReviewPage.editReview.id, payload, done, fail)
        else
            Api.createReview(payload, done, fail)
    }

    // Prefill when editing an existing review.
    Component.onCompleted: {
        if (editReview) {
            contentArea.text = editReview.content || ""
            rating = editReview.rating || 5
            placeName = editReview.place_name || ""
            placeAddress = editReview.place_address || ""
            latitude = parseFloat(editReview.latitude)
            longitude = parseFloat(editReview.longitude)
            hasFix = true
            hasPreset = true   // keep the original place; no GPS override
        }
    }

    // Load the places near the review's coordinates once a location is
    // known — immediately for a map-preset point, or when the first GPS
    // fix arrives.
    function maybeLoadPlaces() {
        if (editReview) return   // editing keeps the original place
        if (status === PageStatus.Active && hasFix
                && placeModel.count === 0 && !placesLoading && placesError.length === 0)
            loadPlaces()
    }
    onStatusChanged: maybeLoadPlaces()
    onHasFixChanged: maybeLoadPlaces()
}
