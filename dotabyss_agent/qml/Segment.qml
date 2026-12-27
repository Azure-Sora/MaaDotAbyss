pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

Row {
    id: control
    property var items: []
    property int index: 0
    property int cellWidth: 74
    property int cellHeight: 36
    signal selected(int value)
    spacing: 5
    Repeater {
        model: control.items
        AbstractButton {
            id: option
            required property int index
            required property string modelData
            objectName: control.objectName + "-" + index
            width: control.cellWidth
            height: control.cellHeight
            readonly property bool current: control.index === index
            text: modelData
            focusPolicy: Qt.StrongFocus
            hoverEnabled: true
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            onClicked: control.selected(index)
            contentItem: LabelText {
                text: option.text
                horizontalAlignment: Text.AlignHCenter
                color: option.current ? Theme.gold : Theme.text
                font.weight: option.current ? Font.DemiBold : Font.Normal
            }
            background: Rectangle {
                radius: 5
                border.color: option.visualFocus ? Theme.strong : option.current ? "#ddaf67" : Theme.outline
                color: option.current ? Theme.selected : option.hovered ? Theme.border : Theme.raised
                Behavior on color { ColorAnimation { duration: 120 } }
            }
        }
    }
}
