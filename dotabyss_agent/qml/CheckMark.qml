import QtQuick

Rectangle {
    id: mark
    property bool selected: false
    property bool partial: false
    property bool highlight: false
    readonly property bool filled: selected || partial
    implicitWidth: 19
    implicitHeight: 19
    radius: 4
    color: filled ? "#443641" : Theme.base
    border.color: highlight ? Theme.cream : filled ? "#e8b768" : "#657694"
    Behavior on color { ColorAnimation { duration: 95 } }
    Glyph {
        anchors.centerIn: parent
        size: 15
        name: mark.partial ? "minus" : "check"
        color: Theme.gold
        weight: 2.7
        scale: mark.filled ? 1 : 0
        Behavior on scale { NumberAnimation { duration: 130; easing.type: Easing.OutCubic } }
    }
}
