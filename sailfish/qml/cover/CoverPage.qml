import QtQuick 2.6
import Sailfish.Silica 1.0

CoverBackground {
    Column {
        anchors.centerIn: parent
        spacing: Theme.paddingSmall
        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            source: "image://theme/harbour-pheme" // the app's own icon
        }
        Label {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Pheme"
            color: Theme.highlightColor
        }
        Label {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "federated reviews"
            color: Theme.secondaryColor
            font.pixelSize: Theme.fontSizeExtraSmall
        }
    }
}
