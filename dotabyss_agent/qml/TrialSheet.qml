pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

Sheet {
    id: sheet
    required property var host
    readonly property var specs: host.specs
    readonly property var plan: host.plan.builtin ? specs.templates[0] : host.plan
    readonly property var rooms: specs.scopes.slice(1)
    readonly property var phases: ["normal", "before", "shield"]
    property var data: ({mana: 10, lowest: 100, average: 100, fallen: 0, elapsed: 0, remaining: 180,
                         room: "battle", phase: "normal", costs: {}, members: {}})
    property var result: ({})
    property string last: ""
    objectName: "strategy-trial"
    width: 676
    title: "离线试算 · " + plan.name
    submitLabel: ""

    function crystal(slot) { return specs.crystals[plan.gems[slot]] }
    function update(next, operation) {
        data = next
        result = host.app.trialStrategy(plan.id, data, operation || "preview")
    }
    function change(key, value, position) {
        const next = host.clone(data)
        if (position) next[key][position] = value
        else next[key] = value
        update(next)
    }
    function reset() {
        const next = {mana: 10, lowest: 100, average: 100, fallen: 0, elapsed: 0, remaining: 180,
                      room: "battle", phase: "normal", costs: {}, members: {}}
        for (const s of specs.slots) {
            const gem = crystal(s.id)
            next.costs[s.id] = gem.cost
            next.members[s.id] = gem.members
        }
        last = ""
        update(next, "reset")
    }
    function show() { reset(); open() }
    function cast() {
        const action = host.app.trialStrategy(plan.id, data, "cast")
        if (!action.ready) return
        const next = host.clone(data)
        next.mana -= action.price
        next.costs[action.slot] = crystal(action.slot).cost
        last = "上次释放  " + crystal(action.slot).name
        update(next)
    }
    component NumberInput: ColumnLayout {
        id: cell
        required property string inputKey
        required property string label
        property int maximum: 100
        Layout.fillWidth: true; Layout.preferredWidth: 1
        LabelText { text: cell.label; color: Theme.muted; font.pixelSize: 12 }
        Stepper {
            objectName: "trial-" + cell.inputKey
            Layout.fillWidth: true; from: 0; to: cell.maximum
            value: sheet.data[cell.inputKey]
            onValueModified: sheet.change(cell.inputKey, value)
        }
    }

    RowLayout {
        Layout.fillWidth: true; spacing: 12
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            LabelText { text: "战斗范围"; color: Theme.muted; font.pixelSize: 12 }
            Picker {
                objectName: "trial-room"
                Layout.fillWidth: true; implicitWidth: 120
                model: sheet.rooms.map(r => r.name)
                currentIndex: sheet.rooms.findIndex(r => r.id === sheet.data.room)
                onActivated: function(i) { sheet.change("room", sheet.rooms[i].id) }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 1
            LabelText { text: "战斗阶段"; color: Theme.muted; font.pixelSize: 12 }
            Picker {
                objectName: "trial-phase"
                Layout.fillWidth: true; implicitWidth: 120
                model: ["常规", "首次开盾前", "紫盾中"]
                currentIndex: sheet.phases.indexOf(sheet.data.phase)
                onActivated: function(i) { sheet.change("phase", sheet.phases[i]) }
            }
        }
        NumberInput { inputKey: "remaining"; label: "剩余秒数"; maximum: 999 }
        NumberInput { inputKey: "mana"; label: "当前能量"; maximum: 10 }
    }
    RowLayout {
        Layout.fillWidth: true; spacing: 12
        NumberInput { inputKey: "lowest"; label: "最低血量 (%)" }
        NumberInput { inputKey: "average"; label: "平均血量 (%)" }
        NumberInput { inputKey: "fallen"; label: "倒下人数"; maximum: 10 }
        AppButton {
            objectName: "trial-tick"
            Layout.topMargin: 22; Layout.fillWidth: true; Layout.preferredWidth: 1
            small: true; glyph: "clock"; text: "推进 5 秒"
            onClicked: {
                const next = sheet.host.clone(sheet.data)
                next.elapsed += 5
                next.remaining = Math.max(0, next.remaining - 5)
                sheet.update(next)
            }
        }
    }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
    RowLayout {
        Layout.fillWidth: true; spacing: 14
        Repeater {
            model: sheet.specs.slots
            ColumnLayout {
                id: slotGroup
                required property var modelData
                readonly property string key: modelData.id
                readonly property var gem: sheet.crystal(key)
                Layout.fillWidth: true; Layout.preferredWidth: 1
                spacing: 6
                RowLayout {
                    spacing: 5
                    ChainGem { gemId: slotGroup.gem.id; size: 26 }
                    LabelText {
                        text: slotGroup.modelData.name + " · " + slotGroup.gem.name
                        color: Theme.slotColor(slotGroup.key); font.weight: Font.DemiBold
                    }
                }
                Repeater {
                    model: ["members", "costs"]
                    RowLayout {
                        id: stat
                        required property string modelData
                        readonly property bool price: modelData === "costs"
                        Layout.fillWidth: true
                        LabelText { text: stat.price ? "现价" : "人数"; font.pixelSize: 12; color: Theme.muted }
                        Stepper {
                            objectName: "trial-" + slotGroup.key + "-" + stat.modelData
                            Layout.fillWidth: true; from: 0; to: stat.price ? 10 : slotGroup.gem.members
                            value: sheet.data[stat.modelData][slotGroup.key] ?? 0
                            onValueModified: sheet.change(stat.modelData, value, slotGroup.key)
                        }
                    }
                }
            }
        }
    }

    Rectangle {
        Layout.fillWidth: true; implicitHeight: 76
        radius: 7; color: Theme.base; border.color: Theme.border
        RowLayout {
            anchors.fill: parent; anchors.margins: 14; spacing: 15
            ColumnLayout {
                Layout.fillWidth: true; spacing: 4
                LabelText {
                    objectName: "trial-title"
                    text: sheet.result.title || "等待"
                    font.weight: Font.DemiBold; font.pixelSize: 16
                    color: sheet.result.ready ? Theme.mint : Theme.gold
                }
                LabelText { objectName: "trial-detail"; text: sheet.result.detail || ""; font.pixelSize: 13 }
            }
            ColumnLayout {
                LabelText {
                    text: sheet.plan.rotation.length
                        ? "当前步骤  " + ((sheet.result.cursor ?? 0) + 1) + " / " + sheet.plan.rotation.length
                        : "只按优先级"
                    color: Theme.blue; font.pixelSize: 13
                }
                LabelText { text: sheet.last; visible: text.length > 0; color: Theme.muted; font.pixelSize: 12 }
            }
            AppButton {
                objectName: "trial-cast"
                text: "模拟释放"; enabled: !!sheet.result.ready; kind: "primary"
                onClicked: sheet.cast()
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true; spacing: 10
        LabelText {
            Layout.fillWidth: true; font.pixelSize: 12; color: Theme.muted; wrapMode: Text.Wrap
            text: "不操作游戏。模拟扣费并记录轮换和间隔，血量、人数与能量恢复需手动调整。"
        }
        AppButton { objectName: "trial-reset"; glyph: "reload"; small: true; text: "重置"; onClicked: sheet.reset() }
        AppButton { objectName: "trial-close"; small: true; text: "关闭"; onClicked: sheet.close() }
    }
}
