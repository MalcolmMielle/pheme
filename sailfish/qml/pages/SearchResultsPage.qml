import QtQuick 2.6
import Sailfish.Silica 1.0
import "../js/api.js" as Api

// Results for a place search submitted from the map page's search field.
// Queries the Pheme API (see Api.searchPlaces); falls back client-side when
// the server offers no place-search endpoint. Edge swipe left returns to
// the map (standard page-stack behaviour).
Page {
    id: searchResultsPage

    property string query: ""
    // Optional { minLat, maxLat, minLng, maxLng } — restrict the search to
    // the map area that was visible when the search was submitted.
    property var bounds: null
    property bool loading: false
    property string error: ""

    SilicaListView {
        id: listView
        anchors.fill: parent
        header: Column {
            width: parent.width
            PageHeader { title: "Search" }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                truncationMode: TruncationMode.Fade
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
                text: "Results for “" + searchResultsPage.query + "”"
                      + (searchResultsPage.bounds ? " in the visible map area" : "")
            }
            // Inline error banner with retry.
            Rectangle {
                visible: searchResultsPage.error.length > 0
                width: parent.width
                height: errorLabel.height + 2 * Theme.paddingMedium
                color: Theme.errorColor
                Label {
                    id: errorLabel
                    anchors {
                        left: parent.left
                        right: retryButton.left
                        leftMargin: Theme.horizontalPageMargin
                        rightMargin: Theme.paddingMedium
                        verticalCenter: parent.verticalCenter
                    }
                    color: Theme.primaryColor
                    font.pixelSize: Theme.fontSizeSmall
                    wrapMode: Text.Wrap
                    text: searchResultsPage.error
                }
                Label {
                    id: retryButton
                    anchors {
                        right: parent.right
                        rightMargin: Theme.horizontalPageMargin
                        verticalCenter: parent.verticalCenter
                    }
                    color: Theme.primaryColor
                    font.pixelSize: Theme.fontSizeSmall
                    font.bold: true
                    text: "Retry"
                    MouseArea {
                        anchors.fill: parent
                        onClicked: searchResultsPage.search()
                    }
                }
            }
        }
        model: ListModel { id: placeModel }

        delegate: ListItem {
            id: resultItem
            contentHeight: Theme.itemSizeMedium
            Label {
                anchors {
                    left: parent.left
                    leftMargin: Theme.horizontalPageMargin
                    right: parent.right
                    rightMargin: Theme.horizontalPageMargin
                    top: parent.top
                    topMargin: Theme.paddingSmall
                }
                text: model.place.display_name
                color: Theme.primaryColor
                font.pixelSize: Theme.fontSizeMedium
                truncationMode: TruncationMode.Fade
            }
            Label {
                anchors {
                    left: parent.left
                    leftMargin: Theme.horizontalPageMargin
                    right: parent.right
                    rightMargin: Theme.horizontalPageMargin
                    bottom: parent.bottom
                    bottomMargin: Theme.paddingSmall
                }
                text: searchResultsPage.detailText(model.place)
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
                truncationMode: TruncationMode.Fade
            }
            onClicked: {
                // Open the place page: its reviews, with a pulley entry to
                // add a review for this place.
                pageStack.push(Qt.resolvedUrl("PlacePage.qml"), {
                    latitude: parseFloat(model.place.lat),
                    longitude: parseFloat(model.place.lon),
                    placeName: (model.place.display_name || "").split(",")[0],
                    placeAddress: searchResultsPage.detailText(model.place)
                })
            }
        }

        ViewPlaceholder {
            enabled: placeModel.count === 0 && !loading && error.length === 0
            text: "No places found"
            hintText: "Try a different search term"
        }

        VerticalScrollDecorator {}
    }

    BusyIndicator {
        anchors.centerIn: parent
        running: loading
        size: BusyIndicatorSize.Large
    }

    function detailText(place) {
        var a = place.address
        if (a === undefined || a === null || a === "")
            return place.lat + ", " + place.lon
        if (typeof a === "string")
            return a
        // Nominatim address object: road, city/town/village, country.
        var parts = [a.road, a.city || a.town || a.village, a.country]
        var out = []
        for (var i = 0; i < parts.length; i++)
            if (parts[i]) out.push(parts[i])
        return out.length > 0 ? out.join(", ") : place.lat + ", " + place.lon
    }

    function search() {
        loading = true
        error = ""
        placeModel.clear()
        Api.searchPlaces(query, bounds, function(results) {
            for (var i = 0; i < results.length; i++)
                placeModel.append({ place: results[i] })
            loading = false
        }, function(err) {
            loading = false
            error = "Search failed: " + err
        })
    }

    onStatusChanged: if (status === PageStatus.Active) search()
}
