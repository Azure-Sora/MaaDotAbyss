import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Sheet {
    id: sheet
    required property var shell
    property string runId: ""
    property string dataText: ""
    readonly property bool live: shell.busy && shell.run.id === runId
    objectName: "log-sheet"
    submitLabel: ""
    width: Math.min(shell.width - 85, 910)

    function show(record) {
        runId = record.id
        title = record.title + "  ·  " + record.started
        dataText = shell.app.logs(runId)
        open()
        Qt.callLater(toBottom)
    }
    function toBottom() {
        const scroll = view.contentItem as Flickable
        scroll.contentY = Math.max(0, scroll.contentHeight - view.availableHeight)
    }
    Connections {
        target: sheet.shell.app
        enabled: sheet.visible
        function onRunChanged() {
            if (sheet.shell.app.run.id !== sheet.runId) return
            const scroll = view.contentItem as Flickable
            const follow = scroll.atYEnd || scroll.contentHeight <= scroll.height
            sheet.dataText = sheet.shell.app.logs(sheet.runId)
            if (follow) Qt.callLater(sheet.toBottom)
        }
    }
    ScrollView {
        id: view
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(510, sheet.shell.height - 220)
        clip: true
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        TextArea {
            readOnly: true
            selectByMouse: true
            text: sheet.dataText
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.PlainText
            color: Theme.text
            font.pixelSize: 14
            font.family: "Consolas"
            padding: 12
            background: Rectangle { color: Theme.rail; radius: 8; border.color: Theme.border }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        LabelText {
            Layout.fillWidth: true
            text: sheet.live ? "正在更新 · 向上滚动可暂停跟随" : "本次会话最多显示 1,200 行，历史记录保留最后 200 行"
            color: Theme.muted
            font.pixelSize: 13
        }
        AppButton { text: "复制日志"; glyph: "copy"; small: true; onClicked: sheet.shell.app.copyText(sheet.dataText) }
        AppButton { text: "关闭"; small: true; kind: "primary"; onClicked: sheet.close() }
    }
}
