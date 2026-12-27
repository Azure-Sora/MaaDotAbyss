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

    PageHeading {
        title: page.title
        subtitle: page.live ? (page.run.stopping ? "正在停止，等待当前操作返回" : "运行中  ·  " + page.run.started + " 开始")
                            : page.summary
        AppButton {
            objectName: "run-button"
            kind: page.live ? "danger" : page.elsewhere ? "normal" : "primary"
            text: page.live ? (page.run.stopping ? "正在停止" : "停止运行")
                  : page.elsewhere ? "查看" + page.run.title + "进度" : page.startText
            glyph: page.live ? "stop" : page.elsewhere ? "right" : "play"
            trailing: page.elsewhere
            Layout.minimumWidth: 134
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
        Layout.preferredHeight: 43
        Layout.bottomMargin: 12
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
