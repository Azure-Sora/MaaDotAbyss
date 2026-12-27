import QtQuick
import QtQuick.Controls

TextField {
    id: control
    implicitHeight: 37
    font.pixelSize: 14
    color: Theme.strong
    placeholderTextColor: Theme.muted
    selectionColor: Theme.gold
    selectedTextColor: Theme.goldInk
    leftPadding: 12
    rightPadding: 12
    selectByMouse: true
    background: Rectangle {
        radius: 5
        color: control.readOnly ? Theme.panel : Theme.base
        border.color: control.activeFocus ? Theme.gold : Theme.outline
    }
}
