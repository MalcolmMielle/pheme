import QtQuick 2.6
import Sailfish.Silica 1.0

// Entry point. Decides whether to show the login page or the map,
// based on whether a saved session is still valid (checked via /api/me).
ApplicationWindow {
    id: window

    property bool ready: false
    property bool triedAutoLogin: false

    initialPage: Component {
        Page {
            id: bootPage
            // Busy placeholder while /api/me validates the saved session.
            SilicaFlickable {
                anchors.fill: parent
                contentHeight: column.height
                Column {
                    id: column
                    width: parent.width
                    spacing: Theme.paddingLarge
                    PageHeader { title: "Pheme" }
                    Label {
                        x: Theme.horizontalPageMargin
                        text: "Loading…"
                        color: Theme.secondaryColor
                    }
                }
            }
        }
    }
    cover: Qt.resolvedUrl("cover/CoverPage.qml")

    Component.onCompleted: {
        phemeClient.finished.connect(onFinished)
        if (phemeClient.serverUrl.length > 0)
            phemeClient.fetchMe()
        else
            openLogin()
    }

    function onFinished(tag, result, error) {
        if (ready || tag !== "me") return
        if (error === "" && phemeClient.loggedIn) {
            ready = true
            pageStack.replace(Qt.resolvedUrl("pages/MapPage.qml"), {}, PageStackAction.Immediate)
        } else if (error.indexOf("Cannot reach server") === 0) {
            // Server unreachable (network failure or request timeout) — a
            // re-login cannot succeed against a dead server, so show the init
            // screen instead of blocking on this page.
            ready = true
            openLogin()
        } else if (!triedAutoLogin && phemeClient.username.length > 0 && phemeClient.password.length > 0) {
            // Saved session expired — silently re-login with the stored password.
            // login() chains GET /api/me, which lands back here as tag "me".
            triedAutoLogin = true
            phemeClient.login(phemeClient.username, phemeClient.password)
        } else {
            ready = true
            openLogin()
        }
    }

    function openLogin() {
        pageStack.replace(Qt.resolvedUrl("pages/LoginPage.qml"), {}, PageStackAction.Immediate)
    }

    function openMapPage() {
        pageStack.replace(Qt.resolvedUrl("pages/MapPage.qml"), {}, PageStackAction.Immediate)
    }
}
