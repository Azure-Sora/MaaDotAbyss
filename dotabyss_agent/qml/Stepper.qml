pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

SpinBox {
    id: control
    from: 1
    to: 99
    implicitHeight: 35
    implicitWidth: 132
    leftPadding: 34
    rightPadding: 34
    editable: true
    wheelEnabled: false
    focusPolicy: Qt.StrongFocus
    contentItem: TextInput {
        text: control.displayText
        font.pixelSize: 14
        color: Theme.strong
        selectionColor: Theme.mint
        selectedTextColor: Theme.ink
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        selectByMouse: true
        inputMethodHints: Qt.ImhDigitsOnly
        validator: control.validator
        onActiveFocusChanged: if (activeFocus) selectAll()
    }
    background: Rectangle {
        radius: 7
        color: Theme.raised
        border.color: control.activeFocus ? Theme.mint : "#394350"
    }
    component Step: Rectangle {
        property bool increase: false
        height: control.height - 4
        y: 2
        width: 31
        x: increase ? control.width - width - 2 : 2
        radius: 5
        color: (increase ? control.up.hovered : control.down.hovered) ? "#394452" : "transparent"
        Glyph {
            anchors.centerIn: parent
            name: parent.increase ? "plus" : "minus"
            size: 16
            color: parent.enabled ? Theme.text : Theme.dim
        }
    }
    up.indicator: Step { increase: true }
    down.indicator: Step {}
}
