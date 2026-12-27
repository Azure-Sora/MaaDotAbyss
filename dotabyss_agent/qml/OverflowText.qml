import QtQuick

LabelText {
    id: label
    HoverHandler { id: over }
    Tip { visible: over.hovered && label.truncated; text: label.text }
}
