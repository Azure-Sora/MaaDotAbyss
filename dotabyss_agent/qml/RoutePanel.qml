pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

Panel {
    id: route
    required property var board
    readonly property var page: board.page
    readonly property bool graph: !!board.chart.nodes
    readonly property bool preview: page.showPreview
    readonly property bool small: width < 490
    readonly property bool history: board.past && !graph
    readonly property int target: board.showRecord ? Math.ceil(board.goal / 10) * 10 : page.finalFloor
    readonly property bool active: board.index === board.charts.length - 1 && page.live
    readonly property string hint: {
        if (graph) return board.chart.start + " – " + (board.chart.start + 9) + " 层"
        if (history) return "上次未记录地图"
        if (page.live) return "等待读图"
        if (board.known) return "当前第 " + board.floor + " 层"
        if (!page.valid) return "请调整目标层"
        if (board.limited) return "房间上限 " + page.cfg.max_rooms + "，将提前停止"
        return "预计第 " + target + " 层" + (page.cfg.settle_mode && (page.old || target < 30) ? "接管" : "结算")
    }
    color: Theme.rail
    BoardArt {
        visible: !route.preview
        anchors.fill: parent
        anchors.margins: 2
        band: route.page.old ? 2 : 1
        dim: route.graph ? 0.65 : 0.2
    }
    Rectangle {
        anchors.fill: parent
        anchors.margins: 1
        visible: !route.preview
        radius: Theme.radius - 1
        gradient: Gradient {
            GradientStop { position: 0; color: "#d20e1024" }
            GradientStop { position: 0.33; color: "transparent" }
            GradientStop { position: 0.72; color: "transparent" }
            GradientStop { position: 1; color: "#e80b1022" }
        }
    }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 4
        spacing: 0
        RowLayout {
            Layout.leftMargin: route.board.pad - 4
            Layout.rightMargin: 3
            Layout.fillWidth: true
            Layout.fillHeight: false
            Layout.preferredHeight: route.board.small ? 32 : 36
            spacing: route.small ? 5 : 8
            Glyph { name: route.preview ? "screen" : "map"; size: 17; color: Theme.cream }
            LabelText {
                text: route.preview ? "游戏画面" : route.graph ? "地图路线" : "路线预览"
                font.weight: Font.DemiBold; color: Theme.strong
                font.pixelSize: route.small ? 14 : 15
            }
            AppButton {
                objectName: "previous-map"
                visible: !route.preview && route.board.charts.length > 1
                glyph: "right"; rotation: 180; kind: "quiet"; small: true
                enabled: route.board.index > 0
                Accessible.name: "上一段地图"
                onClicked: route.board.selected = route.board.index - 1
            }
            LabelText {
                visible: !route.preview
                objectName: "route-hint"
                text: route.hint
                font.pixelSize: 13
                color: route.board.planning && route.board.limited ? Theme.amber : Theme.cream
            }
            AppButton {
                objectName: "next-map"
                visible: !route.preview && route.board.charts.length > 1
                glyph: "right"; kind: "quiet"; small: true
                enabled: route.board.index < route.board.charts.length - 1
                Accessible.name: "下一段地图"
                onClicked: route.board.selected = route.board.index + 1 === route.board.charts.length - 1
                           ? -1 : route.board.index + 1
            }
            Item { Layout.fillWidth: true }
            AppButton {
                objectName: "toggle-preview"
                visible: route.page.live
                glyph: route.preview ? "map" : "screen"; small: true; kind: "link"
                text: route.preview ? "返回地图" : "游戏画面"
                onClicked: route.page.preview = !route.page.preview
            }
            LabelText {
                visible: !route.page.live && route.board.past
                text: (route.board.record.started || "").slice(5, 16)
                color: Theme.muted; font.pixelSize: 12
            }
        }
        Loader {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredWidth: 320
            Layout.preferredHeight: 165
            sourceComponent: route.preview ? previewView : route.graph ? graphView : route.history ? unavailable : planView
        }
        RowLayout {
            visible: !route.preview && route.graph
            Layout.fillWidth: true
            Layout.fillHeight: false
            Layout.preferredHeight: route.board.small ? 23 : 28
            Layout.leftMargin: route.board.pad
            Layout.rightMargin: route.board.pad
            spacing: 6
            Diamond { size: 6; color: route.board.currentMap ? Theme.blue : Theme.mint }
            LabelText { text: route.board.currentMap ? "可进入" : "已进入"; font.pixelSize: 12; color: Theme.text }
            Diamond { visible: !route.board.currentMap; size: 6; color: Theme.gold; Layout.leftMargin: 8 }
            LabelText { visible: !route.board.currentMap; text: "预计路线"; font.pixelSize: 12; color: Theme.text }
            Item { Layout.fillWidth: true }
            LabelText {
                visible: route.board.currentMap && route.board.game.power != null
                text: "队伍战力  " + Theme.number(route.board.game.power)
                color: Theme.cream; font.pixelSize: 12
            }
            LabelText {
                visible: route.active
                text: route.board.chart.plan?.length ? "下一间  " + Theme.room(route.board.chart.nodes.find(n => n.id === route.board.chart.plan[0])?.kind)
                                                     : "本段路线"
                color: Theme.gold; font.pixelSize: 12
            }
        }
    }
    Component { id: previewView; LivePanel { page: route.page } }
    Component { id: graphView; RoomGraph { chart: route.board.chart; live: route.active } }
    Component {
        id: planView
        FloorPlan {
            page: route.page
            start: route.board.known ? route.board.floor : route.page.startFloor
            target: route.target
        }
    }
    Component {
        id: unavailable
        LabelText {
            text: "本次运行没有读到房间和道路"
            horizontalAlignment: Text.AlignHCenter; color: Theme.cream
        }
    }
}
