import QtQuick 2.6
import Sailfish.Silica 1.0
import "../js/api.js" as Api
import "../components"

// One place: its reviews, plus a pulley entry to add a review for it.
// Opened from the map's search results. Edge swipe left returns.
Page {
    id: placePage

    property real latitude: 0
    property real longitude: 0
    property string placeName: ""
    property string placeAddress: ""
    property bool loading: false

    SilicaListView {
        id: listView
        anchors.fill: parent
        header: PageHeader {
            title: ""
            Label {
                anchors {
                    left: parent.left
                    leftMargin: Theme.horizontalPageMargin
                    verticalCenter: parent.verticalCenter
                }
                width: parent.width - 2 * Theme.horizontalPageMargin
                text: placePage.placeName
                color: Theme.primaryColor
                font.pixelSize: Theme.fontSizeLarge
                truncationMode: TruncationMode.Fade
            }
        }
        model: ListModel { id: reviewModel }

        delegate: ReviewCard {
            review: model.review
            onClicked: pageStack.push(Qt.resolvedUrl("ReviewDetailPage.qml"), { review: model.review })
        }

        PullDownMenu {
            MenuItem {
                text: "Add review"
                onClicked: pageStack.push(Qt.resolvedUrl("NewReviewPage.qml"), {
                    hasPreset: true,
                    latitude: placePage.latitude,
                    longitude: placePage.longitude,
                    hasFix: true
                })
            }
            MenuItem {
                text: "Refresh"
                onClicked: load()
            }
        }

        ViewPlaceholder {
            enabled: reviewModel.count === 0 && !loading
            text: "No reviews for this place yet"
            hintText: "Pull down and choose “Add review” to write the first one"
        }

        VerticalScrollDecorator {}
    }

    BusyIndicator {
        anchors.centerIn: parent
        running: loading
        size: BusyIndicatorSize.Large
    }

    function load() {
        loading = true
        // q is a full-text search over review text AND place name/address,
        // so filter client-side down to this exact place.
        Api.reviews(200, 0, "all", placeName, function(items) {
            reviewModel.clear()
            var needle = placeName.trim().toLowerCase()
            for (var i = 0; i < items.length; i++) {
                var r = items[i]
                var name = (r.place_name || "").trim().toLowerCase()
                if (name.length === 0) continue
                if (name !== needle && name.indexOf(needle) === -1 && needle.indexOf(name) === -1) continue
                reviewModel.append({ review: r })
            }
            loading = false
        }, function(err) {
            loading = false
            console.warn("fetch place reviews failed: " + err)
        })
    }

    // Reload when the page becomes active (initial push, and when coming
    // back from NewReviewPage after publishing).
    onStatusChanged: if (status === PageStatus.Active) load()
}
