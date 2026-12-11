import QtQuick 2.6
import Sailfish.Silica 1.0
import "../js/api.js" as Api

Page {
    id: loginPage
    allowedOrientations: Orientation.Portrait

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height
        flickableDirection: Flickable.VerticalFlick

        Column {
            id: column
            width: parent.width
            spacing: Theme.paddingLarge

            PageHeader { title: "Pheme — Sign in" }

            TextField {
                id: serverField
                width: parent.width
                label: "Server"
                placeholderText: "https://pheme.example.org"
                text: phemeClient.serverUrl
                inputMethodHints: Qt.ImhUrlCharactersOnly
                EnterKey.iconSource: "image://theme/icon-m-enter-next"
                EnterKey.onClicked: usernameField.focus = true
                onTextChanged: phemeClient.serverUrl = text
            }

            TextField {
                id: usernameField
                width: parent.width
                label: "Username"
                placeholderText: "alice"
                text: phemeClient.username
                EnterKey.iconSource: "image://theme/icon-m-enter-next"
                EnterKey.onClicked: passwordField.focus = true
                onTextChanged: phemeClient.username = text
            }

            PasswordField {
                id: passwordField
                width: parent.width
                label: "Password"
                text: phemeClient.password
                EnterKey.iconSource: "image://theme/icon-m-enter-accept"
                EnterKey.onClicked: signIn()
            }

            Label {
                id: errorLabel
                width: parent.width - 2 * Theme.horizontalPageMargin
                x: Theme.horizontalPageMargin
                visible: text.length > 0
                color: Theme.errorColor
                wrapMode: Text.Wrap
            }

            Button {
                id: signInButton
                anchors.horizontalCenter: parent.horizontalCenter
                text: busy ? "Signing in…" : "Sign in"
                enabled: !busy && usernameField.text.length > 0 && passwordField.text.length > 0
                onClicked: signIn()
            }

            Label {
                width: parent.width - 2 * Theme.horizontalPageMargin
                x: Theme.horizontalPageMargin
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
                wrapMode: Text.Wrap
                text: "Reviews federate over ActivityPub — point this at any Pheme server."
            }
        }

        VerticalScrollDecorator {}
    }

    property bool busy: false

    function signIn() {
        busy = true
        errorLabel.text = ""
        Api.login(usernameField.text, passwordField.text, function(me) {
            busy = false
            // Persist the password so a future expired session can re-login silently.
            phemeClient.password = passwordField.text
            pageStack.replace(Qt.resolvedUrl("MapPage.qml"))
        }, function(err) {
            busy = false
            // 401 = bad credentials, 403 = suspended account (see TC-02/TC-14)
            errorLabel.text = err.indexOf("401") >= 0
                ? "Invalid username or password."
                : err.indexOf("403") >= 0
                  ? "This account has been suspended."
                  : "Sign-in failed: " + err
        })
    }
}
