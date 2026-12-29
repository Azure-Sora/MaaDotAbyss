pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Sheet {
    id: sheet
    required property var owner
    readonly property var specs: owner.specs
    property string group: "priority"
    property int editing: -1
    readonly property bool step: group === "rotation"
    readonly property var rows: owner.plan[group]
    readonly property string slotId: specs.slots[Math.max(0, slotPicker.currentIndex)].id
    readonly property var crystal: owner.gem(slotId)
    objectName: "edit-action"
    title: (editing < 0 ? "添加" : "编辑") + (step ? "轮换步骤" : "优先规则")
    width: step ? 534 : 858
    canSubmit: owner.canEdit

    function show(type, i) {
        group = type
        editing = i
        const r = i >= 0 ? rows[i] : { slot: "back", members: 1, mana: 0, scope: "all",
            groups: [], cooldown: 0, limit: 0, reserve: false, advance: false, enabled: true }
        slotPicker.currentIndex = specs.slots.findIndex(s => s.id === r.slot)
        scopePicker.currentIndex = specs.scopes.findIndex(s => s.id === r.scope)
        members.value = r.members
        mana.value = r.mana
        cooldown.value = r.cooldown
        limit.value = r.limit
        reserve.checked = r.reserve
        advance.checked = r.advance
        order.value = i >= 0 ? i + 1 : rows.length + 1
        conditions.load(r.groups)
        open()
    }
    function save(deleting) {
        const draft = owner.host.clone(owner.plan)
        const data = draft[group]
        const previous = editing < 0 ? null : data.splice(editing, 1)[0]
        if (!deleting) {
            const rule = {slot: slotId, members: members.value, mana: mana.value}
            if (!step) Object.assign(rule, {
                scope: specs.scopes[scopePicker.currentIndex].id, groups: conditions.groups,
                cooldown: cooldown.value, limit: limit.value,
                reserve: reserve.checked, advance: advance.checked, enabled: previous?.enabled ?? true
            })
            data.splice(order.value - 1, 0, rule)
        }
        const index = order.value - 1
        if (owner.host.save(draft)) {
            close()
            if (!deleting) owner.reveal(group, index)
        }
    }
    onSubmitted: save(false)
    component Caption: LabelText {
        color: Theme.muted; font.pixelSize: 12
    }
    component Flag: AbstractButton {
        id: box
        implicitHeight: 30
        implicitWidth: label.implicitWidth + 31
        checkable: true; hoverEnabled: true
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        contentItem: RowLayout {
            spacing: 7
            CheckMark { selected: box.checked; highlight: box.hovered || box.visualFocus }
            LabelText { id: label; text: box.text; font.pixelSize: 13; color: box.checked ? Theme.gold : Theme.text }
        }
    }
    RowLayout {
        Layout.fillWidth: true; spacing: 17
        ColumnLayout {
            Layout.preferredWidth: sheet.step ? 480 : 275
            Layout.fillWidth: sheet.step
            Layout.alignment: Qt.AlignTop
            spacing: 12
            RowLayout {
                Layout.fillWidth: true; spacing: 9
                ChainGem { gemId: sheet.crystal.id; size: 45 }
                Picker {
                    id: slotPicker; objectName: "rule-slot"
                    Layout.fillWidth: true
                    model: sheet.specs.slots.map(s => s.name + " · " + sheet.owner.gem(s.id).name
                                                   + "  (" + sheet.owner.gem(s.id).cost + " 费)")
                    onActivated: conditions.adjust()
                }
            }
            GridLayout {
                Layout.fillWidth: true
                columns: sheet.step ? 3 : 2; rowSpacing: 12; columnSpacing: 11
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    visible: !sheet.step
                    Caption { text: "战斗范围" }
                    Picker {
                        id: scopePicker; objectName: "rule-scope"
                        Layout.fillWidth: true
                        model: sheet.specs.scopes.map(s => s.name)
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    Caption { text: sheet.step ? "轮换顺序" : "优先级  ·  1 最高" }
                    Stepper {
                        id: order; objectName: "rule-order"
                        Layout.fillWidth: true; from: 1
                        to: Math.max(1, sheet.rows.length + (sheet.editing < 0 ? 1 : 0))
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    Caption { text: "至少参与人数" }
                    Stepper {
                        id: members; objectName: "rule-members"
                        Layout.fillWidth: true
                        from: 1; to: sheet.crystal.members
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 1
                    Caption { text: "最低能量" }
                    Stepper { id: mana; objectName: "rule-mana"; Layout.fillWidth: true; from: 0; to: 10 }
                }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 1; visible: !sheet.step
                    Caption { text: "最小间隔 (秒)" }
                    Stepper { id: cooldown; objectName: "rule-cooldown"; Layout.fillWidth: true; from: 0; to: 999 }
                }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 1; visible: !sheet.step
                    Caption { text: "单场次数" }
                    Stepper { id: limit; objectName: "rule-limit"; Layout.fillWidth: true; from: 0; to: 99 }
                }
            }
            Caption {
                Layout.fillWidth: true; wrapMode: Text.Wrap
                text: sheet.step ? "同一水晶可重复添加。最低能量为 0 时，够费即放。"
                     : "最低能量设为 0 时，够费即放。\n间隔和次数设为 0 时不限。"
            }
        }
        ConditionEditor {
            id: conditions; owner: sheet.owner; crystal: sheet.crystal
            minMembers: members.value; minMana: mana.value
            visible: !sheet.step
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.preferredHeight: Math.min(388, Math.max(334, sheet.owner.host.shell.height - 255))
        }
    }
    RowLayout {
        Layout.fillWidth: true; visible: !sheet.step || sheet.editing >= 0; spacing: 14
        Flag {
            id: reserve; objectName: "rule-reserve"; visible: !sheet.step
            text: "能量不足时留能"
            Tip { visible: reserve.hovered; text: "触发条件和人数满足时，暂停后续动作，直到攒够最低能量和费用。" }
        }
        Flag {
            id: advance; objectName: "rule-advance"; visible: !sheet.step
            text: "满足当前步骤时计入轮换"
            Tip { visible: advance.hovered; text: "插入动作的水晶、人数和能量也符合当前步骤时，轮换前进一格。" }
        }
        Item { Layout.fillWidth: true }
        AppButton {
            visible: sheet.editing >= 0
            objectName: "remove-action"; small: true; kind: "quiet"; tint: Theme.red
            text: sheet.step ? "删除步骤" : "删除规则"; glyph: "trash"
            onClicked: sheet.save(true)
        }
    }
}
