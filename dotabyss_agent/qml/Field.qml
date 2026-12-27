import QtQuick
import QtQuick.Controls

TextField {
    id: control
    implicitHeight: 37
    font.pixelSize: 14
    color: Theme.strong
    placeholderTextColor: Theme.muted
    selectionColor: Theme.mint
    selectedTextColor: Theme.ink
    leftPadding: 12
    rightPadding: 12
    selectByMouse: true
    background: Rectangle {
        radius: 7
        color: control.readOnly ? Theme.panel : Theme.base
        border.color: control.activeFocus ? Theme.mint : "#414c5c"
    }
}
