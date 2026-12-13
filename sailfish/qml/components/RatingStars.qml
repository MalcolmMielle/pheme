import QtQuick 2.6
import Sailfish.Silica 1.0

// Read-only 1-5 star display. rating is an int; size scales the glyphs.
Row {
    id: root
    property int rating: 0
    property real size: Theme.fontSizeSmall
    spacing: 2

    Repeater {
        model: 5
        Text {
            text: index < root.rating ? "★" : "☆"
            color: index < root.rating ? Theme.highlightColor : Theme.secondaryColor
            font.pixelSize: root.size
        }
    }
}
