pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

Panel {
    id: card
    required property var board
    readonly property bool small: board.small
    readonly property var battle: board.report.battle || ({})
    readonly property bool active: !!battle.active && board.page.live
    readonly property bool known: battle.casts != null
    readonly property string choice: board.showRecord ? board.record.strategy || "" : board.page.cfg.battle_strategy
    readonly property bool custom: !!battle.custom || choice.startsWith("plan_")
    readonly property string planName: battle.strategyLabel || (board.showRecord && board.record.strategyLabel)
        || board.page.app.strategies.find(s => s.id === choice)?.name || "策略缺失"
    readonly property bool auto: known && battle.auto != null ? battle.auto :
        (board.showRecord ? board.record.strategy : board.page.cfg.battle_strategy) === "auto"
    readonly property string status: {
        if (!active) return known ? "最近一战" : board.past ? "无战况" : "待战"
        if (battle.shield) return "紫盾中"
        if (battle.planStatus) return battle.planStatus
        if (battle.freeFront) return "免费前排"
        if (!auto && battle.lowHp) return "抬血优先"
        if (battle.reviving) return "准备复活"
        if (battle.preview) return "连锁预览"
        if (battle.hold) return "蓄能至 " + battle.hold + " 点"
        return "战斗中"
    }
    readonly property color accent: !active ? Theme.muted : battle.shield ? Theme.lilac
        : !auto && battle.lowHp ? Theme.red : battle.hold ? Theme.lilac : Theme.mint
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: card.small ? 11 : 14
        anchors.rightMargin: 34
        spacing: 4
        RowLayout {
            Layout.fillWidth: true
            spacing: 7
            Relic { name: "adventure_intercept"; size: card.small ? 22 : 25 }
            LabelText {
                Layout.fillWidth: true
                font.pixelSize: card.small ? 14 : 15; font.weight: Font.DemiBold
                text: "战斗状态"; color: Theme.strong
            }
            LabelText {
                objectName: "battle-status"
                font.pixelSize: 12; color: card.accent; text: card.status
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 5
            Relic { name: card.auto ? "adventure_intercept" : "collapse"; size: 17; visible: !card.auto }
            LabelText {
                Layout.fillWidth: true
                text: card.custom ? card.planName : card.auto ? "自动战斗" : "崩坏连打"
                color: card.auto ? Theme.blue : Theme.lilac; font.pixelSize: 13
            }
            LabelText {
                objectName: "mana-value"
                text: "能量  " + (card.battle.mana ?? "—") + " / 10"
                font.pixelSize: 12; color: Theme.text
            }
        }
        Row {
            id: mana
            Layout.fillWidth: true
            Layout.preferredHeight: card.small ? 8 : 10
            spacing: 3
            Repeater {
                model: 10
                Rectangle {
                    required property int index
                    readonly property bool lit: index < (card.battle.mana ?? 0)
                    height: mana.height
                    width: (mana.width - mana.spacing * 9) / 10
                    color: lit ? Theme.lilac : "#11182c"
                    border.color: lit ? "#ecdbff" : "#414e6c"
                    radius: 2
                    Behavior on color { ColorAnimation { duration: 130 } }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 4
            visible: !card.custom
            LabelText {
                color: Theme.text; font.pixelSize: 12
                text: "后排  " + (card.battle.members ?? "—") + " 人"
            }
            Item { Layout.fillWidth: true }
            LabelText {
                objectName: "front-casts"
                visible: (card.battle.frontCasts ?? 0) > 0
                color: Theme.mint; font.pixelSize: 12
                text: "前排 " + (card.battle.frontCasts ?? 0) + " 次"
            }
            Item { Layout.fillWidth: true }
            LabelText {
                color: Theme.text; font.pixelSize: 12
                text: card.auto && card.battle.remaining != null ? "剩余  " + Theme.elapsed(card.battle.remaining)
                    : "崩坏  " + (card.battle.casts ?? "—") + " 次"
            }
        }
        RowLayout {
            visible: card.custom
            Layout.fillWidth: true
            spacing: 3
            Repeater {
                model: ["assist", "back", "front"]
                LabelText {
                    required property string modelData
                    required property int index
                    objectName: "casts-" + modelData
                    Layout.fillWidth: true
                    horizontalAlignment: index === 0 ? Text.AlignLeft : index === 1 ? Text.AlignHCenter : Text.AlignRight
                    text: ["支援", "后排", "前排"][index] + " " + (card.battle.slotCasts?.[modelData] ?? 0) + " 次"
                    font.pixelSize: 12; color: Theme.slotColor(modelData)
                }
            }
        }
    }
}
