pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// 标出将经过的 Boss 层。选中的是计划目标，实际层数只在运行面板显示。
Item {
    id: route
    required property int target
    signal selected(int floor)
    implicitWidth: 246
    implicitHeight: 37

    Rectangle {
        height: 2
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: 50
        anchors.rightMargin: 50
        anchors.verticalCenter: parent.verticalCenter
        color: Theme.outline
        Rectangle {
            height: parent.height
            width: parent.width * (route.target - 10) / 20
            color: "#ca9556"
            Behavior on width { NumberAnimation { duration: 190; easing.type: Easing.OutCubic } }
        }
    }
    Repeater {
        model: 3
        AbstractButton {
            id: option
            required property int index
            readonly property int floorNumber: (index + 1) * 10
            readonly property bool current: route.target === floorNumber
            objectName: "target-" + index
            text: floorNumber + " 层"
            width: Math.floor((route.width - 20) / 3)
            height: 35
            x: (route.width - width) * index / 2
            anchors.verticalCenter: parent.verticalCenter
            hoverEnabled: true
            focusPolicy: Qt.StrongFocus
            Accessible.role: Accessible.RadioButton
            Accessible.checked: current
            Accessible.name: "目标 " + text
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            onClicked: route.selected(floorNumber)
            background: Rectangle {
                color: option.current ? Theme.selected : option.hovered ? Theme.border : Theme.raised
                border.color: option.visualFocus ? Theme.strong : option.current ? "#e9b45d" : Theme.outline
                radius: 6
                Behavior on color { ColorAnimation { duration: 140 } }
            }
            contentItem: Item {
                RowLayout {
                    spacing: 6
                    anchors.centerIn: parent
                    Diamond {
                        size: 6
                        border.color: option.current ? Theme.cream : Theme.muted
                        color: option.current ? Theme.gold : Theme.panel
                    }
                    LabelText {
                        text: option.text
                        color: option.current ? Theme.gold : Theme.text
                        font.weight: option.current ? Font.Bold : Font.Medium
                        font.pixelSize: 14
                    }
                }
            }
        }
    }
}
