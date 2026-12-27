import QtQuick

Text {
    color: Theme.text
    font.pixelSize: 14
    textFormat: Text.PlainText
    verticalAlignment: Text.AlignVCenter
    elide: Text.ElideRight
    renderType: font.pixelSize < 16 && Screen.devicePixelRatio < 1.2 ? Text.NativeRendering : Text.QtRendering
}
