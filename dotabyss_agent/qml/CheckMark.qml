import QtQuick

Rectangle {
    property bool selected: false
    property bool partial: false
    implicitWidth: 20
    implicitHeight: 20
    radius: 5
    color: selected || partial ? Theme.mint : Theme.base
    border.color: selected || partial ? Theme.mint : "#657487"
    Glyph {
        visible: parent.selected || parent.partial
        anchors.centerIn: parent
        size: 15
        name: parent.partial ? "minus" : "check"
        color: Theme.ink
        weight: 2.4
    }
}
