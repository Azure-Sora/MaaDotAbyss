pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: rootWindow
    required property var app
    readonly property var run: app.run
    readonly property bool busy: !!run.running
    readonly property bool watching: visible && visibility !== Window.Minimized && busy && run.owner === pageKey
    readonly property bool previewActive: watching && page.item instanceof TaskPage && (page.item as TaskPage).showPreview
    onPreviewActiveChanged: app.watchPreview(previewActive)
    readonly property string mapMode: visible && visibility !== Window.Minimized && !busy
                                      && ["refresh", "classic"].includes(pageKey) ? pageKey : ""
    onMapModeChanged: app.watchMap(mapMode)
    readonly property bool narrow: width < 1040
    readonly property int inset: narrow ? 18 : Math.min(40, Math.round(width * 0.024))
    readonly property bool compact: height < 660
    readonly property alias banner: panorama
    property string pageKey: "daily"
    property string abyssMode: "refresh"
    property string selectedStrategy: "collapse"
    onPageKeyChanged: if (pageKey === "classic" || pageKey === "refresh") abyssMode = pageKey
    property bool quitAfterStop: false
    title: Qt.application.name
    color: Theme.base
    minimumWidth: 930
    minimumHeight: 600
    width: Math.max(minimumWidth, Math.min(1120, Screen.desktopAvailableWidth - 48))
    height: Math.max(minimumHeight, Math.min(730, Screen.desktopAvailableHeight - 68))
    palette.highlight: Theme.gold
    palette.highlightedText: Theme.ink
    palette.windowText: Theme.strong
    palette.text: Theme.text
    palette.buttonText: Theme.strong
    palette.button: Theme.raised
    palette.base: Theme.base
    palette.window: Theme.panel
    palette.mid: Theme.border
    signal showConnection()
    property bool pendingUpdate: false
    function showUpdate() {
        pendingUpdate = false
        updateSheet.open()
    }
    function showLog(record) { logs.show(record) }
    function message(value) {
        toastText.text = value
        toast.open()
        dismiss.restart()
    }
    onClosing: function(event) {
        app.refresh()
        if (busy) {
            event.accepted = false
            if (!quitAfterStop) confirmExit.open()
        }
    }
    onBusyChanged: {
        if (!busy && quitAfterStop) Qt.callLater(rootWindow.close)
        else if (!busy && pendingUpdate && app.updater.state.tag) showUpdate()
    }
    Connections {
        target: rootWindow.app
        function onNotice(text) { rootWindow.message(text) }
        function onActivate() {
            if (rootWindow.visibility === Window.Minimized) rootWindow.showNormal()
            rootWindow.raise()
            rootWindow.requestActivate()
        }
    }

    NavRail { id: nav; shell: rootWindow; anchors.left: parent.left; height: parent.height }
    Item {
        id: area
        anchors.left: nav.right
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.leftMargin: rootWindow.inset
        anchors.rightMargin: rootWindow.inset
        anchors.bottomMargin: rootWindow.compact ? 10 : 15

        Panorama {
            id: panorama
            shell: rootWindow
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width + rootWindow.inset * 2
        }
        Loader {
            id: page
            objectName: "page"
            width: Math.min(parent.width, 1160)
            height: parent.height
            anchors.horizontalCenter: parent.horizontalCenter
            sourceComponent: {
                switch (rootWindow.pageKey) {
                case "refresh":
                case "classic": return abyss
                case "strategies": return strategies
                case "history": return history
                case "settings": return settings
                default: return daily
                }
            }
            onLoaded: fade.restart()
            NumberAnimation { id: fade; target: page; property: "opacity"; from: 0.72; to: 1; duration: 125 }
        }
    }
    Component { id: daily; DailyPage { shell: rootWindow } }
    Component { id: abyss; AbyssPage { shell: rootWindow } }
    Component { id: strategies; StrategyPage { shell: rootWindow } }
    Component { id: history; HistoryPage { shell: rootWindow } }
    Component { id: settings; SettingsPage { shell: rootWindow } }

    LogSheet { id: logs; shell: rootWindow }
    UpdateSheet { id: updateSheet; shell: rootWindow }
    Connections {
        target: rootWindow.app.updater
        function onAvailable() {
            if (rootWindow.busy) rootWindow.pendingUpdate = true
            else rootWindow.showUpdate()
        }
    }
    Sheet {
        id: confirmExit
        objectName: "confirm-exit"
        title: "要停止任务并退出吗？"
        submitLabel: "停止并退出"
        cancelLabel: "继续运行"
        danger: true
        LabelText {
            Layout.fillWidth: true
            text: "工具将停止发送后续操作。游戏已经收到的操作仍可能继续，深渊进度请在游戏内确认。"
            wrapMode: Text.Wrap
        }
        onSubmitted: {
            close()
            if (!rootWindow.busy) { rootWindow.close(); return }
            rootWindow.quitAfterStop = true
            rootWindow.app.stop(rootWindow.run.owner)
        }
    }
    Popup {
        id: toast
        parent: Overlay.overlay
        x: Math.round((rootWindow.width - width) / 2)
        y: rootWindow.height - height - 30
        padding: 14
        width: Math.min(implicitWidth, rootWindow.width - 90)
        closePolicy: Popup.CloseOnPressOutside | Popup.CloseOnEscape
        background: Rectangle { radius: 6; color: Theme.raised; border.color: Theme.outline }
        contentItem: LabelText { id: toastText; color: Theme.strong; wrapMode: Text.Wrap }
        Timer { id: dismiss; interval: 3800; onTriggered: toast.close() }
    }

    // 打包后的离线启动检查。依次实例化懒加载页面，绝不启动游戏任务。
    function smokeTest() { validate.start() }
    Timer {
        id: validate
        property var pages: ["daily", "refresh", "classic", "strategies", "history", "settings"]
        property int step: 0
        property int retries: 40
        repeat: true
        interval: 80
        onTriggered: {
            if (page.status !== Loader.Ready || page.item.objectName !== pages[step]) {
                Qt.exit(3)
                return
            }
            if (step + 1 < pages.length) {
                rootWindow.pageKey = pages[++step]
            } else if (panorama.ready && nav.ready) {
                Qt.exit(0)
            } else if (--retries === 0) {
                Qt.exit(5)
            }
        }
    }
}
