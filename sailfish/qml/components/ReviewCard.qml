import QtQuick 2.6
import Sailfish.Silica 1.0

// One row in the review list: stars, place, snippet, author, date.
ListItem {
    id: card
    property var review: ({})
    contentHeight: Theme.itemSizeMedium

    Column {
        anchors {
            left: parent.left
            right: parent.right
            leftMargin: Theme.horizontalPageMargin
            rightMargin: Theme.horizontalPageMargin
            verticalCenter: parent.verticalCenter
        }
        spacing: Theme.paddingSmall

        Row {
            width: parent.width
            spacing: Theme.paddingMedium
            RatingStars { rating: card.review.rating || 0 }
            Label {
                width: parent.width - x - parent.spacing
                text: card.review.place_name || "(unnamed place)"
                color: card.highlighted ? Theme.highlightColor : Theme.primaryColor
                truncationMode: TruncationMode.Fade
                font.bold: true
            }
        }
        Label {
            width: parent.width
            text: card.review.content || ""
            color: card.highlighted ? Theme.secondaryHighlightColor : Theme.secondaryColor
            truncationMode: TruncationMode.Fade
            maximumLineCount: 2
            wrapMode: Text.Wrap
        }
        Label {
            width: parent.width
            text: (card.review.display_name || card.review.username || "?") +
                  " · " + (card.review.created_at || "").substring(0, 10)
            color: Theme.secondaryColor
            font.pixelSize: Theme.fontSizeExtraSmall
            truncationMode: TruncationMode.Fade
        }
    }
}
