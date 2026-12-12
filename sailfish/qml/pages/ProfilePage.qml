import QtQuick 2.6
import Sailfish.Silica 1.0
import "../js/api.js" as Api
import "../components"

// Profile page — the logged-in user's account page, mirroring the web
// app's /profile: identity card, Following list (+ follow form), and the
// user's own reviews. Opened from the map's pull-down menu.
Page {
    id: profilePage

    property var me: null
    property bool loading: false
    property string error: ""

    function actorServer(uri) {
        var m = /^[a-z]+:\/\/([^\/]+)/.exec(uri || "")
        return m ? m[1] : ""
    }

    SilicaListView {
        id: listView
        anchors.fill: parent

        header: Column {
            width: parent.width

            PageHeader { title: "Profile" }

            // --- identity card ---
            Row {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                spacing: Theme.paddingMedium
                Item {
                    width: Theme.iconSizeLarge
                    height: width
                    anchors.verticalCenter: parent.verticalCenter
                    Rectangle {
                        anchors.fill: parent
                        radius: width / 2
                        color: Theme.highlightColor
                    }
                    Label {
                        anchors.centerIn: parent
                        text: ((profilePage.me && profilePage.me.display_name)
                               || (profilePage.me && profilePage.me.username) || "?").charAt(0).toUpperCase()
                        color: Theme.primaryColor
                        font.pixelSize: Theme.fontSizeLarge
                        font.bold: true
                    }
                }
                Column {
                    width: parent.width - 2 * Theme.horizontalPageMargin
                           - Theme.iconSizeLarge - Theme.paddingMedium
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Theme.paddingSmall
                    Label {
                        width: parent.width
                        text: (profilePage.me && profilePage.me.display_name) || ""
                        color: Theme.primaryColor
                        font.pixelSize: Theme.fontSizeLarge
                        truncationMode: TruncationMode.Fade
                    }
                    Label {
                        width: parent.width
                        text: profilePage.me
                            ? "@" + profilePage.me.username
                              + (profilePage.actorServer(profilePage.me.actor_uri)
                                 ? "@" + profilePage.actorServer(profilePage.me.actor_uri) : "")
                            : ""
                        color: Theme.secondaryColor
                        font.pixelSize: Theme.fontSizeSmall
                        truncationMode: TruncationMode.Fade
                    }
                    Label {
                        visible: profilePage.me && profilePage.me.is_admin
                        text: "admin"
                        color: Theme.highlightColor
                        font.pixelSize: Theme.fontSizeSmall
                        font.bold: true
                    }
                }
            }

            // --- following ---
            SectionHeader { text: "Following" }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                visible: profilePage.error.length > 0
                text: profilePage.error
                color: Theme.errorColor
                font.pixelSize: Theme.fontSizeSmall
                wrapMode: Text.Wrap
            }

            Repeater {
                model: ListModel { id: followingModel }
                delegate: ListItem {
                    contentHeight: Theme.itemSizeSmall
                    Row {
                        anchors {
                            left: parent.left
                            right: parent.right
                            leftMargin: Theme.horizontalPageMargin
                            rightMargin: Theme.horizontalPageMargin
                            verticalCenter: parent.verticalCenter
                        }
                        spacing: Theme.paddingMedium
                        Item {
                            width: Theme.iconSizeSmall
                            height: width
                            anchors.verticalCenter: parent.verticalCenter
                            Rectangle {
                                anchors.fill: parent
                                radius: width / 2
                                color: Theme.highlightColor
                            }
                            Label {
                                anchors.centerIn: parent
                                text: (model.display_name || model.username || "?").charAt(0).toUpperCase()
                                color: Theme.primaryColor
                                font.pixelSize: Theme.fontSizeSmall
                                font.bold: true
                            }
                        }
                        Column {
                            width: parent.width - Theme.iconSizeSmall - unfollowButton.width
                                   - 2 * Theme.paddingMedium
                            anchors.verticalCenter: parent.verticalCenter
                            Label {
                                width: parent.width
                                text: model.display_name || model.username
                                color: Theme.primaryColor
                                font.pixelSize: Theme.fontSizeSmall
                                truncationMode: TruncationMode.Fade
                            }
                            Label {
                                width: parent.width
                                text: "@" + model.username
                                     + (profilePage.actorServer(model.actor_uri)
                                        ? "@" + profilePage.actorServer(model.actor_uri) : "")
                                color: Theme.secondaryColor
                                font.pixelSize: Theme.fontSizeExtraSmall
                                truncationMode: TruncationMode.Fade
                            }
                        }
                        Button {
                            id: unfollowButton
                            anchors.verticalCenter: parent.verticalCenter
                            text: "Unfollow"
                            onClicked: {
                                profilePage.error = ""
                                Api.unfollow(model.actor_uri, function() {
                                    loadFollowing()
                                }, function(err) {
                                    profilePage.error = "Unfollow failed: " + err
                                })
                            }
                        }
                    }
                }
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                visible: followingModel.count === 0 && !loading
                text: "Not following anyone yet — their new reviews appear on your map."
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
                wrapMode: Text.Wrap
            }

            TextField {
                id: followField
                width: parent.width
                label: "Follow"
                placeholderText: "user@server or profile URL"
                EnterKey.iconSource: "image://theme/icon-m-enter-accept"
                EnterKey.onClicked: profilePage.follow()
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Follow"
                enabled: followField.text.trim().length > 0
                onClicked: profilePage.follow()
            }

            // --- own reviews ---
            SectionHeader { text: "Reviews" }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                text: profilePage.reviewCount >= 0 ? profilePage.reviewCount + " total" : "…"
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
            // NOTE: MenuItem.visible is managed imperatively by the pulley,
            // so a visible: binding never un-hides — build the entry list
            // with a Repeater instead.
            Repeater {
                model: {
                    var items = ["Refresh"]
                    if (profilePage.me && profilePage.me.is_admin)
                        items.push("Admin")
                    items.push("Log out")
                    return items
                }
                delegate: MenuItem {
                    text: modelData
                    onClicked: {
                        if (modelData === "Refresh")
                            load()
                        else if (modelData === "Admin")
                            pageStack.push(Qt.resolvedUrl("AdminPage.qml"))
                        else if (modelData === "Log out")
                            Api.logout(function() {
                                pageStack.replace(Qt.resolvedUrl("LoginPage.qml"))
                            })
                    }
                }
            }
        }

        ViewPlaceholder {
            enabled: reviewModel.count === 0 && !loading
            text: "No reviews yet"
            hintText: "Add one from the map"
        }

        VerticalScrollDecorator {}
    }

    BusyIndicator {
        anchors.centerIn: parent
        running: loading
        size: BusyIndicatorSize.Large
    }

    property int reviewCount: -1

    function follow() {
        var target = followField.text.trim()
        if (target.length === 0) return
        error = ""
        Api.follow(target, function() {
            followField.text = ""
            loadFollowing()
        }, function(err) {
            error = "Follow failed: " + err
        })
    }

    function loadFollowing() {
        Api.following(function(data) {
            followingModel.clear()
            var list = (data && data.following) || []
            for (var i = 0; i < list.length; i++)
                followingModel.append(list[i])
        }, function(err) {
            error = "Could not load following: " + err
        })
    }

    function load() {
        loading = true
        error = ""
        Api.me(function(m) {
            me = m
            Api.userProfile(m.id, function(p) {
                reviewCount = p.review_count
                reviewModel.clear()
                var revs = p.reviews || []
                for (var i = 0; i < revs.length; i++)
                    reviewModel.append({ review: revs[i] })
                loading = false
            }, function(err) {
                loading = false
                error = "Could not load profile: " + err
            })
        }, function(err) {
            loading = false
            error = "Could not load session: " + err
        })
        loadFollowing()
    }

    onStatusChanged: if (status === PageStatus.Active) load()
}
