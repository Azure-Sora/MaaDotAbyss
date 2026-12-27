pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    required property string key
    required property string title
    required property string summary
    required property string startText
    required property Component idle
    property bool ready: true
    readonly property var app: shell.app
    readonly property var run: shell.run
    readonly property bool own: run.owner === key
    readonly property bool live: own && shell.busy
    readonly property bool elsewhere: !own && shell.busy
    objectName: key
    spacing: 0

    Timer {
        id: clock
        interval: 1000
        running: page.live && page.shell.watching
        triggeredOnStart: true
        repeat: true
        property string elapsed: "00:00"
        readonly property string started: page.live ? page.run.started : ""
        readonly property double startMs: started ? Date.parse(started.replace(" ", "T")) : 0
        onTriggered: {
            const seconds = Math.max(0, Math.floor((Date.now() - startMs) / 1000))
            elapsed = Theme.elapsed(seconds)
        }
    }

    PageHeading {
        shell: page.shell
        title: page.title
        subtitle: !page.live ? page.summary : page.run.stopping ? "正在停止，等待当前操作返回"
            : "已运行 " + clock.elapsed + "  ·  " + clock.started.slice(-8) + " 开始"
        RunButton {
            objectName: "run-button"
            live: page.live
            elsewhere: page.elsewhere
            text: page.live ? (page.run.stopping ? "正在停止" : "停止运行")
                  : page.elsewhere ? "查看" + page.run.title + "进度" : page.startText
            enabled: page.live ? !page.run.stopping : page.elsewhere || page.ready
            onClicked: {
                if (page.live) page.app.stop(page.key)
                else if (page.elsewhere) page.shell.pageKey = page.run.owner
                else page.app.start(page.key)
            }
        }
    }
    Rectangle {
        id: noticeBar
        Layout.fillWidth: true
        Layout.preferredHeight: page.shell.compact ? 36 : 43
        Layout.bottomMargin: page.shell.compact ? 7 : 12
        visible: page.own && !page.live
        readonly property color tint: Theme.statusColor(page.run.status)
        radius: 8
        color: Theme.wash(tint, 0.095)
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 14
            anchors.rightMargin: 7
            spacing: 9
            Glyph { name: "info"; size: 16; color: noticeBar.tint }
            OverflowText {
                Layout.fillWidth: true
                text: page.own ? (page.run.status === "stopped" ? "" : Theme.statusText(page.run.status) + "  ·  ") + page.run.detail : ""
                color: noticeBar.tint
                font.pixelSize: 13
            }
            AppButton {
                kind: "quiet"; small: true; text: "查看日志"; glyph: "right"; trailing: true
                tint: noticeBar.tint
                onClicked: page.shell.showLog(page.run)
            }
        }
    }
    Loader {
        Layout.fillWidth: true
        Layout.fillHeight: true
        sourceComponent: page.live ? running : page.idle
    }
    Component { id: running; LivePanel { shell: page.shell } }
}
