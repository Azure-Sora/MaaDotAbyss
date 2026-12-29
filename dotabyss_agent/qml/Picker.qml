pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

ComboBox {
    id: control
    property int menuWidth: 0
    property int menuRowHeight: 35
    property int menuMaxHeight: 270
    implicitWidth: 154
    implicitHeight: 35
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    leftPadding: 13
    rightPadding: 32
    opacity: enabled ? 1 : 0.5
    wheelEnabled: false
    indicator: Glyph {
        x: control.width - width - 11
        anchors.verticalCenter: parent.verticalCenter
        name: "down"
        size: 16
        rotation: control.down ? 180 : 0
        color: Theme.text
    }
    contentItem: LabelText {
        text: control.displayText
        color: Theme.strong
        font.pixelSize: 13
    }
    background: Rectangle {
        radius: 5
        color: control.hovered ? Theme.border : Theme.raised
        border.color: control.visualFocus || control.down ? Theme.gold : Theme.outline
    }
    delegate: ItemDelegate {
        id: row
        required property int index
        width: ListView.view ? ListView.view.width : 0
        height: control.menuRowHeight
        leftPadding: 12
        rightPadding: 26
        highlighted: control.highlightedIndex === index
        contentItem: LabelText {
            text: control.textAt(row.index)
            color: row.index === control.currentIndex ? Theme.gold : Theme.strong
            font.pixelSize: 13
        }
        background: Rectangle {
            radius: 5
            color: row.highlighted || row.hovered ? Theme.hover : "transparent"
            Glyph {
                anchors.right: parent.right
                anchors.rightMargin: 10
                anchors.verticalCenter: parent.verticalCenter
                visible: row.index === control.currentIndex
                name: "check"
                size: 15
                color: Theme.gold
            }
        }
    }
    popup: Popup {
        y: control.height + 4
        x: control.width - width
        width: Math.max(control.width, control.menuWidth)
        margins: 8
        padding: 5
        implicitHeight: Math.min(contentItem.implicitHeight, control.menuMaxHeight) + 2 * padding
        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: control.popup.visible ? control.delegateModel : null
            currentIndex: control.highlightedIndex
            highlightMoveDuration: 0
            boundsBehavior: Flickable.StopAtBounds
            ScrollIndicator.vertical: ScrollIndicator {}
        }
        background: Rectangle { color: Theme.panel; radius: 6; border.color: Theme.outline }
    }
}
