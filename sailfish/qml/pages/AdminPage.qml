import QtQuick 2.6
import Sailfish.Silica 1.0
import "../js/api.js" as Api

// Admin page — local accounts and invite codes (admins only; the server
// enforces this, a non-admin gets 403). Opened from the profile page's
// pull-down menu. Edge swipe left returns to the profile.
Page {
    id: adminPage

    property int adminCount: -1
    property string registrationMode: ""
    property bool busy: false
    property string error: ""
    property int myId: -1   // own account — no action buttons on it (server
                            // rejects self-moderation with 403 anyway)

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height

        Column {
            id: column
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader { title: "Admin" }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                visible: adminPage.error.length > 0
                text: adminPage.error
                color: Theme.errorColor
                font.pixelSize: Theme.fontSizeSmall
                wrapMode: Text.Wrap
            }

            // --- accounts ---
            SectionHeader { text: "Accounts" }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                text: adminPage.adminCount >= 0
                      ? adminPage.adminCount + " admin" + (adminPage.adminCount === 1 ? "" : "s")
                      : "…"
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
            }

            Repeater {
                model: ListModel { id: adminUserModel }
                delegate: ListItem {
                    contentHeight: userColumn.height + 2 * Theme.paddingMedium
                    Column {
                        id: userColumn
                        anchors {
                            left: parent.left
                            right: parent.right
                            leftMargin: Theme.horizontalPageMargin
                            rightMargin: Theme.horizontalPageMargin
                            verticalCenter: parent.verticalCenter
                        }
                        spacing: Theme.paddingSmall
                        Row {
                            spacing: Theme.paddingSmall
                            Label {
                                text: model.display_name || model.username
                                color: Theme.primaryColor
                                font.pixelSize: Theme.fontSizeSmall
                                font.bold: true
                            }
                            Label {
                                text: "@" + model.username
                                color: Theme.secondaryColor
                                font.pixelSize: Theme.fontSizeExtraSmall
                            }
                            Label {
                                visible: model.is_admin
                                text: "admin"
                                color: Theme.highlightColor
                                font.pixelSize: Theme.fontSizeExtraSmall
                                font.bold: true
                            }
                            Label {
                                visible: model.is_suspended
                                text: "suspended"
                                color: Theme.errorColor
                                font.pixelSize: Theme.fontSizeExtraSmall
                                font.bold: true
                            }
                            Label {
                                visible: model.id === adminPage.myId
                                text: "you"
                                color: Theme.secondaryColor
                                font.pixelSize: Theme.fontSizeExtraSmall
                            }
                        }
                        Row {
                            spacing: Theme.paddingSmall
                            visible: model.id !== adminPage.myId
                            Button {
                                text: model.is_admin ? "Remove admin" : "Make admin"
                                enabled: !adminPage.busy
                                onClicked: Api.adminSetAdmin(model.id, !model.is_admin,
                                    function() { adminPage.load() },
                                    function(err) { adminPage.error = err })
                            }
                            Button {
                                text: model.is_suspended ? "Unsuspend" : "Suspend"
                                enabled: !adminPage.busy
                                onClicked: Api.adminSetSuspended(model.id, !model.is_suspended,
                                    function() { adminPage.load() },
                                    function(err) { adminPage.error = err })
                            }
                            Button {
                                text: "Delete"
                                enabled: !adminPage.busy
                                onClicked: Remorse.popupAction(adminPage,
                                    "Delete @" + model.username + " and all their reviews?",
                                    function() {
                                        Api.adminDeleteUser(model.id,
                                            function() { adminPage.load() },
                                            function(err) { adminPage.error = err })
                                    })
                            }
                        }
                    }
                }
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                visible: adminUserModel.count === 0
                text: "No accounts yet."
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
            }

            // New-account form
            TextField {
                id: newUsername
                width: parent.width
                label: "New account"
                placeholderText: "Username"
            }
            TextField {
                id: newDisplayName
                width: parent.width
                placeholderText: "Display name"
            }
            TextField {
                id: newPassword
                width: parent.width
                placeholderText: "Password"
                echoMode: TextInput.Password
            }
            TextSwitch {
                id: newIsAdmin
                width: parent.width
                text: "Create as admin"
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: adminPage.busy ? "Working…" : "Create account"
                enabled: !adminPage.busy
                         && newUsername.text.trim().length > 0 && newPassword.text.length > 0
                onClicked: adminPage.createAccount()
            }

            // --- invite codes ---
            SectionHeader { text: "Invite codes" }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                text: "registration: " + (adminPage.registrationMode || "?")
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
            }

            Repeater {
                model: ListModel { id: adminInviteModel }
                delegate: ListItem {
                    contentHeight: inviteColumn.height + 2 * Theme.paddingMedium
                    Column {
                        id: inviteColumn
                        anchors {
                            left: parent.left
                            right: parent.right
                            leftMargin: Theme.horizontalPageMargin
                            rightMargin: Theme.horizontalPageMargin
                            verticalCenter: parent.verticalCenter
                        }
                        spacing: Theme.paddingSmall
                        Label {
                            width: parent.width
                            text: model.register_url
                            color: Theme.primaryColor
                            font.pixelSize: Theme.fontSizeExtraSmall
                            truncationMode: TruncationMode.Fade
                        }
                        Row {
                            spacing: Theme.paddingSmall
                            Label {
                                text: model.used_by ? "used by @" + model.used_by
                                                    : (model.expires_at ? "expires " + model.expires_at : "no expiry")
                                color: Theme.secondaryColor
                                font.pixelSize: Theme.fontSizeExtraSmall
                            }
                            Button {
                                visible: !model.used_by
                                text: "Revoke"
                                enabled: !adminPage.busy
                                onClicked: Remorse.popupAction(adminPage,
                                    "Revoke this invite code?",
                                    function() {
                                        Api.adminDeleteInvite(model.id,
                                            function() { adminPage.load() },
                                            function(err) { adminPage.error = err })
                                    })
                            }
                        }
                    }
                }
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                visible: adminInviteModel.count === 0
                text: "No invite codes yet."
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
            }

            TextField {
                id: inviteExpiry
                width: parent.width
                label: "New invite code"
                placeholderText: "Expires in days (optional)"
                inputMethodHints: Qt.ImhDigitsOnly
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: adminPage.busy ? "Working…" : "Create invite"
                enabled: !adminPage.busy
                onClicked: adminPage.createInvite()
            }
        }

        PullDownMenu {
            MenuItem {
                text: "Refresh"
                onClicked: adminPage.load()
            }
        }

        VerticalScrollDecorator {}
    }

    function load() {
        error = ""
        Api.me(function(m) { myId = m.id }, function() {})
        Api.adminUsers(function(data) {
            adminUserModel.clear()
            var users = (data && data.users) || []
            for (var i = 0; i < users.length; i++)
                adminUserModel.append(users[i])
            adminCount = data ? data.admin_count : 0
        }, function(err) {
            error = "Could not load users: " + err
        })
        Api.adminInvites(function(data) {
            adminInviteModel.clear()
            var invites = (data && data.invites) || []
            for (var i = 0; i < invites.length; i++)
                adminInviteModel.append(invites[i])
            registrationMode = data ? data.registration_mode : ""
        }, function(err) {
            error = "Could not load invites: " + err
        })
    }

    function createAccount() {
        busy = true
        error = ""
        Api.adminCreateUser(newUsername.text.trim(),
                            newDisplayName.text.trim() || newUsername.text.trim(),
                            newPassword.text, newIsAdmin.checked,
            function() {
                busy = false
                newUsername.text = ""
                newDisplayName.text = ""
                newPassword.text = ""
                newIsAdmin.checked = false
                load()
            }, function(err) {
                busy = false
                error = "Create account failed: " + err
            })
    }

    function createInvite() {
        busy = true
        error = ""
        var days = inviteExpiry.text.trim()
        Api.adminCreateInvite(days.length > 0 ? parseInt(days, 10) : -1,
            function() {
                busy = false
                inviteExpiry.text = ""
                load()
            }, function(err) {
                busy = false
                error = "Create invite failed: " + err
            })
    }

    onStatusChanged: if (status === PageStatus.Active) load()
}
