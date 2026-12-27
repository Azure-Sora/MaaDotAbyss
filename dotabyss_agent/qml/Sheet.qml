import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: popup
    property string title: ""
    property string submitLabel: "保存"
    property string cancelLabel: "取消"
    property bool danger: false
    property bool canSubmit: true
    default property alias contents: inner.data
    signal submitted()
    parent: Overlay.overlay
    anchors.centerIn: parent
    padding: 24
    width: 462
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    Overlay.modal: Rectangle { color: "#a0080c11" }
    background: Panel { border.color: Theme.outline }
    contentItem: ColumnLayout {
        spacing: 18
        RowLayout {
            Layout.fillWidth: true
            spacing: 11
            Diamond { size: 7; color: popup.danger ? Theme.red : Theme.gold; Layout.leftMargin: 1 }
            LabelText {
                Layout.fillWidth: true
                text: popup.title
                font.pixelSize: 19
                font.weight: Font.DemiBold
                color: Theme.strong
            }
            AppButton {
                kind: "quiet"; glyph: "close"; small: true
                Accessible.name: "关闭"; onClicked: popup.close()
            }
        }
        ColumnLayout { id: inner; spacing: 12; Layout.fillWidth: true }
        RowLayout {
            Layout.fillWidth: true
            visible: popup.submitLabel !== ""
            spacing: 10
            Item { Layout.fillWidth: true }
            AppButton { text: popup.cancelLabel; onClicked: popup.close() }
            AppButton {
                objectName: popup.objectName + "-submit"
                text: popup.submitLabel
                kind: popup.danger ? "danger" : "primary"
                enabled: popup.canSubmit
                onClicked: popup.submitted()
            }
        }
    }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 95 } }
}
