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
    property int rating: 5
    property bool sending: false

    PositionSource {
        id: positionSource
        active: true
        updateInterval: 5000
        onPositionChanged: {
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

            PageHeader { title: "New review" }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                color: hasFix ? Theme.secondaryColor : Theme.errorColor
                font.pixelSize: Theme.fontSizeSmall
                wrapMode: Text.Wrap
                text: hasFix
                    ? "GPS: " + latitude.toFixed(5) + ", " + longitude.toFixed(5)
                    : "Waiting for GPS fix…"
            }

            TextField {
                id: placeField
                width: parent.width
                label: "Place"
                placeholderText: "Search a place…"
                EnterKey.iconSource: "image://theme/icon-m-enter-accept"
                EnterKey.onClicked: searchPlace()
            }

            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Search place"
                onClicked: searchPlace()
            }

            // Results from GET /api/geocode (Nominatim proxy).
            Column {
                width: parent.width
                visible: geocodeModel.count > 0
                Repeater {
                    model: ListModel { id: geocodeModel }
                    delegate: ListItem {
                        width: parent.width
                        contentHeight: Theme.itemSizeSmall
                        Label {
                            anchors {
                                left: parent.left; right: parent.right
                                leftMargin: Theme.horizontalPageMargin
                                rightMargin: Theme.horizontalPageMargin
                                verticalCenter: parent.verticalCenter
                            }
                            text: model.display_name
                            truncationMode: TruncationMode.Fade
                            font.pixelSize: Theme.fontSizeSmall
                        }
                        onClicked: {
                            placeField.text = model.display_name
                            // Prefer the geocoded coordinates over the GPS fix.
                            newReviewPage.latitude = parseFloat(model.lat)
                            newReviewPage.longitude = parseFloat(model.lon)
                            newReviewPage.hasFix = true
                        }
                    }
                }
            }

            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Theme.paddingMedium
                Label {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Rating:"
                    color: Theme.secondaryColor
                }
                RatingStars {
                    anchors.verticalCenter: parent.verticalCenter
                    rating: newReviewPage.rating
                    size: Theme.fontSizeLarge
                    MouseArea {
                        anchors.fill: parent
                        onClicked: function(mouse) {
                            var idx = Math.floor(mouse.x / (parent.width / 5)) + 1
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
                // TC-09: block publishing without text or a position.
                enabled: !sending && contentArea.text.trim().length > 0 && hasFix
                onClicked: publish()
            }
        }

        VerticalScrollDecorator {}
    }

    function searchPlace() {
        if (placeField.text.trim().length < 3) return
        Api.geocode(placeField.text.trim(), function(items) {
            geocodeModel.clear()
            for (var i = 0; i < items.length && i < 5; i++)
                geocodeModel.append(items[i])
        }, function(err) {
            console.warn("geocode failed: " + err)
        })
    }

    function publish() {
        sending = true
        Api.createReview({
            content: contentArea.text.trim(),
            rating: newReviewPage.rating,
            latitude: newReviewPage.latitude,
            longitude: newReviewPage.longitude,
            place_name: placeField.text.trim(),
            place_address: ""
        }, function(created) {
            sending = false
            pageStack.pop()   // back to the list, which refreshes on completion
        }, function(err) {
            sending = false
            console.warn("publish failed: " + err)
        })
    }
}
