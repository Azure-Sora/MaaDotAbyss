pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: abyssBoard
    required property var page
    readonly property var record: page.record
    readonly property bool history: !page.live && !!record.id
    readonly property bool past: history && page.monitor
    readonly property bool showRecord: past || (page.live && page.monitor)
    readonly property var report: showRecord ? record.view || ({}) : ({})
    readonly property var game: page.app.overview
    readonly property bool attached: !page.shell.busy && !showRecord && game.version === page.version
    readonly property var stats: showRecord ? record.ledger || ({}) : attached && game.scene === "Nether" ? game : ({})
    readonly property bool known: stats.floor != null
    readonly property bool planning: !showRecord && !known
    readonly property int rooms: page.finalFloor - (page.startFloor === 1 ? 0 : page.startFloor)
    readonly property bool limited: rooms > page.cfg.max_rooms
    readonly property int tickets: Math.max(0, Math.ceil(Math.min(rooms, page.cfg.max_rooms) / 10))
    readonly property int floor: Math.max(stats.floor ?? 0, report.room?.floor ?? 0)
    readonly property int goal: showRecord && record.target ? record.target : page.cfg.target
    readonly property bool small: width < 490 || page.tight
    readonly property int pad: small ? 12 : 16
    readonly property bool mapOpen: !page.shell.busy && game.version === page.version && game.scene === "Nether" && game.floor != null
    readonly property bool currentMap: mapOpen && !showRecord && !!game.chart
    readonly property var charts: currentMap ? [game.chart] : report.charts || []

    property int selected: -1
    readonly property int index: selected >= 0 && selected < charts.length ? selected : charts.length - 1
    readonly property var chart: charts[index] || ({})
    spacing: page.gutter
    Connections {
        target: abyssBoard.page
        function onVersionChanged() { abyssBoard.selected = -1 }
        function onLiveChanged() { abyssBoard.selected = -1 }
        function onMonitorChanged() { abyssBoard.selected = -1 }
    }
    component Metric: RowLayout {
        id: metric
        required property string label
        required property string symbol
        required property string value
        spacing: abyssBoard.small ? 4 : 6
        Relic { name: metric.symbol; size: abyssBoard.small ? 18 : 22 }
        LabelText { text: metric.label; font.pixelSize: abyssBoard.small ? 12 : 13; color: Theme.muted }
        LabelText { text: metric.value; font.pixelSize: 14; color: Theme.strong; font.weight: Font.DemiBold }
    }
    Panel {
        Layout.fillWidth: true
        Layout.preferredHeight: abyssBoard.small ? 83 : 98
        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: abyssBoard.pad
            anchors.rightMargin: abyssBoard.pad
            anchors.topMargin: abyssBoard.small ? 5 : 8
            anchors.bottomMargin: abyssBoard.small ? 9 : 12
            spacing: abyssBoard.small ? 4 : 7
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Diamond { size: 6; color: abyssBoard.page.shell.banner.accent }
                LabelText {
                    text: abyssBoard.past ? "上次探索" : abyssBoard.page.live || abyssBoard.known ? "探索进度" : "探索计划"
                    font.pixelSize: 15; font.weight: Font.DemiBold; color: Theme.strong
                }
                LabelText {
                    objectName: "floor-label"
                    color: Theme.gold
                    font.pixelSize: 16
                    font.weight: Font.DemiBold
                    text: abyssBoard.known || abyssBoard.showRecord
                        ? (abyssBoard.known || abyssBoard.floor ? abyssBoard.floor : "—") + " / " + abyssBoard.goal + " 层"
                        : abyssBoard.page.startFloor + " → " + abyssBoard.goal + " 层"
                }
                Item { Layout.fillWidth: true }
                AppButton {
                    visible: abyssBoard.history
                    objectName: "toggle-plan"
                    text: abyssBoard.past ? "返回配置" : "上次探索"
                    glyph: "right"; trailing: true; kind: "link"; small: true
                    Layout.rightMargin: -6
                    onClicked: { abyssBoard.page.monitor = !abyssBoard.page.monitor; abyssBoard.selected = -1 }
                }
                OverflowText {
                    visible: !abyssBoard.history
                    text: abyssBoard.page.live ? (abyssBoard.report.room ? Theme.room(abyssBoard.report.room.kind) : "准备进入")
                        : abyssBoard.attached && abyssBoard.game.tickets != null ? "入场券 × " + abyssBoard.game.tickets
                        : Theme.scene(abyssBoard.game, abyssBoard.page.app.bridgePort)
                    font.pixelSize: 13
                    color: abyssBoard.page.app.bridgePort > 0 ? Theme.mint : Theme.muted
                }
            }
            RunMeter {
                objectName: "run-meter"
                visible: !abyssBoard.planning
                Layout.fillWidth: true
                daily: false
                position: abyssBoard.floor
                goal: abyssBoard.goal
            }
            RowLayout {
                visible: !abyssBoard.planning
                Layout.fillWidth: true
                spacing: 2
                Metric { label: "深渊币"; symbol: "coin"; value: Theme.number(abyssBoard.stats.coins) }
                Item { Layout.fillWidth: true }
                Metric { label: "钥匙"; symbol: "key"; value: Theme.number(abyssBoard.stats.keys) }
                Item { Layout.fillWidth: true }
                Metric { label: "侵蚀"; symbol: "erosion"; value: Theme.number(abyssBoard.stats.erosion) }
                Item { Layout.fillWidth: true; visible: !abyssBoard.page.old }
                Metric {
                    visible: !abyssBoard.page.old
                    label: "倒下"; symbol: "fallen"
                    value: Theme.number(abyssBoard.report.battle?.active ? abyssBoard.report.battle.fallen : abyssBoard.stats.fallen)
                }
            }
            Rectangle { visible: abyssBoard.planning; Layout.fillWidth: true; implicitHeight: 1; color: Theme.subtle }
            RowLayout {
                visible: abyssBoard.planning
                Layout.fillWidth: true
                spacing: 3
                Metric {
                    symbol: "map"; label: "需探索"
                    value: abyssBoard.rooms > 0 ? abyssBoard.rooms + " 层" : "—"
                }
                Item { Layout.fillWidth: true }
                Metric {
                    objectName: "planned-tickets"
                    symbol: "ticket"; label: "预计用券"
                    value: abyssBoard.tickets ? abyssBoard.tickets + " 张" : "—"
                }
                Item { Layout.fillWidth: true }
                Metric {
                    symbol: "resume"; label: "续行"
                    value: abyssBoard.tickets ? (abyssBoard.tickets - 1) + " 次" : "—"
                }
            }
        }
    }
    RowLayout {
        visible: abyssBoard.page.monitor && abyssBoard.page.live
        Layout.fillWidth: true; spacing: 10
        LabelText { text: "战斗策略"; color: Theme.text }
        StrategyPicker {
            objectName: "live-strategy"
            app: abyssBoard.page.app; selected: abyssBoard.page.run.strategy || abyssBoard.page.cfg.battle_strategy
            Layout.fillWidth: true; Layout.preferredWidth: 150
            onChosen: key => abyssBoard.page.save({battle_strategy: key})
        }
        LabelText { visible: !abyssBoard.page.old; text: "临时选路"; color: Theme.text }
        Picker {
            visible: !abyssBoard.page.old
            objectName: "live-route"
            readonly property var plans: abyssBoard.page.app.routes.plans
            readonly property var segment: Math.min(2, Math.floor(Math.max(0, abyssBoard.floor - 1)/10))
            readonly property string activeName: abyssBoard.page.run.routeNames?.[segment] || "按分段设置"
            model: ["自动 · " + activeName].concat(plans.map(p => p.name))
            currentIndex: plans.findIndex(p => p.id === abyssBoard.page.run.routeOverride) + 1
            Layout.fillWidth: true; Layout.preferredWidth: 142
            onActivated: i => abyssBoard.page.app.changeRoute("live", {id: i ? plans[i-1].id : ""})
        }
    }
    FoldCard {
        id: mapCard
        app: abyssBoard.page.app
        foldable: abyssBoard.page.monitor; tag: "map"; label: "地图路线"
        expandedHeight: abyssBoard.page.monitor ? (abyssBoard.page.showPreview ? Math.max(340, width*9/16+42) : 300)
                          : abyssBoard.graphAvailable ? 248 : 178
        Layout.fillWidth: true
        onFoldedChanged: if (folded && abyssBoard.page) abyssBoard.page.preview = false
        RoutePanel { board: abyssBoard; anchors.fill: parent }
    }
    readonly property bool graphAvailable: !!chart.nodes
    DecisionStrip { board: abyssBoard; visible: abyssBoard.showRecord && !!abyssBoard.report.decision; Layout.fillWidth: true }
    HarvestCard { board: abyssBoard; visible: abyssBoard.page.monitor && !abyssBoard.page.old; Layout.fillWidth: true }
    RowLayout {
        visible: abyssBoard.page.monitor
        spacing: abyssBoard.page.gutter; Layout.fillWidth: true
        FoldCard {
            app: abyssBoard.page.app
            label: "战斗状态"; tag: "battle"; expandedHeight: 148
            Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
            BattleCard { board: abyssBoard; anchors.fill: parent }
        }
        FoldCard {
            app: abyssBoard.page.app
            label: "代码与结算"; tag: "codes"; expandedHeight: 148
            Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
            LootCard { board: abyssBoard; anchors.fill: parent }
        }
    }
    FoldCard {
        app: abyssBoard.page.app
        visible: abyssBoard.showRecord
        Layout.fillWidth: true; label: "执行日志"; tag: "logs"; expandedHeight: abyssBoard.page.live ? 150 : 54
        ActivityPanel { anchors.fill: parent; page: abyssBoard.page }
    }
}
