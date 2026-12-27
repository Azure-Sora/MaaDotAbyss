pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: abyssBoard
    required property var page
    readonly property var record: page.record
    readonly property bool history: !page.live && !!record.id
    property bool showPlan: false
    readonly property bool past: history && !showPlan
    readonly property bool showRecord: past || page.live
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
    onMapOpenChanged: if (mapOpen && !page.own) showPlan = true
    property int selected: -1
    readonly property int index: selected >= 0 && selected < charts.length ? selected : charts.length - 1
    readonly property var chart: charts[index] || ({})
    spacing: page.gutter
    Connections {
        target: abyssBoard.page
        function onVersionChanged() { abyssBoard.showPlan = false; abyssBoard.selected = -1 }
        function onLiveChanged() { abyssBoard.showPlan = false; abyssBoard.selected = -1 }
        function onFinalFloorChanged() { if (abyssBoard.history) abyssBoard.showPlan = true }
        function onStartFloorChanged() { if (abyssBoard.history) abyssBoard.showPlan = true }
    }
    component Metric: RowLayout {
        id: metric
        required property string label
        required property string symbol
        required property color tone
        required property string value
        spacing: abyssBoard.small ? 4 : 6
        Glyph { name: metric.symbol; color: metric.tone; size: abyssBoard.small ? 16 : 18 }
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
                    text: abyssBoard.past ? (abyssBoard.mapOpen ? "当前地图" : "查看计划") : "上次探索"
                    glyph: "right"; trailing: true; kind: "link"; small: true
                    Layout.rightMargin: -6
                    onClicked: { abyssBoard.showPlan = !abyssBoard.showPlan; abyssBoard.selected = -1 }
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
                Metric { label: "深渊币"; symbol: "coin"; tone: Theme.gold; value: Theme.number(abyssBoard.stats.coins) }
                Item { Layout.fillWidth: true }
                Metric { label: "钥匙"; symbol: "key"; tone: Theme.blue; value: Theme.number(abyssBoard.stats.keys) }
                Item { Layout.fillWidth: true }
                Metric { label: "侵蚀"; symbol: "erosion"; tone: Theme.lilac; value: Theme.number(abyssBoard.stats.erosion) }
                Item { Layout.fillWidth: true; visible: !abyssBoard.page.old }
                Metric {
                    visible: !abyssBoard.page.old
                    label: "倒下"; symbol: "fallen"; tone: Theme.red
                    value: Theme.number(abyssBoard.report.battle?.active ? abyssBoard.report.battle.fallen : abyssBoard.stats.fallen)
                }
            }
            Rectangle { visible: abyssBoard.planning; Layout.fillWidth: true; implicitHeight: 1; color: Theme.subtle }
            RowLayout {
                visible: abyssBoard.planning
                Layout.fillWidth: true
                spacing: 3
                Metric {
                    symbol: "map"; label: "需探索"; tone: Theme.blue
                    value: abyssBoard.rooms > 0 ? abyssBoard.rooms + " 层" : "—"
                }
                Item { Layout.fillWidth: true }
                Metric {
                    objectName: "planned-tickets"
                    symbol: "ticket"; label: "预计用券"; tone: Theme.gold
                    value: abyssBoard.tickets ? abyssBoard.tickets + " 张" : "—"
                }
                Item { Layout.fillWidth: true }
                Metric {
                    symbol: "reload"; label: "续行"; tone: Theme.mint
                    value: abyssBoard.tickets ? (abyssBoard.tickets - 1) + " 次" : "—"
                }
            }
        }
    }
    RoutePanel {
        Layout.preferredHeight: 260
        Layout.minimumHeight: 155
        board: abyssBoard
        Layout.fillHeight: true
        Layout.fillWidth: true
    }
    RowLayout {
        spacing: abyssBoard.page.gutter
        Layout.fillWidth: true
        Layout.preferredHeight: abyssBoard.small ? 118 : Math.min(158, Math.round(abyssBoard.height * 0.26))
        Layout.fillHeight: false
        Layout.minimumHeight: abyssBoard.small ? 118 : 129
        BattleCard { board: abyssBoard; Layout.fillHeight: true; Layout.fillWidth: true; Layout.preferredWidth: 1 }
        LootCard { board: abyssBoard; Layout.fillHeight: true; Layout.fillWidth: true; Layout.preferredWidth: 1 }
    }
    ActivityPanel {
        visible: abyssBoard.showRecord
        page: abyssBoard.page
        Layout.fillWidth: true
        Layout.preferredHeight: abyssBoard.small ? 40 : 46
    }
}
