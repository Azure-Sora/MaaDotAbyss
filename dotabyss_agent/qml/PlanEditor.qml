pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: editor
    required property var host
    readonly property var specs: host.specs
    readonly property var plan: host.plan.builtin ? specs.templates[0] : host.plan
    readonly property bool small: host.small
    readonly property bool canEdit: !host.locked
    spacing: small ? 8 : 12

    function gem(slot) { return specs.crystals[plan.gems[slot]] }
    function caption(table, key) { return table.find(x => x.id === key)?.name || "" }
    function conditionSpec(kind) { return specs.conditions.find(c => c.id === kind) }
    function maximum(kind, crystal) {
        const max = conditionSpec(kind).maximum
        return typeof max === "string" ? crystal[max] : max
    }
    function describe(c) {
        const spec = conditionSpec(c.kind)
        const op = c.op === "le" ? " ≤" : c.op === "ge" ? " ≥" : ""
        return spec.name + op + (spec.unit ? " " + c.value + spec.unit : "")
    }
    function expression(groups) {
        return groups.map(group => {
            const text = group.map(c => describe(c)).join(" 且 ")
            return groups.length > 1 && group.length > 1 ? "（" + text + "）" : text
        }).join(" 或 ")
    }
    function terms(rule, full) {
        const bits = []
        if (rule.scope !== "all") bits.push(caption(specs.scopes, rule.scope))
        if (rule.groups.length) bits.push(expression(rule.groups))
        if (rule.members > 1 || !bits.length) bits.push("至少 " + rule.members + " 人")
        if (rule.mana) bits.push("能量 ≥ " + rule.mana)
        if (rule.cooldown) bits.push("间隔 " + rule.cooldown + " 秒")
        if (rule.limit) bits.push("每场 " + rule.limit + " 次")
        if (rule.reserve) bits.push("留能")
        if (rule.advance) bits.push(full ? "满足当前步骤时计入轮换" : "可计入轮换")
        return bits.join("  ·  ")
    }
    function move(group, index, offset) {
        const draft = host.clone(plan)
        const rows = draft[group]
        rows.splice(index + offset, 0, rows.splice(index, 1)[0])
        if (host.save(draft)) reveal(group, index + offset)
    }
    function reveal(group, index) {
        Qt.callLater(() => host.reveal((group === "rotation" ? steps : priorities).itemAt(index)))
    }
    function toggle(index) {
        const draft = host.clone(plan)
        draft.priority[index].enabled = !draft.priority[index].enabled
        host.save(draft)
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: editor.small ? 7 : 10
        Repeater {
            model: editor.specs.slots
            AbstractButton {
                id: card
                required property var modelData
                readonly property var crystal: editor.gem(modelData.id)
                readonly property color accent: Theme.slotColor(modelData.id)
                objectName: "gem-" + modelData.id
                text: modelData.name + " " + crystal.name
                Layout.fillWidth: true; Layout.preferredWidth: 1
                implicitHeight: editor.small ? 66 : 78
                horizontalPadding: editor.small ? 7 : 10
                hoverEnabled: true
                onClicked: if (editor.canEdit) gems.show(modelData.id)
                HoverHandler { cursorShape: editor.canEdit ? Qt.PointingHandCursor : Qt.ArrowCursor }
                Tip { visible: card.hovered; text: card.crystal.effect + (editor.canEdit ? "。点击选择其他水晶。" : "") }
                background: Rectangle {
                    radius: 7
                    border.color: card.hovered || card.visualFocus ? card.accent : Theme.wash(card.accent, 0.38)
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: Theme.wash(card.accent, card.hovered ? 0.22 : 0.14) }
                        GradientStop { position: 1; color: Theme.wash(card.accent, 0.03) }
                    }
                }
                contentItem: RowLayout {
                    spacing: editor.small ? 5 : 8
                    ChainGem { gemId: card.crystal.id; size: editor.small ? 39 : 49 }
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 4
                        RowLayout {
                            spacing: 6
                            LabelText { text: card.modelData.name; font.pixelSize: 12; color: card.accent }
                            LabelText { text: card.crystal.name; font.pixelSize: 15; font.weight: Font.Bold; color: Theme.strong }
                        }
                        LabelText {
                            text: card.crystal.cost + " 费  ·  最多 " + card.crystal.members + " 人"
                            color: Theme.text; font.pixelSize: 12
                        }
                    }
                    Glyph { visible: editor.canEdit; name: "down"; size: 14; color: card.accent }
                }
            }
        }
    }

    component Section: RowLayout {
        id: section
        required property string group
        readonly property bool loop: group === "rotation"
        readonly property int count: editor.plan[group].length
        Layout.fillWidth: true
        spacing: 8
        Diamond { size: 5; color: section.loop ? Theme.blue : Theme.gold; Layout.leftMargin: 2 }
        LabelText {
            text: section.loop ? "固定轮换" : "优先规则"
            color: Theme.strong; font.pixelSize: 15; font.weight: Font.DemiBold
        }
        LabelText {
            Layout.fillWidth: true; font.pixelSize: 12; color: Theme.muted
            text: section.loop ? "没有优先动作时，按顺序循环" : "从上到下判断，命中后先释放"
        }
        AppButton {
            objectName: "add-" + section.group
            enabled: editor.canEdit && section.count < editor.specs.limit
            text: section.loop ? "添加步骤" : "添加规则"
            glyph: "plus"; small: true; kind: "link"
            onClicked: rules.show(section.group, -1)
        }
    }
    Section { group: "priority" }
    LabelText {
        visible: !editor.plan.priority.length
        Layout.fillWidth: true; Layout.bottomMargin: 6
        text: "未设置优先规则，将直接执行轮换。"
        color: Theme.muted; font.pixelSize: 13
    }

    ColumnLayout {
        Layout.fillWidth: true; spacing: 6
        visible: editor.plan.priority.length > 0
        Repeater {
            id: priorities
            model: editor.plan.priority
            Rectangle {
                id: row
                required property int index
                required property var modelData
                readonly property color accent: Theme.slotColor(modelData.slot)
                Layout.fillWidth: true
                implicitHeight: Math.max(editor.small ? 48 : 54, summary.implicitHeight + 32)
                radius: 6
                color: edit.hovered ? Theme.hover : "#202b42"
                border.color: edit.visualFocus ? Theme.gold : Theme.subtle
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 8; anchors.rightMargin: 5; spacing: 4
                    AbstractButton {
                        id: enabledCheck
                        objectName: "enabled-rule-" + row.index
                        enabled: editor.canEdit
                        Accessible.name: row.modelData.enabled ? "停用规则" : "启用规则"
                        implicitWidth: 29; implicitHeight: 34
                        hoverEnabled: true
                        onClicked: editor.toggle(row.index)
                        contentItem: Item {
                            CheckMark {
                                anchors.centerIn: parent; selected: row.modelData.enabled
                                highlight: enabledCheck.hovered || enabledCheck.visualFocus
                            }
                        }
                    }
                    AbstractButton {
                        id: edit
                        objectName: "edit-rule-" + row.index
                        Layout.fillWidth: true; Layout.fillHeight: true
                        opacity: row.modelData.enabled ? 1 : 0.5
                        hoverEnabled: true
                        readonly property string label: editor.gem(row.modelData.slot).name
                        text: label + " · " + editor.terms(row.modelData, true)
                        onClicked: if (editor.canEdit) rules.show("priority", row.index)
                        Tip { visible: edit.hovered; text: edit.text }
                        HoverHandler { cursorShape: editor.canEdit ? Qt.PointingHandCursor : Qt.ArrowCursor }
                        contentItem: RowLayout {
                            spacing: 10
                            LabelText {
                                text: String(row.index + 1).padStart(2, "0"); font.pixelSize: 12
                                font.family: "Consolas"; color: Theme.muted
                            }
                            ChainGem { gemId: editor.gem(row.modelData.slot).id; size: editor.small ? 28 : 34 }
                            ColumnLayout {
                                Layout.fillWidth: true; spacing: 2
                                LabelText {
                                    text: editor.caption(editor.specs.slots, row.modelData.slot) + " · " + edit.label
                                        + (row.modelData.enabled ? "" : "  已停用")
                                    color: row.accent; font.pixelSize: 13; font.weight: Font.DemiBold
                                }
                                LabelText {
                                    id: summary
                                    objectName: "rule-summary-" + row.index
                                    Layout.fillWidth: true
                                    text: editor.terms(row.modelData, false)
                                    wrapMode: Text.Wrap
                                    maximumLineCount: 3
                                    color: Theme.text; font.pixelSize: 12
                                }
                            }
                            Glyph { visible: editor.canEdit; name: "edit"; color: edit.hovered ? Theme.gold : Theme.muted; size: 15 }
                        }
                    }
                    AppButton {
                        objectName: "up-rule-" + row.index
                        enabled: editor.canEdit && row.index > 0
                        glyph: "up"; kind: "quiet"; small: true; Accessible.name: "提高优先级"; hint: "上移规则"
                        onClicked: editor.move("priority", row.index, -1)
                    }
                    AppButton {
                        objectName: "down-rule-" + row.index
                        enabled: editor.canEdit && row.index < editor.plan.priority.length - 1
                        glyph: "down"; kind: "quiet"; small: true; Accessible.name: "降低优先级"; hint: "下移规则"
                        onClicked: editor.move("priority", row.index, 1)
                    }
                }
            }
        }
    }
    Section { group: "rotation" }
    LabelText {
        visible: !editor.plan.rotation.length
        Layout.fillWidth: true; text: "未设置轮换，只执行优先规则。"
        color: Theme.muted; font.pixelSize: 13
    }
    Flow {
        id: sequence
        Layout.fillWidth: true
        Layout.preferredHeight: implicitHeight
        visible: editor.plan.rotation.length > 0
        spacing: 6
        readonly property int columns: Math.min(5, Math.max(3, Math.floor((width + spacing) / 163)))
        Repeater {
            id: steps
            model: editor.plan.rotation
            Row {
                id: step
                required property var modelData
                required property int index
                readonly property var crystal: editor.gem(modelData.slot)
                readonly property color accent: Theme.slotColor(modelData.slot)
                height: editor.small ? 55 : 62
                width: Math.floor((sequence.width + sequence.spacing) / sequence.columns) - sequence.spacing
                spacing: 5
                AbstractButton {
                    id: stepButton
                    objectName: "edit-step-" + step.index
                    width: step.width - 21; height: parent.height
                    horizontalPadding: 9
                    hoverEnabled: true
                    text: "第 " + (step.index + 1) + " 步 · " + step.crystal.name
                    onClicked: if (editor.canEdit) rules.show("rotation", step.index)
                    Tip { visible: stepButton.hovered; text: stepButton.text + " · " + editor.terms(step.modelData, true) }
                    HoverHandler { cursorShape: editor.canEdit ? Qt.PointingHandCursor : Qt.ArrowCursor }
                    background: Rectangle {
                        radius: 7
                        color: Theme.wash(step.accent, stepButton.hovered ? 0.19 : 0.08)
                        border.color: stepButton.hovered || stepButton.visualFocus ? step.accent : Theme.wash(step.accent, 0.39)
                    }
                    contentItem: ColumnLayout {
                        spacing: 3
                        RowLayout {
                            spacing: 7
                            LabelText {
                                text: String(step.index + 1).padStart(2, "0")
                                color: step.accent; font.family: "Consolas"; font.pixelSize: 12
                            }
                            ChainGem { gemId: step.crystal.id; size: 22 }
                            LabelText {
                                text: step.crystal.name; font.pixelSize: 14; color: Theme.strong; font.weight: Font.DemiBold
                                Layout.fillWidth: true
                            }
                            Glyph { name: "edit"; size: 13; color: step.accent; visible: editor.canEdit }
                        }
                        LabelText {
                            Layout.fillWidth: true; color: Theme.text; font.pixelSize: 12
                            text: step.modelData.members + " 人起  ·  " + (step.modelData.mana
                                ? "能量 ≥ " + step.modelData.mana : "够费即放")
                        }
                    }
                }
                Glyph {
                    anchors.verticalCenter: parent.verticalCenter
                    name: step.index + 1 === editor.plan.rotation.length ? "reload" : "right"
                    color: Theme.muted; size: 16
                }
            }
        }
    }
    LabelText {
        visible: editor.plan.rotation.length > 0
        Layout.fillWidth: true
        color: Theme.muted; font.pixelSize: 12; wrapMode: Text.Wrap
        text: "每场从第 1 步开始。插入优先技能后接续当前步骤，人数或能量不足时等待。"
    }

    CrystalSheet { id: gems; owner: editor }
    RuleSheet { id: rules; owner: editor }
}
