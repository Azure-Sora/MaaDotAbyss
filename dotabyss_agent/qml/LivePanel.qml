pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls

Panel {
    id: live
    required property var page
    color: Theme.rail
    readonly property var app: page.app
    readonly property var run: page.run
    Image {
        id: frame
        objectName: "preview"
        anchors.fill: parent
        anchors.margins: 9
        cache: false
        fillMode: Image.PreserveAspectFit
        source: live.app.preview
    }
    // 四角只沿着等比预览的外侧，保留游戏 HUD 的全部像素。
    Item {
        anchors.centerIn: frame
        width: frame.paintedWidth + 8
        height: frame.paintedHeight + 8
        visible: frame.status === Image.Ready
        Repeater {
            model: 4
            Item {
                required property int index
                width: 14
                height: width
                x: index % 2 ? parent.width - width : 0
                y: index > 1 ? parent.height - height : 0
                rotation: [0, 90, 270, 180][index]
                Rectangle { width: parent.width; height: 2; color: "#c4ac82" }
                Rectangle { height: parent.height; width: 2; color: "#c4ac82" }
            }
        }
    }
    ColumnLayout {
        anchors.centerIn: parent
        visible: frame.status !== Image.Ready
        spacing: 12
        Glyph { name: "screen"; color: Theme.dim; size: 32; Layout.alignment: Qt.AlignHCenter }
        LabelText {
            color: Theme.muted; font.pixelSize: 13
            text: live.run.stopping ? "正在停止" : "等待游戏画面…"
        }
    }
    AppButton {
        objectName: "expand-preview"
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 9
        glyph: "expand"; small: true
        hint: "放大游戏画面"
        Accessible.name: hint
        visible: frame.status === Image.Ready
        opacity: hovered || visualFocus ? 1 : 0.78
        onClicked: expanded.open()
    }
    Popup {
        id: expanded
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(live.page.shell.width - 48, (live.page.shell.height - 70) * 16 / 9)
        height: Math.round(width * 9 / 16) + 16
        modal: true
        focus: true
        padding: 8
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        Overlay.modal: Rectangle { color: "#c5090d19" }
        background: Panel { color: Theme.rail }
        contentItem: Image {
            fillMode: Image.PreserveAspectFit
            cache: false
            source: expanded.visible ? live.app.preview : ""
            TapHandler { onTapped: expanded.close() }
            AppButton {
                anchors.right: parent.right
                anchors.top: parent.top
                glyph: "close"; small: true
                Accessible.name: "关闭预览"
                onClicked: expanded.close()
            }
        }
    }
}
