pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

TaskPage {
    id: dailyPage
    key: "daily"
    title: "清日常"
    summary: "从游戏主页开始，仅使用免费次数"
    readonly property var cfg: app.options.daily
    readonly property var selected: live ? run.ids : cfg.checked
    readonly property var tasks: app.tasks
    readonly property bool all: selected.length === tasks.length
    readonly property int pad: shell.narrow ? 13 : 16
    readonly property var today: app.dailyWeek[6]
    ready: selected.length > 0
    startText: ready ? "开始执行  " + selected.length + " 项" : "请选择任务"

    function toggle(key) {
        let ids = selected.filter(id => id !== key)
        if (ids.length === selected.length) ids.push(key)
        app.save("daily", {checked: ids})
    }
    setup: Panel {
        id: table
        readonly property int header: dailyPage.tight ? 40 : 47
        readonly property int footer: dailyPage.tight ? 52 : 64
        Rectangle {
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 1
            height: table.header
            topLeftRadius: Theme.radius - 1
            topRightRadius: Theme.radius - 1
            color: "#253048"
        }
        Column {
            anchors.fill: parent
            anchors.margins: 1
            RowLayout {
                width: parent.width - dailyPage.pad * 2
                x: dailyPage.pad
                height: table.header
                spacing: 7
                AbstractButton {
                    id: allButton
                    objectName: "select-all"
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    text: dailyPage.live ? "本次任务" : "全选"
                    enabled: !dailyPage.live
                    Accessible.role: Accessible.CheckBox
                    Accessible.checked: dailyPage.all
                    Layout.fillHeight: true
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    onClicked: dailyPage.app.save("daily", {checked: dailyPage.all ? [] : dailyPage.tasks.map(t => t.id)})
                    contentItem: RowLayout {
                        spacing: 12
                        CheckMark {
                            visible: !dailyPage.live
                            selected: dailyPage.all
                            partial: !dailyPage.all && dailyPage.ready
                            highlight: allButton.hovered || allButton.visualFocus
                        }
                        LabelText {
                            text: allButton.text
                            font.pixelSize: 14
                            color: allButton.hovered || allButton.visualFocus ? Theme.gold : Theme.strong
                        }
                    }
                }
                LabelText {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignRight
                    font.pixelSize: 13
                    color: Theme.gold
                    text: dailyPage.live ? dailyPage.selected.length + " 项" : "已选 " + dailyPage.selected.length + " / " + dailyPage.tasks.length
                }
            }
            Repeater {
                model: dailyPage.tasks
                AbstractButton {
                    id: row
                    required property int index
                    required property var modelData
                    readonly property bool chosen: dailyPage.selected.includes(modelData.id)
                    readonly property var result: dailyPage.live ? dailyPage.run.results.find(r => r.task === modelData.id) : dailyPage.app.lastDaily[modelData.id]
                    readonly property bool current: dailyPage.live && chosen && !result && dailyPage.run.current === modelData.id
                    readonly property bool todayDone: dailyPage.today.ids.includes(modelData.id)
                    objectName: "task-" + modelData.id
                    width: parent.width
                    readonly property real unit: (parent.height - table.header - table.footer) / dailyPage.tasks.length
                    height: Math.round(unit * (index + 1)) - Math.round(unit * index)
                    hoverEnabled: true
                    enabled: !dailyPage.live
                    focusPolicy: Qt.StrongFocus
                    horizontalPadding: dailyPage.pad
                    text: modelData.name
                    Accessible.role: Accessible.CheckBox
                    Accessible.checked: chosen
                    Accessible.description: modelData.note
                    HoverHandler { id: taskHover; cursorShape: row.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor }
                    Tip {
                        visible: taskHover.hovered
                        text: row.modelData.note + (row.result ? "\n" + (row.result.started || "") + "  " + row.result.detail : "")
                    }
                    onClicked: dailyPage.toggle(modelData.id)
                    background: Rectangle {
                        color: row.current ? "#3b3240" : row.hovered || row.visualFocus ? Theme.hover
                            : !row.chosen ? "#141b2b" : row.index % 2 === 0 ? Theme.panel : "#1d263b"
                        border.color: row.visualFocus ? Theme.gold : "transparent"
                        Behavior on color { ColorAnimation { duration: 100 } }
                        Rectangle { height: 1; width: parent.width; color: Theme.subtle }
                        Rectangle { width: 3; height: parent.height; visible: row.current; color: Theme.gold }
                    }
                    contentItem: RowLayout {
                        spacing: dailyPage.shell.narrow ? 9 : 12
                        CheckMark { visible: !dailyPage.live; selected: row.chosen; highlight: row.hovered }
                        LabelText {
                            visible: dailyPage.live
                            text: row.chosen ? String(dailyPage.selected.indexOf(row.modelData.id) + 1).padStart(2, "0") : "—"
                            font.pixelSize: 13
                            color: row.current ? Theme.gold : Theme.muted
                        }
                        Relic {
                            objectName: "task-icon-" + row.modelData.id
                            name: row.modelData.id
                            size: dailyPage.tight || dailyPage.shell.narrow ? 29 : 34
                            opacity: row.chosen ? 1 : 0.4
                            scale: row.down ? 0.9 : row.hovered ? 1.08 : 1
                            Behavior on scale { NumberAnimation { duration: 130 } }
                        }
                        LabelText {
                            Layout.fillWidth: true
                            text: row.modelData.name
                            color: row.current ? Theme.gold : row.chosen ? Theme.strong : Theme.muted
                            font.pixelSize: dailyPage.shell.narrow ? 14 : 15
                            font.weight: Font.DemiBold
                        }
                        LabelText {
                            font.pixelSize: 12
                            color: row.current ? Theme.gold : row.result ? Theme.statusColor(row.result.status) : Theme.dim
                            text: dailyPage.live ? (row.current ? "执行中" : row.result ? Theme.statusText(row.result.status) : row.chosen ? "等待" : "跳过")
                                  : row.todayDone ? "已完成" : row.result && row.result.status !== "done" ? Theme.statusText(row.result.status) : ""
                        }
                        Glyph { name: "check"; size: 15; color: Theme.mint; visible: row.todayDone && !dailyPage.live && !dailyPage.shell.narrow }
                    }
                }
            }
            Item {
                width: parent.width
                height: table.footer
                Rectangle { width: parent.width; height: 1; color: Theme.border }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: dailyPage.pad
                    anchors.rightMargin: dailyPage.pad
                    spacing: 8
                    Relic { name: "collapse"; size: 24 }
                    LabelText { text: "迎击战策略"; font.pixelSize: 13; Layout.fillWidth: true }
                    Picker {
                        objectName: "daily-strategy"
                        implicitWidth: dailyPage.shell.narrow ? 113 : 125
                        implicitHeight: 33
                        enabled: !dailyPage.live
                        Accessible.name: "迎击战战斗策略"
                        model: Theme.strategies
                        currentIndex: Theme.strategyIndex(dailyPage.live ? dailyPage.run.strategy : dailyPage.cfg.strategy)
                        onActivated: function(i) { dailyPage.app.save("daily", {strategy: Theme.strategyKey(i)}) }
                    }
                }
            }
        }
    }
    board: DailyBoard { page: dailyPage }
}
