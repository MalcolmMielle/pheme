import QtQuick 2.6
import Sailfish.Silica 1.0

// One row in the review list: stars, place, snippet, author, date.
ListItem {
    id: card
    property var review: ({})
    // Height follows the content — a fixed itemSizeMedium clipped the
    // wrapped text and made cards overlap.
    contentHeight: column.height + 2 * Theme.paddingMedium

    Column {
        id: column
        anchors {
            left: parent.left
            right: parent.right
            leftMargin: Theme.horizontalPageMargin
            rightMargin: Theme.horizontalPageMargin
            verticalCenter: parent.verticalCenter
        }
        spacing: Theme.paddingSmall

        Row {
            id: headerRow
            width: parent.width
            spacing: Theme.paddingMedium
            RatingStars {
                id: stars
                rating: card.review.rating || 0
            }
            Label {
                width: headerRow.width - stars.width - headerRow.spacing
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
            maximumLineCount: 2
            wrapMode: Text.Wrap
            elide: Text.ElideRight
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
