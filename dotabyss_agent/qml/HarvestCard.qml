pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

FoldCard {
    id: card
    required property var board
    app: board.page.app
    readonly property var report: board.report
    readonly property var entries: report.items || []
    readonly property var groups: ["红", "金", "紫", "普通", "未知", "道具"]
    readonly property int count: entries.reduce((n,i) => n+i.count,0)
    readonly property int sent: report.sent || 0
    readonly property int sentCount: entries.filter(i => i.sent).reduce((n,i) => n+i.count,0)
    property string filter: ""
    property bool grouped: false
    readonly property var filtered: {
        const recent = entries.filter(i => !filter || (i.tier || "道具") === filter)
                              .sort((a,b) => b.floor - a.floor)
        if (!grouped) return recent
        const rows = []
        for (const i of recent) {
            let row = rows.find(r => r.tier === i.tier && r.name === i.name && r.bag === i.bag)
            if (!row) {
                row = {tier: i.tier, name: i.name, bag: i.bag, count: 0, delivered: 0}
                rows.push(row)
            }
            row.count += i.count
            if (i.sent) row.delivered += i.count
        }
        const rank = i => groups.indexOf(i.tier || "道具")
        return rows.sort((a,b) => rank(a)-rank(b) || b.count-a.count)
    }
    readonly property var sources: ["battle","elite","boss","event","treasure","shop","unknown"]
    function source(key) { return key === "unknown" ? "来源未知" : Theme.room(key) }
    function total(tier, sourceKey) {
        return entries.reduce((n,i) => n+((i.tier || "道具") === tier && (!sourceKey || i.source===sourceKey) ? i.count : 0),0)
    }
    function show(tier) { filter = tier; grouped = false; details.open(); list.positionViewAtBeginning() }
    tag: "harvest"; label: "本局收获"; expandedHeight: lost ? 157 : 128
    readonly property bool lost: ["defeated","insurance"].includes(board.record.status)
    Panel {
        anchors.fill: parent
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 13; anchors.rightMargin: 34; spacing: 6
            RowLayout {
                Relic { name: "claim_idle_reward"; size: 25 }
                LabelText { text: "本局收获"; color: Theme.strong; font.weight: Font.DemiBold }
                OverflowText {
                    readonly property bool checked: !card.report.pendingSend && card.sentCount > 0
                    text: "已识别 " + card.count + " 件   ·   已寄送 " +
                          (checked ? card.sentCount + " 件（" + card.sent + " 格）" : card.sent + " 格") +
                          (checked && card.board.page.live ? "   ·   未寄送 " + (card.count-card.sentCount) + " 件" : "")
                    color: Theme.muted; font.pixelSize: 13; Layout.fillWidth: true
                }
                AppButton { text: "来源明细"; small: true; kind: "link"; glyph: "right"; trailing: true
                    objectName: "harvest-open"; onClicked: card.show("") }
            }
            LabelText {
                visible: card.lost; Layout.fillWidth: true; color: Theme.amber; font.pixelSize: 13
                text: "本局战败，以下为获得记录。未寄送的物品能否保留以游戏结算为准。"
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 9; Layout.rightMargin: -20
                Repeater {
                    model: card.groups
                    AbstractButton {
                        id: group
                        required property string modelData
                        objectName: "harvest-" + modelData
                        readonly property int count: card.total(modelData, "")
                        readonly property bool compact: width < 132
                        visible: modelData !== "未知" || count > 0
                        Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.preferredHeight: 58
                        text: (modelData==="道具" ? "其他道具" : modelData + "袋") + " × " + count
                        onClicked: card.show(modelData)
                        background: Rectangle { radius: 6; color: group.hovered ? Theme.hover : Theme.rail; border.color: group.visualFocus ? Theme.gold : Theme.border }
                        contentItem: RowLayout {
                            spacing: group.compact ? 2 : 5
                            BagIcon {
                                visible: group.modelData !== "道具"; tier: group.modelData
                                Layout.leftMargin: group.compact ? 3 : 5
                                implicitWidth: group.compact ? 29 : 44; implicitHeight: implicitWidth
                            }
                            Relic { visible: group.modelData==="道具"; name: "claim_idle_reward"; size: group.compact ? 24 : 30; Layout.leftMargin: group.compact ? 4 : 10 }
                            OverflowText {
                                text: group.compact ? group.modelData + (group.modelData === "道具" || (group.width < 115 && group.count > 99) ? "" : "袋") + " ×" + group.count : group.text
                                font.pixelSize: group.compact ? 12 : 13
                                color: group.count ? (group.modelData === "红" ? Theme.red : Theme.strong) : Theme.muted
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }
        }
    }
    Sheet {
        id: details
        title: "本局收获  ·  " + (card.filter ? (card.filter === "道具" ? "其他道具" : card.filter + "袋") : "全部")
        submitLabel: ""; width: Math.min(parent.width - 60,680)
        ColumnLayout {
            id: sourceRows
            readonly property int countVisible: card.sources.filter(k => card.entries.some(x => x.source===k)).length
            Layout.fillWidth: true; spacing: 6
            Repeater {
                model: ["header"].concat(card.sources)
                RowLayout {
                    id: line
                    required property string modelData
                    readonly property bool header: modelData==="header"
                    visible: header || card.entries.some(x => x.source===modelData)
                    Layout.fillWidth: true
                    LabelText { text: line.header ? "获得来源" : card.source(line.modelData); Layout.preferredWidth: 125; color: line.header ? Theme.gold : Theme.text }
                    Repeater {
                        model: card.groups
                        LabelText {
                            required property string modelData
                            text: line.header ? modelData : card.total(modelData,line.modelData)
                            color: line.header ? Theme.gold : Theme.strong; horizontalAlignment: Text.AlignHCenter
                            Layout.fillWidth: true; Layout.preferredWidth: 1
                        }
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
            Segment {
                objectName: "harvest-view"; items: ["逐层明细", "合并同类"]
                index: card.grouped ? 1 : 0; cellWidth: 90; cellHeight: 30
                onSelected: i => { card.grouped = !!i; list.positionViewAtBeginning() }
            }
        }
        ListView {
            id: list
            objectName: "harvest-list"
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(336, details.parent.height - 360 - 24*Math.max(0, sourceRows.countVisible - 4))
            model: card.filtered; clip: true; ScrollBar.vertical: ScrollBar {}
            LabelText { anchors.centerIn: parent; visible: !list.count; text: "暂未识别到相关物品"; color: Theme.muted }
            delegate: RowLayout {
                id: entry
                required property var modelData
                width: list.width-16; height: 42; spacing: 8
                LabelText {
                    visible: !card.grouped
                    text: entry.modelData.floor ? entry.modelData.floor+"F" : "—"
                    Layout.preferredWidth: 45; color: Theme.gold
                }
                LabelText {
                    text: card.grouped ? (entry.modelData.tier ? entry.modelData.tier + "袋" : "其他道具")
                                       : card.source(entry.modelData.source || "unknown")
                    Layout.preferredWidth: 95; color: Theme.muted
                }
                BagIcon { tier: entry.modelData.tier; visible: entry.modelData.bag; implicitWidth: 32; implicitHeight: 32 }
                OverflowText { Layout.fillWidth: true; text: entry.modelData.name + " × " + entry.modelData.count }
                LabelText {
                    text: entry.modelData.delivered ? "已寄送 " + entry.modelData.delivered + " 件"
                        : entry.modelData.sent ? "已寄送" : card.lost ? "未确认保留" : ""
                    color: entry.modelData.sent || entry.modelData.delivered ? Theme.mint : Theme.amber
                }
            }
        }
        LabelText { text: "只统计本次运行看到的奖励。寄送和归还不重复计入，未能核对的寄送只显示格数。"; font.pixelSize: 12; color: Theme.muted; wrapMode: Text.Wrap; Layout.fillWidth: true }
    }
}
