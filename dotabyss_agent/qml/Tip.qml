import QtQuick
import QtQuick.Controls

ToolTip {
    id: tip
    delay: 500
    timeout: 6500
    padding: 10
    width: Math.min(390, implicitWidth)
    background: Rectangle { radius: 7; color: Theme.raised; border.color: Theme.outline }
    contentItem: LabelText { text: tip.text; font.pixelSize: 13; wrapMode: Text.Wrap; color: Theme.strong }
}
