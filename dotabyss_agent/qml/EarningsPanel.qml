pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ScrollView {
    id: stats
    required property var app
    readonly property var choices: app.earnedRoutes
    property int revision: 0
    readonly property var data: {
        const v = revision
        return app.earnings([0,7,30,90][period.currentIndex] || 0, Math.max(0,difficulty.currentIndex),
                            Math.max(0,target.currentIndex)*10, choices[route.currentIndex-1] || "")
    }
    Connections { target: stats.app; function onHistoryChanged() { stats.revision++ } }
    function fmt(n, suffix) { return n == null ? "—" : n + (suffix || "") }
    clip: true; contentWidth: availableWidth
    ColumnLayout {
        width: stats.availableWidth-14; spacing: 12
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            Picker { id: period; model: ["全部日期", "近 7 天", "近 30 天", "近 90 天"]; implicitWidth: 126; objectName: "earn-period" }
            Picker { id: difficulty; model: ["全部难度","难度 1","难度 2"]; implicitWidth: 123; objectName: "earn-difficulty" }
            Picker { id: target; model: ["全部目标","10 层","20 层","30 层"]; implicitWidth: 123; objectName: "earn-target" }
            Picker {
                id: route; model: ["全部选路方案"].concat(stats.choices)
                Layout.fillWidth: true; objectName: "earn-route"
                menuWidth: Math.max(width,320)
            }
        }
        LabelText { visible: !!text; text: stats.data.error || ""; color: Theme.red; Layout.fillWidth: true; wrapMode: Text.Wrap }
        RowLayout {
            Layout.fillWidth: true; spacing: 10
            Repeater {
                model: [["完整局",stats.data.whole],["通关率",stats.fmt(stats.data.rate,"%")],
                        ["场均红袋",stats.fmt(stats.data.red)],["场均金袋",stats.fmt(stats.data.gold)],
                        ["场均紫袋",stats.fmt(stats.data.purple)],["每小时袋数",stats.fmt(stats.data.hourly)]]
                Panel {
                    id: metric
                    required property var modelData
                    Layout.preferredWidth: 1; Layout.fillWidth: true; implicitHeight: 82
                    Column {
                        anchors.centerIn: parent; spacing: 5
                        LabelText { text: metric.modelData[0]; color: Theme.muted; font.pixelSize: 13; anchors.horizontalCenter: parent.horizontalCenter }
                        LabelText { text: metric.modelData[1] ?? "—"; color: metric.modelData[0] === "场均红袋" ? Theme.red : Theme.gold; font.pixelSize: 21; font.weight: Font.Bold; anchors.horizontalCenter: parent.horizontalCenter }
                    }
                }
            }
        }
        LabelText {
            text: "按刷新版从首层出发且已结算或战败的探索计算。统计获得的袋子，含战败前掉落。另有 " +
                  stats.data.partial + " 次接手或中断，仅计入下方房间明细。"
            Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 12; color: Theme.muted
        }
        component Cells: RowLayout {
            id: cells
            required property var values
            property bool heading: false
            property int first: 175
            Layout.fillWidth: true; Layout.preferredHeight: 30
            Repeater {
                model: cells.values
                OverflowText {
                    required property int index
                    required property var modelData
                    Layout.preferredWidth: index ? 64 : cells.first
                    Layout.fillWidth: index !== 0
                    Layout.minimumWidth: index ? 35 : cells.first
                    horizontalAlignment: index ? Text.AlignHCenter : Text.AlignLeft
                    color: cells.heading ? Theme.gold : index ? Theme.text : Theme.strong
                    text: modelData ?? "—"; font.pixelSize: 13
                }
            }
        }
        Panel {
            Layout.fillWidth: true; implicitHeight: compare.implicitHeight + 26
            ColumnLayout {
                id: compare; anchors.fill: parent; anchors.margins: 13; spacing: 3
                LabelText { text: "方案对比"; font.weight: Font.DemiBold; color: Theme.strong }
                Cells { heading: true; values: ["难度 / 目标 / 方案","完整局","通关率","场均红","场均金","场均紫","袋 / 时"] }
                Repeater {
                    model: stats.data.comparisons || []
                    Cells {
                        required property var modelData
                        readonly property var r: modelData
                        values: ["难 " + r.difficulty + "  /  " + r.target + "F  /  " + r.route,r.whole,stats.fmt(r.rate,"%"),
                                 stats.fmt(r.red),stats.fmt(r.gold),stats.fmt(r.purple),stats.fmt(r.hourly)]
                    }
                }
                LabelText {
                    visible: !stats.data.comparisons?.length; Layout.fillWidth: true
                    text: "没有匹配的探索记录。旧版本缺少逐房统计，从新版首次探索开始记录。"
                    wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 13
                }
            }
        }
        Panel {
            Layout.fillWidth: true; implicitHeight: roomTable.implicitHeight + 26
            ColumnLayout {
                id: roomTable; anchors.fill: parent; anchors.margins: 13; spacing: 3
                LabelText { text: "房间明细   ·   净币为余额变化，战斗时长按场均秒数统计"; font.weight: Font.DemiBold; color: Theme.strong }
                Cells { heading: true; first: 77; values: ["房间","次数","红","金","紫","普通","未知","道具","净币","袋 / 次","战斗秒"] }
                Repeater {
                    model: stats.data.sources || []
                    Cells {
                        required property var modelData
                        first: 77
                        readonly property var r: modelData
                        values: [Theme.room(r.kind),r.visits,r.items["红"]||0,r.items["金"]||0,r.items["紫"]||0,r.items["普通"]||0,
                                 r.items["未知"]||0,r.items["道具"]||0,r.coins,stats.fmt(r.average),stats.fmt(r.seconds)]
                    }
                }
            }
        }
    }
}
