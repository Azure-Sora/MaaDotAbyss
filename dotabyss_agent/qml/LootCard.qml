pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

Panel {
    id: card
    required property var board
    readonly property var stats: board.stats
    readonly property var report: board.report
    readonly property var loot: report.loot || []
    readonly property var purchases: loot.filter(v => v.source === "purchase")
    readonly property int picked: loot.reduce((n, item) => n + (item.count || 0), 0)
    readonly property int returned: Object.values(report.returned || ({})).reduce((n, count) => n + count, 0)
    readonly property bool small: board.small
    readonly property bool known: board.showRecord && !!stats.colors && !!board.record.view
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: card.small ? 11 : 14
        anchors.rightMargin: 34
        spacing: 3
        RowLayout {
            Layout.fillWidth: true
            spacing: 7
            Relic { name: "claim_idle_reward"; size: card.small ? 22 : 25 }
            LabelText {
                Layout.fillWidth: true
                text: card.board.page.old ? "战利品" : "代码与结算"; color: Theme.strong
                font.pixelSize: card.small ? 14 : 15; font.weight: Font.DemiBold
            }
            AppButton {
                objectName: "loot-open"
                text: "明细"; small: true; kind: "link"; glyph: "right"; trailing: true
                implicitHeight: 25
                enabled: card.known
                Layout.rightMargin: -5
                onClicked: sheet.open()
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 3
            LabelText {
                text: card.report.returned ? "带回 " + card.returned + " 格"
                    : "掉落 " + (card.known ? card.picked : "—") + " 格"
                color: Theme.text; font.pixelSize: 12
            }
            Item { Layout.fillWidth: true }
            LabelText {
                text: "购买 " + (card.known ? card.purchases.length : "—")
                color: Theme.text; font.pixelSize: 12
            }
            Item { Layout.fillWidth: true }
            LabelText {
                text: "寄送 " + (card.known ? card.report.sent || 0 : "—")
                color: Theme.text; font.pixelSize: 12
            }
        }
        Rectangle { color: Theme.subtle; implicitHeight: 1; Layout.fillWidth: true }
        RowLayout {
            Layout.fillWidth: true
            LabelText { text: "持码"; color: Theme.muted; font.pixelSize: 12 }
            LabelText {
                Layout.fillWidth: true
                text: (card.stats.slots ?? "—") + " / " + (card.stats.cap ?? card.board.page.cfg.carry_cap)
                color: Theme.text; font.pixelSize: 12
            }
            LabelText {
                font.pixelSize: 12; color: Theme.muted
                text: card.board.page.old ? "数量" : "总等级"
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 2
            Repeater {
                model: Theme.codes
                RowLayout {
                    required property var modelData
                    required property int index
                    Layout.preferredWidth: index < 3 ? 1 : implicitWidth
                    Layout.fillWidth: index < 3
                    spacing: 6
                    CodeGem { tint: parent.modelData.tint }
                    LabelText {
                        text: (card.small ? "" : parent.modelData.name + " ") + ((card.stats.colors || ({}))[parent.modelData.id] ?? "—")
                        color: Theme.strong; font.pixelSize: 13
                    }
                    Item { Layout.fillWidth: true; visible: parent.index < 3 }
                }
            }
        }
    }
    LootSheet { id: sheet; content: card }
}
