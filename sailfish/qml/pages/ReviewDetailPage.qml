import QtQuick 2.6
import Sailfish.Silica 1.0
import "../js/api.js" as Api
import "../components"

Page {
    id: detailPage
    property var review: ({})

    // TC-11: the author may delete their own review; admins may delete any
    // review (the server enforces the same rule with 403).
    property bool isAuthor: false
    property bool isAdmin: false
    property bool canDelete: isAuthor || isAdmin

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height

        PullDownMenu {
            // Repeater, not visible: on the MenuItem — the pulley manages
            // item visibility imperatively, so a visible: binding won't work.
            Repeater {
                model: {
                    var items = []
                    // Edit is author-only (server enforces 403 otherwise);
                    // delete is author or admin.
                    if (detailPage.isAuthor)
                        items.push("Edit review")
                    if (detailPage.canDelete)
                        items.push("Delete review")
                    return items
                }
                delegate: MenuItem {
                    text: modelData
                    onClicked: {
                        if (modelData === "Edit review")
                            pageStack.push(Qt.resolvedUrl("NewReviewPage.qml"), { editReview: detailPage.review })
                        else if (modelData === "Delete review")
                            deleteDialog.open()
                    }
                }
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
            isAdmin = !!me.is_admin
        }, function() { isAuthor = false; isAdmin = false })
    }
}
