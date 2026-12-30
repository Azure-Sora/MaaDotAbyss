pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Sheet {
    id: sheet
    required property var shell
    readonly property var updater: shell.app.updater
    readonly property var info: updater.state
    readonly property bool saved: info.phase === "saved"
    readonly property bool downloading: info.phase === "downloading"
    readonly property bool installing: ["verifying", "installing"].includes(info.phase)
    objectName: "update-sheet"
    title: saved ? "更新包已下载" : installing ? "正在更新助手" : downloading ? "正在下载更新" : "发现新版本 " + info.tag
    width: Math.min(630, shell.width - 80)
    submitLabel: saved ? "打开下载目录" : downloading ? "取消下载" : installing ? "更新中…" :
                 !info.size ? "查看发布页" : info.phase === "failed" ? "重试" : info.install ? "立即更新" : "一键下载"
    canSubmit: !installing && (!info.install || !shell.busy || !info.size)
    cancelLabel: downloading || installing ? "转到后台" : saved ? "关闭" : "稍后再说"
    onSubmitted: {
        if (saved) updater.openFolder()
        else if (downloading) updater.cancel()
        else if (!info.size) Qt.openUrlExternally("https://github.com/Azure-Sora/MaaDotAbyss/releases/latest")
        else updater.download()
    }
    onOpened: (logView.contentItem as Flickable).contentY = 0
    RowLayout {
        Layout.fillWidth: true
        LabelText { text: "MaaDotAbyss   " + sheet.info.current; color: Theme.muted }
        Glyph { name: "right"; size: 16; color: Theme.muted }
        LabelText { text: sheet.info.tag; color: Theme.gold; font.weight: Font.Bold }
        Item { Layout.fillWidth: true }
        LabelText {
            text: sheet.info.source + (sheet.info.size ? "   ·   " + (sheet.info.size / 1048576).toFixed(1) + " MiB" : "")
            font.pixelSize: 13; color: Theme.muted
        }
    }
    RowLayout {
        Layout.fillWidth: true
        LabelText { Layout.fillWidth: true; text: "更新日志"; font.weight: Font.DemiBold; color: Theme.strong }
        AppButton {
            text: "GitHub 发布页"; kind: "link"; small: true; glyph: "right"; trailing: true
            onClicked: Qt.openUrlExternally("https://github.com/Azure-Sora/MaaDotAbyss/releases/tag/" + sheet.info.tag)
        }
    }
    ScrollView {
        id: logView
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(325, sheet.shell.height - 335)
        clip: true
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        TextArea {
            objectName: "update-notes"
            readOnly: true; selectByMouse: true
            text: sheet.info.notes
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.PlainText
            color: Theme.text
            font.pixelSize: 14
            padding: 14
            background: Rectangle { color: Theme.rail; radius: 8; border.color: Theme.border }
        }
    }
    Rectangle {
        visible: sheet.downloading
        Layout.fillWidth: true; implicitHeight: 5
        color: Theme.raised; radius: 2
        Rectangle {
            width: parent.width * sheet.info.received / Math.max(1, sheet.info.size)
            height: parent.height; radius: 2; color: Theme.gold
        }
    }
    LabelText {
        Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 13
        color: sheet.saved ? Theme.mint : sheet.info.phase === "failed" || !sheet.info.size ? Theme.amber : Theme.muted
        text: sheet.saved ? "已通过 SHA-256 校验。更新包已保存到\n" + sheet.info.folder
            : sheet.downloading || sheet.installing || sheet.info.phase === "failed" ? sheet.info.message
            : !sheet.info.size ? "未找到可校验的 Windows 更新包，请前往发布页查看。"
            : sheet.info.install && sheet.shell.busy ? "请等待当前任务结束后再更新。"
            : sheet.info.install ? "校验通过后将自动替换并重启助手。请先保存编辑内容。配置和游戏桥将保留。"
            : "当前从源码运行，仅下载更新包到 .local/downloads，不替换源码。"
    }
}
