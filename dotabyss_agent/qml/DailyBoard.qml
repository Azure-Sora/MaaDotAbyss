pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Loader {
    id: board
    required property var page
    readonly property var app: page.app
    readonly property var info: app.overview
    readonly property int pad: width < 490 ? 13 : 18
    readonly property bool small: page.tight || width < 480
    readonly property var days: app.dailyWeek
    readonly property var today: days[6]
    readonly property int total: page.tasks.length
    sourceComponent: page.live ? running : idle

    component Value: RowLayout {
        id: metric
        required property string name
        required property string glyph
        required property string amount
        required property color tint
        spacing: board.small ? 7 : 10
        Glyph { name: metric.glyph; color: metric.tint; solid: metric.glyph === "bolt"; size: board.small ? 20 : 24 }
        ColumnLayout {
            spacing: 2
            LabelText { text: metric.name; font.pixelSize: 12; color: Theme.muted }
            LabelText {
                text: metric.amount; font.weight: Font.DemiBold
                font.pixelSize: board.small ? 16 : 19
                color: Theme.strong
            }
        }
    }
    Component {
        id: idle
        ColumnLayout {
            spacing: board.page.gutter
            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: board.small ? 96 : 114
                ColumnLayout {
                    anchors.fill: parent
                    anchors.leftMargin: board.pad
                    anchors.rightMargin: board.pad
                    anchors.topMargin: board.small ? 5 : 9
                    anchors.bottomMargin: board.small ? 9 : 14
                    spacing: 4
                    RowLayout {
                        spacing: 8
                        Diamond { color: Theme.gold; size: 6 }
                        LabelText { text: "游戏概况"; color: Theme.strong; font.weight: Font.DemiBold; font.pixelSize: 15 }
                        LabelText {
                            objectName: "home-level"
                            text: "Lv. " + (board.info.level ?? "—")
                            visible: board.info.level != null
                            font.family: "Segoe UI"; font.pixelSize: 14; color: Theme.gold; font.weight: Font.Bold
                        }
                        Item { Layout.fillWidth: true }
                        LabelText {
                            text: Theme.scene(board.info, board.app.bridgePort)
                            color: board.app.bridgePort > 0 ? Theme.mint : Theme.muted
                            font.pixelSize: 13
                        }
                        AppButton {
                            glyph: "reload"; small: true; kind: "quiet"; Layout.rightMargin: -6
                            hint: "刷新游戏状态"; Accessible.name: hint
                            onClicked: board.app.probe()
                        }
                    }
                    Rectangle { color: Theme.subtle; implicitHeight: 1; Layout.fillWidth: true }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.leftMargin: 2
                        Layout.rightMargin: 6
                        spacing: 4
                        Value {
                            objectName: "home-stamina"
                            name: "体力"; glyph: "bolt"; tint: Theme.mint
                            amount: board.info.stamina == null ? "—" : board.info.stamina + " / " + board.info.maxStamina
                        }
                        Item { Layout.fillWidth: true }
                        Rectangle { implicitWidth: 1; implicitHeight: 29; color: Theme.border }
                        Item { Layout.fillWidth: true }
                        Value { name: "宝石"; glyph: "gem"; tint: Theme.lilac; amount: Theme.number(board.info.gems) }
                        Item { Layout.fillWidth: true }
                        Rectangle { implicitWidth: 1; implicitHeight: 29; color: Theme.border }
                        Item { Layout.fillWidth: true }
                        Value { name: "金币"; glyph: "coin"; tint: Theme.gold; amount: Theme.number(board.info.gold) }
                    }
                }
            }
            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredHeight: 206
                Layout.minimumHeight: 135
                Layout.maximumHeight: Math.round(board.width * 0.49)
                color: Theme.rail
                BoardArt { anchors.fill: parent; anchors.margins: 2; band: 0 }
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    radius: Theme.radius - 1
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: "#e90f1529" }
                        GradientStop { position: 0.38; color: "#b4101529" }
                        GradientStop { position: 0.72; color: "transparent" }
                    }
                }
                ColumnLayout {
                    anchors.left: parent.left
                    anchors.leftMargin: board.pad + 5
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width * 0.42
                    spacing: board.small ? 4 : 8
                    LabelText {
                        text: board.today.month + " 月 " + board.today.day + " 日    星期" + board.today.weekday
                        font.pixelSize: 13
                        color: Theme.cream
                    }
                    RowLayout {
                        spacing: 5
                        LabelText {
                            text: String(board.today.ids.length)
                            font.family: "Segoe UI"
                            font.pixelSize: board.small ? 35 : 44
                            font.weight: Font.Bold
                            color: Theme.gold
                        }
                        LabelText {
                            text: "/ " + board.total
                            font.family: "Segoe UI"
                            font.pixelSize: 20
                            font.weight: Font.DemiBold
                            color: Theme.cream
                        }
                        LabelText { text: "今日完成"; font.pixelSize: 14; color: Theme.strong; Layout.leftMargin: 4 }
                    }
                    RunMeter {
                        objectName: "today-meter"
                        Layout.fillWidth: true
                        daily: true
                        position: board.today.ids.length
                        goal: board.total
                    }
                    AppButton {
                        objectName: "pending-tasks"
                        Layout.leftMargin: -5
                        kind: "link"; small: true; trailing: true; glyph: "right"
                        text: board.today.ids.length === board.total ? "查看运行记录" : "只选未完成"
                        hint: "以本机今天成功执行的日常为准"
                        onClicked: {
                            if (board.today.ids.length === board.total) board.page.shell.pageKey = "history"
                            else {
                                const remaining = board.page.tasks.map(t => t.id).filter(k => !board.today.ids.includes(k))
                                if (board.app.save("daily", {checked: remaining}))
                                    board.page.shell.message("已勾选 " + remaining.length + " 项今天尚未完成的任务")
                            }
                        }
                    }
                }
            }
            Panel {
                id: week
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredHeight: 193
                Layout.minimumHeight: 145
                property int index: 6
                readonly property var day: board.days[index]
                readonly property var latest: board.app.records.find(r => r.id === day.last)
                ColumnLayout {
                    anchors.fill: parent
                    anchors.leftMargin: board.pad
                    anchors.rightMargin: board.pad
                    anchors.topMargin: board.small ? 7 : 11
                    anchors.bottomMargin: board.small ? 6 : 10
                    spacing: board.small ? 4 : 8
                    RowLayout {
                        spacing: 8
                        Relic { name: "claim_missions"; size: 22 }
                        LabelText {
                            text: "近七天日常"
                            color: Theme.strong; font.pixelSize: 15; font.weight: Font.DemiBold
                        }
                        Item { Layout.fillWidth: true }
                        LabelText {
                            text: "按本机记录统计"
                            color: Theme.muted; font.pixelSize: 12
                            HoverHandler { id: localHint }
                            Tip { visible: localHint.hovered; text: "按本机开始日期汇总最近 30 次运行，同一天同一项只计一次" }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        spacing: board.small ? 5 : 8
                        Repeater {
                            model: board.days
                            AbstractButton {
                                id: cell
                                required property var modelData
                                required property int index
                                readonly property bool current: week.index === index
                                readonly property int done: modelData.ids.length
                                objectName: "day-" + index
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                Layout.fillHeight: true
                                hoverEnabled: true
                                focusPolicy: Qt.StrongFocus
                                Accessible.name: modelData.month + " 月 " + modelData.day + " 日，完成 " + done + " 项"
                                HoverHandler { cursorShape: Qt.PointingHandCursor }
                                onClicked: week.index = index
                                background: Rectangle {
                                    radius: 5
                                    border.color: cell.visualFocus ? Theme.strong : cell.current ? "#b99461" : Theme.border
                                    color: cell.current ? Theme.selected : cell.hovered ? Theme.hover : "#151d30"
                                }
                                contentItem: ColumnLayout {
                                    spacing: 1
                                    Item { Layout.fillHeight: true }
                                    LabelText {
                                        Layout.alignment: Qt.AlignHCenter
                                        text: cell.index === 6 ? "今天" : "周" + cell.modelData.weekday
                                        color: cell.current ? Theme.gold : Theme.text
                                        font.pixelSize: 12
                                    }
                                    LabelText {
                                        Layout.alignment: Qt.AlignHCenter
                                        text: cell.modelData.day
                                        font.family: "Segoe UI"
                                        font.weight: Font.DemiBold
                                        font.pixelSize: board.small ? 16 : 19
                                        color: cell.current ? Theme.cream : Theme.strong
                                    }
                                    Item { Layout.fillHeight: true }
                                    Glyph {
                                        visible: cell.done === board.total
                                        name: "check"; size: 16; color: Theme.mint
                                        Layout.alignment: Qt.AlignHCenter
                                    }
                                    LabelText {
                                        visible: cell.done !== board.total
                                        Layout.alignment: Qt.AlignHCenter
                                        text: cell.modelData.sessions ? cell.done + " 项" : "—"
                                        font.pixelSize: 12
                                        color: cell.done ? Theme.mint : Theme.dim
                                    }
                                    Item { Layout.fillHeight: true }
                                }
                            }
                        }
                    }
                    RowLayout {
                        spacing: 8
                        Glyph { name: "clock"; color: Theme.muted; size: 15 }
                        OverflowText {
                            Layout.fillWidth: true
                            color: week.latest ? Theme.statusColor(week.latest.status) : Theme.text
                            font.pixelSize: 13
                            text: !week.latest ? (week.index === 6 ? "今天" : "当天") + "还没有日常记录"
                                : week.day.sessions + " 次运行  ·  " + Theme.duration(week.day.duration)
                                  + "  ·  最近" + Theme.statusText(week.latest.status)
                        }
                        AppButton {
                            objectName: "day-detail"; small: true; kind: "link"; glyph: "right"; trailing: true
                            text: week.latest ? "最近日志" : "运行记录"
                            Layout.rightMargin: -5
                            onClicked: {
                                if (week.latest) board.page.shell.showLog(week.latest)
                                else board.page.shell.pageKey = "history"
                            }
                        }
                    }
                }
            }
        }
    }
    Component {
        id: running
        ColumnLayout {
            spacing: board.page.gutter
            Panel {
                id: progress
                Layout.fillWidth: true
                Layout.preferredHeight: board.small ? 65 : 77
                readonly property var task: board.page.tasks.find(t => t.id === board.page.run.current)
                readonly property var battle: board.page.run.view?.battle || ({})
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: board.small ? 11 : 14
                    spacing: 7
                    RowLayout {
                        spacing: 8
                        Relic { name: progress.task?.id || "daily"; size: 24 }
                        OverflowText {
                            Layout.fillWidth: true
                            font.weight: Font.DemiBold; color: Theme.strong
                            text: (progress.task?.name || "连接游戏") + (progress.battle.active
                                ? "   ·   能量 " + (progress.battle.mana ?? "—") + "   ·   崩坏 " + progress.battle.casts + " 次" : "")
                        }
                        LabelText { text: meter.position + " / " + meter.goal + " 项"; color: Theme.gold }
                    }
                    RunMeter {
                        id: meter
                        objectName: "run-meter"
                        daily: true
                        position: (board.page.run.results || []).filter(r => r.status === "done").length
                        goal: board.page.run.ids?.length ?? 0
                        Layout.fillWidth: true
                    }
                }
            }
            LivePanel {
                page: board.page
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredHeight: Math.round(board.width * 9 / 16) + 18
            }
            ActivityPanel {
                page: board.page
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 95
                Layout.preferredHeight: board.small ? 115 : 155
            }
        }
    }
}
