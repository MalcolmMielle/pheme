import QtQuick 2.6
import Sailfish.Silica 1.0
import "../js/api.js" as Api
import "../components"

Page {
    id: reviewsPage

    property string scope: "all"
    property string query: ""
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
                text: "Pheme"
                color: Theme.primaryColor
                font.pixelSize: Theme.fontSizeLarge
            }
            Label {
                anchors {
                    right: parent.right
                    rightMargin: Theme.horizontalPageMargin
                    verticalCenter: parent.verticalCenter
                }
                width: parent.width / 2
                horizontalAlignment: Text.AlignRight
                truncationMode: TruncationMode.Fade
                text: phemeClient.username
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
            }
        }
        model: ListModel { id: reviewModel }

        delegate: ReviewCard {
            review: model.review
            onClicked: pageStack.push(Qt.resolvedUrl("ReviewDetailPage.qml"), { review: model.review })
        }

        PullDownMenu {
            MenuItem {
                text: "Map view"
                onClicked: pageStack.push(Qt.resolvedUrl("MapPage.qml"))
            }
            MenuItem {
                text: "Refresh"
                onClicked: load()
            }
            MenuItem {
                text: "Scope: " + reviewsPage.scope
                onClicked: {
                    scope = scope === "all" ? "local" : scope === "local" ? "following" : "all"
                    load()
                }
            }
            MenuItem {
                text: "Log out"
                onClicked: {
                    Api.logout(function() {
                        pageStack.replace(Qt.resolvedUrl("LoginPage.qml"))
                    })
                }
            }
        }

        SearchField {
            id: searchField
            anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: Theme.paddingMedium }
            placeholderText: "Search reviews…"
            visible: false
            onTextChanged: {
                reviewsPage.query = text
                load()
            }
        }

        ViewPlaceholder {
            enabled: reviewModel.count === 0 && !loading
            text: "No reviews found"
            hintText: "Pull down to refresh or change the scope"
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
        Api.reviews(200, 0, scope, query, function(items) {
            reviewModel.clear()
            for (var i = 0; i < items.length; i++)
                reviewModel.append({ review: items[i] })
            loading = false
        }, function(err) {
            loading = false
            // TC-13: server unreachable must surface, not crash
            console.warn("fetch reviews failed: " + err)
        })
    }

    // Reload whenever the page becomes active (initial push and when
    // returning from NewReviewPage after publishing, TC-08).
    onStatusChanged: if (status === PageStatus.Active) load()

    // Floating action button to compose a new review (TC-08).
    IconButton {
        anchors {
            right: parent.right
            bottom: parent.bottom
            margins: Theme.paddingLarge
        }
        icon.source: "image://theme/icon-m-add"
        onClicked: pageStack.push(Qt.resolvedUrl("NewReviewPage.qml"))
    }
}
