import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: row
    required property string title
    required property string note
    required property string glyph
    property bool line: true
    property bool clickable: false
    default property alias controls: rightSide.data
    signal triggered()
    Layout.preferredHeight: 76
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
            anchors.margins: 4
            radius: 8
            color: area.hovered || area.visualFocus ? Theme.hover : "transparent"
            border.color: area.visualFocus ? Theme.mint : "transparent"
        }
    }
    Rectangle {
        height: 1
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 22
        color: Theme.border
        visible: row.line
    }
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 22
        anchors.rightMargin: 22
        spacing: 15
        IconTile { glyph: row.glyph; implicitHeight: 36 }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 3
            LabelText {
                Layout.fillWidth: true
                text: row.title
                font.weight: Font.DemiBold
                font.pixelSize: 15
                color: Theme.strong
            }
            OverflowText {
                Layout.fillWidth: true
                text: row.note
                font.pixelSize: 13
                color: Theme.muted
            }
        }
        RowLayout { id: rightSide; spacing: 9 }
        Glyph { name: "right"; visible: row.clickable; color: Theme.muted; size: 17 }
    }
}
