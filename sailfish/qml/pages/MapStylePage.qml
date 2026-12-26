import QtQuick 2.6
import Sailfish.Silica 1.0

// Basemap style picker, pushed from MapPage's pulley menu with the
// style id/label lists. The choice is persisted by PhemeClient
// (QSettings) and applied by MapPage through the map's styleUrl
// binding; runtime pin layers survive the style change.
Page {
    id: stylePage

    property var styleIds: []
    property var styleLabels: []

    SilicaListView {
        anchors.fill: parent
        model: stylePage.styleIds

        header: PageHeader { title: "Map style" }

        delegate: ListItem {
            id: delegateItem

            property bool current: modelData === phemeClient.mapStyle

            Label {
                anchors {
                    left: parent.left
                    leftMargin: Theme.horizontalPageMargin
                    verticalCenter: parent.verticalCenter
                }
                text: stylePage.styleLabels[index]
                color: delegateItem.current ? Theme.highlightColor : Theme.primaryColor
            }
            Image {
                anchors {
                    right: parent.right
                    rightMargin: Theme.horizontalPageMargin
                    verticalCenter: parent.verticalCenter
                }
                source: "image://theme/icon-m-select"
                visible: delegateItem.current
            }

            onClicked: {
                phemeClient.mapStyle = modelData
                pageStack.pop()
            }
        }
    }
}
