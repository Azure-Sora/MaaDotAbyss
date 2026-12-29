pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Sheet {
    id: sheet
    required property var owner
    property string position: "back"
    property string chosen: "collapse"
    readonly property var crystal: owner.specs.crystals[chosen]
    readonly property var affected: {
        const warnings = []
        for (const group of ["priority", "rotation"]) {
            owner.plan[group].forEach((r, i) => {
                if (r.slot === position && (r.members > crystal.members ||
                    r.groups.some(g => g.some(c => c.value > owner.maximum(c.kind, crystal)))))
                    warnings.push((group === "priority" ? "规则 " : "步骤 ") + (i + 1))
            })
        }
        return warnings
    }
    objectName: "choose-gem"
    title: "选择" + owner.caption(owner.specs.slots, position) + "水晶"
    width: 490
    canSubmit: owner.canEdit
    function show(slot) {
        position = slot
        chosen = owner.plan.gems[slot]
        open()
    }

    Repeater {
        model: sheet.owner.specs.order.filter(key => sheet.owner.specs.crystals[key].slot === sheet.position)
        AbstractButton {
            id: choice
            required property string modelData
            readonly property var gem: sheet.owner.specs.crystals[modelData]
            readonly property bool current: modelData === sheet.chosen
            objectName: "choose-" + modelData
            text: gem.name
            Layout.fillWidth: true
            implicitHeight: 62
            horizontalPadding: 13
            hoverEnabled: true
            onClicked: sheet.chosen = modelData
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            background: Rectangle {
                radius: 6
                color: choice.current ? "#353349" : choice.hovered ? Theme.hover : Theme.base
                border.color: choice.current || choice.visualFocus ? Theme.gold : Theme.subtle
            }
            contentItem: RowLayout {
                spacing: 10
                ChainGem { objectName: "crystal-icon-" + choice.modelData; gemId: choice.gem.id; size: 46 }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 4
                    RowLayout {
                        spacing: 12
                        Layout.alignment: Qt.AlignLeft
                        LabelText { text: choice.gem.name; font.weight: Font.Bold; color: Theme.strong }
                        LabelText { text: choice.gem.cost + " 费 · 最多 " + choice.gem.members + " 人"; color: Theme.text; font.pixelSize: 12 }
                    }
                    LabelText { Layout.fillWidth: true; text: choice.gem.effect; color: Theme.muted; font.pixelSize: 13 }
                }
                Glyph { name: "check"; color: Theme.gold; visible: choice.current; size: 18 }
            }
        }
    }
    LabelText {
        Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 13
        color: sheet.affected.length ? Theme.amber : Theme.muted
        text: sheet.affected.length
            ? "保存后，" + sheet.affected.slice(0, 3).join("、") + (sheet.affected.length > 3 ? "等 " + sheet.affected.length + " 项" : "")
              + "中超出上限的人数或费用将调到新上限。"
            : "同位置的所有规则和步骤都会使用这颗水晶，请在游戏编队中自行装备。"
    }
    onSubmitted: {
        const draft = owner.host.clone(owner.plan)
        draft.gems[position] = chosen
        for (const rule of draft.priority.concat(draft.rotation)) {
            if (rule.slot !== position) continue
            rule.members = Math.min(rule.members, crystal.members)
            for (const group of rule.groups)
                for (const c of group) c.value = Math.min(c.value, owner.maximum(c.kind, crystal))
        }
        if (owner.host.save(draft)) close()
    }
}
