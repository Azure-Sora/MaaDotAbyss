import QtQuick
import QtQuick.Layouts

RowLayout {
    id: brand
    property bool compact: false
    spacing: 9
    Image {
        source: "../../packaging/icon.png"
        sourceSize.width: 128
        Layout.preferredWidth: brand.compact ? 40 : 46
        Layout.preferredHeight: brand.compact ? 40 : 46
        fillMode: Image.PreserveAspectFit
        mipmap: true
    }
    ColumnLayout {
        spacing: 1
        LabelText {
            text: Qt.application.name
            color: Theme.cream
            font.pixelSize: brand.compact ? 15 : 18
            font.weight: Font.Bold
            font.family: "Segoe UI"
        }
        LabelText {
            text: "GAME ASSISTANT"
            font.family: "Segoe UI"
            font.weight: Font.DemiBold
            font.pixelSize: 9
            font.letterSpacing: brand.compact ? 0.7 : 1.4
            color: Theme.muted
        }
    }
}
