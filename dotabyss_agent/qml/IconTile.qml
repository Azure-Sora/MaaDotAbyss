import QtQuick

Rectangle {
    property alias glyph: icon.name
    property alias tint: icon.color
    implicitHeight: 34
    implicitWidth: implicitHeight
    radius: 9
    color: Theme.wash(tint, 0.115)
    Glyph { id: icon; anchors.centerIn: parent; size: 19; color: Theme.mint }
}
