pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

TaskPage {
    id: page
    key: "daily"
    title: "清日常"
    summary: "从游戏主页开始，仅使用免费次数"
    readonly property var cfg: app.options.daily
    readonly property var selected: cfg.checked
    readonly property var tasks: app.tasks
    readonly property bool all: selected.length === tasks.length
    readonly property int gap: shell.narrow ? 16 : 22
    readonly property int titleWidth: shell.narrow ? 151 : 180
    readonly property int endWidth: shell.narrow ? 96 : 116
    ready: selected.length > 0
    startText: ready ? "开始执行  " + selected.length + " 项" : "请选择任务"

    function toggle(key) {
        let ids = selected.filter(id => id !== key)
        if (ids.length === selected.length) ids.push(key)
        app.save("daily", {checked: ids})
    }
    function shortResult(result) {
        if (!result) return "—"
        if (result.status !== "done") return Theme.statusText(result.status)
        const text = result.detail
        if (text.length <= 7) return text
        const m = text.match(/\d+/g) || []
        switch (result.task) {
        case "claim_idle_reward": return text.includes("暂无") ? "暂无奖励" : "已收取"
        case "claim_gifts": return m.length ? m[0] + " 件" : "已领完"
        case "adventure_forces": if (m.length) return m[0] + " 个势力"; break
        case "adventure_intercept": if (m.length === 3) return m[0] + " 战 " + m[2] + " 扫"; break
        case "expedition": if (m.length >= 2) return "完成 " + (Number(m[0])+Number(m[1])) + " 次"; break
        case "daily_pack": return text.includes("没有") ? "暂无礼包" : "已领取"
        case "tavern": return m.length ? m[m.length - 1] + " 间 Great" : "已营业"
        case "claim_missions": return "已领完"
        }
        return "已完成"
    }

    idle: ColumnLayout {
        spacing: page.shell.compact ? 5 : 9
        Panel {
            id: table
            Layout.fillWidth: true
            Layout.fillHeight: true
            readonly property int header: page.shell.compact ? 36 : 42
            Rectangle {
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: 1
                height: table.header
                topLeftRadius: Theme.radius - 1
                topRightRadius: Theme.radius - 1
                color: "#232e46"
            }
            Column {
                anchors.fill: parent
                anchors.margins: 1
                RowLayout {
                    width: parent.width - page.gap * 2
                    x: page.gap
                    height: table.header
                    spacing: 0
                    AbstractButton {
                        id: allButton
                        objectName: "select-all"
                        Layout.preferredWidth: page.titleWidth + 40
                        Layout.fillHeight: true
                        text: "全选"
                        hoverEnabled: true
                        Accessible.role: Accessible.CheckBox
                        Accessible.checked: page.all
                        focusPolicy: Qt.StrongFocus
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        onClicked: page.app.save("daily", {checked: page.all ? [] : page.tasks.map(t => t.id)})
                        contentItem: RowLayout {
                            spacing: 20
                            CheckMark {
                                selected: page.all
                                partial: !page.all && page.ready
                                highlight: allButton.visualFocus || allButton.hovered
                            }
                            LabelText {
                                text: "全选"; color: allButton.hovered || allButton.visualFocus ? Theme.gold : Theme.text
                                font.pixelSize: 13; Layout.fillWidth: true
                            }
                        }
                    }
                    LabelText { text: "执行规则"; font.pixelSize: 13; color: Theme.text; Layout.fillWidth: true }
                    LabelText { text: "上次结果"; font.pixelSize: 13; color: Theme.text }
                }
                Repeater {
                    model: page.tasks
                    AbstractButton {
                        id: row
                        required property int index
                        required property var modelData
                        readonly property bool chosen: page.selected.includes(modelData.id)
                        readonly property var result: page.app.lastDaily[modelData.id]
                        readonly property bool intercept: modelData.id === "adventure_intercept"
                        objectName: "task-" + modelData.id
                        width: parent.width
                        height: Math.round((parent.height - table.header) * (index + 1) / page.tasks.length)
                                - Math.round((parent.height - table.header) * index / page.tasks.length)
                        hoverEnabled: true
                        focusPolicy: Qt.StrongFocus
                        horizontalPadding: page.gap
                        text: modelData.name
                        Accessible.role: Accessible.CheckBox
                        Accessible.checked: chosen
                        Accessible.description: modelData.note
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        onClicked: page.toggle(modelData.id)
                        background: Rectangle {
                            color: row.hovered || row.visualFocus ? Theme.hover
                                : !row.chosen ? "#141b2b" : row.index % 2 === 0 ? Theme.panel : "#1d263b"
                            bottomLeftRadius: row.index === page.tasks.length - 1 ? Theme.radius - 1 : 0
                            bottomRightRadius: bottomLeftRadius
                            border.color: row.visualFocus ? Theme.gold : "transparent"
                            Behavior on color { ColorAnimation { duration: 100 } }
                            Rectangle {
                                height: 1
                                width: parent.width
                                color: row.index === 0 ? Theme.border : Theme.subtle
                            }
                        }
                        contentItem: RowLayout {
                            spacing: 0
                            CheckMark { selected: row.chosen; highlight: row.hovered; Layout.rightMargin: 20 }
                            RowLayout {
                                Layout.preferredWidth: page.titleWidth
                                Layout.maximumWidth: page.titleWidth
                                spacing: 12
                                Relic {
                                    objectName: "task-icon-" + row.modelData.id
                                    name: row.modelData.id
                                    size: page.shell.compact ? 32 : 36
                                    opacity: row.chosen ? 1 : 0.44
                                    scale: row.down ? 0.9 : row.hovered ? 1.09 : 1
                                    Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
                                }
                                LabelText {
                                    Layout.fillWidth: true
                                    text: row.modelData.name
                                    color: row.chosen ? Theme.strong : Theme.muted
                                    font.pixelSize: page.shell.narrow ? 14 : 15
                                    font.weight: Font.DemiBold
                                }
                            }
                            OverflowText {
                                Layout.fillWidth: true
                                Layout.rightMargin: 7
                                font.pixelSize: 13
                                color: row.chosen ? Theme.text : Theme.muted
                                text: row.modelData.note
                            }
                            Picker {
                                objectName: row.intercept ? "daily-strategy" : ""
                                Layout.preferredWidth: page.shell.narrow ? 110 : 124
                                implicitHeight: 33
                                visible: row.intercept
                                Accessible.name: "迎击战战斗策略"
                                model: Theme.strategies
                                currentIndex: Theme.strategyIndex(page.cfg.strategy)
                                onActivated: function(i) { page.app.save("daily", {strategy: Theme.strategyKey(i)}) }
                            }
                            LabelText {
                                Layout.preferredWidth: page.endWidth
                                text: page.shortResult(row.result)
                                color: row.result ? Theme.statusColor(row.result.status) : Theme.dim
                                horizontalAlignment: Text.AlignRight
                                font.pixelSize: 13
                                HoverHandler { id: resultHover }
                                Tip {
                                    visible: resultHover.hovered && !!row.result
                                    text: row.result ? row.result.started + "\n" + row.result.detail : ""
                                }
                            }
                        }
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 7
            Glyph { name: "save"; color: Theme.muted; size: 16 }
            LabelText {
                text: "自动保存勾选和战斗策略"
                font.pixelSize: 12
                color: Theme.muted
                Layout.fillWidth: true
            }
            AppButton {
                text: "查看运行记录"; glyph: "right"; kind: "link"; small: true; trailing: true
                onClicked: page.shell.pageKey = "history"
            }
        }
    }
}
