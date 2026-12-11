import QtQuick 2.6
import Sailfish.Silica 1.0

// Entry point. Decides whether to show the login page or the review list,
// based on whether a saved session is still valid (checked via /api/me).
ApplicationWindow {
    id: window

    property bool ready: false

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
        if (!ready) {
            ready = true
            if (tag === "me" && error === "" && phemeClient.loggedIn)
                pageStack.replace(Qt.resolvedUrl("pages/ReviewsPage.qml"), {}, PageStackAction.Immediate)
            else
                openLogin()
        }
    }

    function openLogin() {
        pageStack.replace(Qt.resolvedUrl("pages/LoginPage.qml"), {}, PageStackAction.Immediate)
    }

    function openReviews() {
        pageStack.replace(Qt.resolvedUrl("pages/ReviewsPage.qml"), {}, PageStackAction.Immediate)
    }
}
