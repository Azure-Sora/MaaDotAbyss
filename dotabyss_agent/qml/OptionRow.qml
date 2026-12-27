import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: row
    required property string title
    required property string sprite
    property string note: ""
    property bool line: true
    property bool clickable: false
    property bool stacked: false
    default property alias controls: rightSide.data
    signal triggered()
    Layout.preferredHeight: stacked ? 89 : note ? 70 : 60
    Layout.fillHeight: true
    Layout.fillWidth: true

    AbstractButton {
        id: area
        anchors.fill: parent
        visible: row.clickable
        text: row.title
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        onClicked: row.triggered()
        background: Rectangle {
            anchors.margins: 3
            radius: 6
            color: area.hovered || area.visualFocus ? Theme.hover : "transparent"
            border.color: area.visualFocus ? Theme.gold : "transparent"
        }
    }
    Rectangle {
        height: 1
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 13
        color: Theme.subtle
        visible: row.line
    }
    Item {
        anchors.fill: parent
        anchors.leftMargin: 13
        anchors.rightMargin: 13
        RowLayout {
            id: caption
            anchors.verticalCenter: parent.verticalCenter
            anchors.verticalCenterOffset: row.stacked ? -(rightSide.height + 6) / 2 : 0
            width: row.stacked || row.clickable ? parent.width : parent.width - rightSide.width - 6
            spacing: 9
            Relic {
                name: row.sprite
                size: 28
                scale: area.hovered ? 1.08 : 1
                Behavior on scale { NumberAnimation { duration: 130 } }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                LabelText {
                    Layout.fillWidth: true
                    text: row.title
                    font.weight: Font.DemiBold
                    color: Theme.strong
                }
                OverflowText {
                    Layout.fillWidth: true
                    visible: row.note !== ""
                    text: row.note
                    font.pixelSize: 12
                    color: Theme.muted
                }
            }
            Glyph { name: "right"; visible: row.clickable; color: area.hovered ? Theme.gold : Theme.muted; size: 16 }
        }
        RowLayout {
            id: rightSide
            width: row.stacked ? parent.width : implicitWidth
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.verticalCenterOffset: row.stacked ? (caption.height + 6) / 2 : 0
            spacing: 5
        }
    }
}
