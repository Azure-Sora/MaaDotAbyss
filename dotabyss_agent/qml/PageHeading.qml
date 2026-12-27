import QtQuick
import QtQuick.Layouts

RowLayout {
    id: heading
    property string title: ""
    property string subtitle: ""
    Layout.fillWidth: true
    Layout.preferredHeight: 61
    Layout.bottomMargin: 15
    spacing: 16
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 5
        LabelText {
            Layout.fillWidth: true
            text: heading.title
            font.pixelSize: 26
            font.weight: Font.Bold
            color: Theme.strong
        }
        LabelText {
            Layout.fillWidth: true
            text: heading.subtitle
            font.pixelSize: 13
            color: Theme.muted
            visible: text !== ""
        }
    }

}
