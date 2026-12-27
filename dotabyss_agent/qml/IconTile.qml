import QtQuick

Rectangle {
    property alias glyph: icon.name
    property color tint: Theme.mint
    implicitHeight: 34
    implicitWidth: implicitHeight
    radius: 9
    color: Theme.wash(tint, 0.115)
    Relic { id: icon; anchors.centerIn: parent; size: Math.round(parent.width * 0.75) }
}
