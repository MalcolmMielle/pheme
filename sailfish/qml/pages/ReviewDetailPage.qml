import QtQuick 2.6
import Sailfish.Silica 1.0
import "../js/api.js" as Api
import "../components"

Page {
    id: detailPage
    property var review: ({})

    // TC-11: only the author may delete (compare actor_uri with /api/me).
    property bool isAuthor: false

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height

        PullDownMenu {
            visible: isAuthor
            MenuItem {
                text: "Delete review"
                onClicked: deleteDialog.open()
            }
        }

        Column {
            id: column
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader {
                title: ""
                Label {
                    anchors {
                        left: parent.left
                        leftMargin: Theme.horizontalPageMargin
                        verticalCenter: parent.verticalCenter
                    }
                    text: review.place_name || "Review"
                    color: Theme.primaryColor
                    font.pixelSize: Theme.fontSizeLarge
                }
            }

            RatingStars {
                x: Theme.horizontalPageMargin
                rating: review.rating || 0
                size: Theme.fontSizeLarge
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                text: review.content || ""
                wrapMode: Text.Wrap
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                visible: (review.place_address || "").length > 0
                text: review.place_address || ""
                color: Theme.secondaryColor
                wrapMode: Text.Wrap
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                text: "By " + (review.display_name || review.username || "?") +
                      " · " + (review.created_at || "")
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
            }
        }

        VerticalScrollDecorator {}
    }

    Dialog {
        id: deleteDialog
        canAccept: true
        acceptDestinationAction: PageStackAction.Pop
        onAccepted: {
            Api.deleteReview(review.id, function() {
                pageStack.pop()
            }, function(err) {
                console.warn("delete failed: " + err)
            })
        }
        Column {
            width: parent.width
            DialogHeader { title: "Delete this review?" }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                color: Theme.secondaryColor
                wrapMode: Text.Wrap
                text: "This removes the review from the federation (TC-10)."
            }
        }
    }

    Component.onCompleted: {
        Api.me(function(me) {
            isAuthor = me.actor_uri === review.actor_uri
        }, function() { isAuthor = false })
    }
}
