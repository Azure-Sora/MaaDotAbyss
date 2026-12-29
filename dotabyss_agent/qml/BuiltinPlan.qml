pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: builtin
    required property var host
    readonly property bool autoMode: host.plan.id === "auto"
    spacing: host.small ? 9 : 14
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: builtin.host.small ? 76 : 88
        radius: 7
        color: Theme.wash(builtin.autoMode ? Theme.blue : Theme.lilac, 0.09)
        border.color: Theme.wash(builtin.autoMode ? Theme.blue : Theme.lilac, 0.28)
        RowLayout {
            anchors.fill: parent; anchors.margins: 12; spacing: 14
            Relic { visible: builtin.autoMode; name: "adventure_intercept"; size: 48 }
            ChainGem { visible: !builtin.autoMode; gemId: "collapse"; size: 52 }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 5
                LabelText {
                    text: builtin.autoMode ? "交给游戏自动释放" : "后排主攻 · 崩坏"
                    color: builtin.autoMode ? Theme.blue : Theme.lilac
                    font.pixelSize: 16; font.weight: Font.DemiBold
                }
                LabelText {
                    Layout.fillWidth: true
                    text: builtin.autoMode ? "进场开启 AUTO，沿用游戏内的水晶与触发时机。"
                        : "关闭 AUTO，后排至少 3 人时释放，满 10 点持续 2 秒可用 2 人。"
                    font.pixelSize: 13; wrapMode: Text.Wrap
                }
            }
        }
    }
    Repeater {
        model: builtin.autoMode ? [] : [
            ["elite", "首领紫盾", "刷新版首领战首次崩坏后，开盾前最多攒到 6 点能量。"],
            ["heal", "低血量", "存活队员最低血量 ≤ 50% 或平均 ≤ 70% 时，优先释放崩坏。"],
            ["fallen", "支援复活", "刷新版普通房有减员且血线安全时，为复活预留 6 点。"],
            ["gem", "免费前排", "前排消耗为 0 时择机插入，同一次减免只用一次。"]
        ]
        RowLayout {
            required property var modelData
            Layout.fillWidth: true
            Layout.leftMargin: 4; Layout.rightMargin: 4
            Layout.preferredHeight: builtin.host.small ? 33 : 41
            spacing: 9
            Relic { name: parent.modelData[0]; size: 25 }
            LabelText {
                Layout.preferredWidth: 62
                text: parent.modelData[1]; color: Theme.strong
                font.pixelSize: 13; font.weight: Font.DemiBold
            }
            LabelText {
                Layout.fillWidth: true
                text: parent.modelData[2]; wrapMode: Text.Wrap
                font.pixelSize: 13; color: Theme.text
            }
        }
    }
    Rectangle { implicitHeight: 1; color: Theme.subtle; Layout.fillWidth: true }
    RowLayout {
        Layout.fillWidth: true; spacing: 12
        LabelText {
            text: "自定义策略可以指定水晶、设置降费条件和编排固定轮换。"
            Layout.fillWidth: true; font.pixelSize: 13; color: Theme.muted; wrapMode: Text.Wrap
        }
        AppButton {
            glyph: "right"; trailing: true; small: true; kind: "link"
            text: "从模板开始"
            enabled: !builtin.host.app.strategyError
            onClicked: builtin.host.create()
        }
    }
}
