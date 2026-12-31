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
    required property Component setup
    required property Component board
    property Component workspace: null
    readonly property var record: own ? run : (app.records.find(r => r.owner === key) || ({}))
    readonly property bool tight: height - shell.banner.height < 532
    readonly property int gutter: shell.narrow || tight ? 10 : 14
    readonly property int panelWidth: Math.round(Math.min(350, Math.max(274, width * 0.354)))
    property bool preview: false
    readonly property bool showPreview: live && (key === "daily" || preview)
    onLiveChanged: preview = false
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
            light: page.shell.banner.light
            narrow: page.shell.narrow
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
    Loader {
        visible: !!page.workspace
        Layout.fillWidth: true; Layout.fillHeight: true
        sourceComponent: page.workspace
    }
    RowLayout {
        visible: !page.workspace
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: page.gutter
        Loader {
            objectName: "setup"
            Layout.minimumWidth: page.panelWidth
            Layout.maximumWidth: page.panelWidth
            Layout.fillHeight: true
            sourceComponent: page.workspace ? null : page.setup
        }
        Loader {
            objectName: page.live ? "live" : "overview"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumWidth: 0
            sourceComponent: page.workspace ? null : page.board
        }
    }
}
