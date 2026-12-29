pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: editor
    required property var owner
    required property var crystal
    required property int minMembers
    required property int minMana
    readonly property var types: owner.specs.conditions
    readonly property bool full: rows.length >= owner.specs.conditionLimit
    // 编辑时行首的“或”开启下一组，保存时明确分组，执行端无需猜测优先级。
    property var rows: []
    readonly property var groups: {
        const result = []
        for (const row of rows) {
            if (!result.length || row.alternative) result.push([])
            result[result.length - 1].push({kind: row.kind, value: row.value, op: row.op})
        }
        return result
    }
    readonly property string warning: {
        for (let i = 0; i < groups.length; i++) {
            const low = { members: minMembers, mana: minMana }
            const high = {}
            const group = groups[i]
            const prefix = groups.length === 1 ? "" : "第 " + (i + 1) + " 组中，"
            if (group.some(c => c.kind === "shield") && group.some(c => c.kind === "before"))
                return prefix + "两种紫盾阶段不会同时出现，可用「或」分开。"
            for (const c of group) {
                if (!c.op) continue
                const key = c.kind
                if (c.op === "ge") low[key] = Math.max(low[key] ?? 0, c.value)
                else high[key] = Math.min(high[key] ?? Infinity, c.value)
                if (low[key] > high[key]) return prefix + owner.conditionSpec(key).name + "的下限高于上限。"
            }
            if (low.lowest > high.average) return prefix + "最低血量不能高于平均血量。"
        }
        return ""
    }
    color: Theme.base
    border.color: Theme.border
    radius: 7

    function load(groups) {
        const next = []
        for (const group of groups)
            group.forEach((c, i) => next.push(Object.assign({}, c, {alternative: i === 0 && next.length > 0})))
        rows = next
        scroll.contentY = 0
    }
    function defaults(spec) {
        return {kind: spec.id, op: spec.op, value: Math.min(spec.default, owner.maximum(spec.id, crystal))}
    }
    function add(alternative, kind, after) {
        if (full) return
        const spec = kind ? owner.conditionSpec(kind) : types.find(t => !rows.some(c => c.kind === t.id)) || types[0]
        const index = after === undefined ? rows.length : after + 1
        const next = rows.slice()
        next.splice(index, 0, Object.assign(defaults(spec), {alternative: index > 0 && alternative}))
        rows = next
        Qt.callLater(() => {
            const item = lines.itemAt(index)
            if (item && item.y + item.height > scroll.contentY + scroll.height)
                scroll.contentY = item.y + item.height - scroll.height
        })
    }
    function change(index, patch) {
        const next = rows.slice()
        next[index] = Object.assign({}, next[index], patch)
        rows = next
    }
    function remove(index) {
        const next = rows.slice()
        const removed = next.splice(index, 1)[0]
        // 删除组首时，下一项继承分隔符，不能让两组意外合并。
        if (index < next.length && (index === 0 || removed.alternative))
            next[index] = Object.assign({}, next[index], {alternative: index > 0})
        rows = next
    }
    function adjust() {
        rows = rows.map(c => Object.assign({}, c, {value: Math.min(c.value, owner.maximum(c.kind, crystal))}))
    }

    ColumnLayout {
        anchors.fill: parent; anchors.margins: 12
        spacing: 8
        RowLayout {
            Layout.fillWidth: true; spacing: 6
            LabelText {
                text: "触发条件"; color: Theme.strong; font.weight: Font.DemiBold
            }
            LabelText {
                Layout.fillWidth: true; color: Theme.muted; font.pixelSize: 12
                text: editor.rows.length ? editor.rows.length + " / " + editor.owner.specs.conditionLimit : "可选"
            }
            AppButton {
                objectName: "add-condition"; glyph: "plus"; small: true; kind: "link"
                text: editor.rows.length ? "且" : "添加条件"
                tint: Theme.blue; enabled: !editor.full
                hint: "同一组内的条件需要全部满足"
                onClicked: editor.add(false)
            }
            AppButton {
                objectName: "add-alternative"; glyph: "plus"; small: true; kind: "link"
                visible: editor.rows.length > 0; enabled: !editor.full
                text: "或"; hint: "另起一组，满足任意一组即可"
                onClicked: editor.add(true)
            }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
        Item {
            Layout.fillHeight: true; Layout.fillWidth: true
            ColumnLayout {
                anchors.centerIn: parent; spacing: 7
                visible: !editor.rows.length
                LabelText {
                    Layout.alignment: Qt.AlignHCenter
                    text: "未限定触发时机"; color: Theme.strong; font.weight: Font.DemiBold
                }
                LabelText {
                    Layout.alignment: Qt.AlignHCenter; font.pixelSize: 13; color: Theme.muted
                    text: "满足左侧要求且能量足够时就会释放。"
                }
                GridLayout {
                    Layout.alignment: Qt.AlignHCenter; Layout.topMargin: 6
                    columns: 2; rowSpacing: 7; columnSpacing: 9
                    Repeater {
                        model: ["lowest", "fallen", "shield", "cut"]
                        AppButton {
                            required property string modelData
                            readonly property var initial: editor.defaults(editor.owner.conditionSpec(modelData))
                            objectName: "quick-" + modelData
                            Layout.preferredWidth: 154
                            glyph: "plus"; small: true
                            text: editor.owner.describe(initial)
                            onClicked: editor.add(false, modelData)
                        }
                    }
                }
            }
            Flickable {
                id: scroll
                objectName: "condition-scroll"
                visible: editor.rows.length > 0
                anchors.fill: parent; clip: true
                boundsBehavior: Flickable.StopAtBounds
                contentWidth: width; contentHeight: column.implicitHeight
                flickableDirection: Flickable.VerticalFlick
                layer.enabled: GraphicsInfo.api === GraphicsInfo.Software && contentHeight > height
                ScrollBar.vertical: ScrollBar { policy: scroll.contentHeight > scroll.height ? ScrollBar.AlwaysOn : ScrollBar.AsNeeded }
                ColumnLayout {
                    id: column
                    width: scroll.width - (scroll.contentHeight > scroll.height ? 10 : 0)
                    spacing: 7
                    Repeater {
                        id: lines
                        model: editor.rows.length
                        RowLayout {
                            id: line
                            required property int index
                            readonly property var term: editor.rows[index] ?? {kind: "lowest", op: "le", value: 1}
                            readonly property var spec: editor.owner.conditionSpec(term.kind)
                            readonly property int maximum: editor.owner.maximum(term.kind, editor.crystal)
                            readonly property bool either: term.alternative ?? false
                            Layout.fillWidth: true; spacing: 6
                            AppButton {
                                objectName: "condition-join-" + line.index
                                Layout.preferredWidth: 40; small: true; horizontalPadding: 3
                                text: !line.index ? "当" : line.either ? "或" : "且"
                                kind: !line.index ? "quiet" : "normal"
                                tint: line.either ? Theme.gold : Theme.blue
                                enabled: line.index > 0
                                hint: line.either ? "改为同时满足上一项" : "改为另起一组"
                                Accessible.name: line.index ? "切换且或关系" : "首个条件"
                                onClicked: editor.change(line.index, {alternative: !line.either})
                            }
                            Picker {
                                objectName: "condition-kind-" + line.index
                                Layout.preferredWidth: 135
                                menuRowHeight: 30; menuMaxHeight: editor.types.length * menuRowHeight
                                model: editor.types.map(c => c.name)
                                currentIndex: editor.types.findIndex(c => c.id === line.term.kind)
                                onActivated: i => {
                                    if (editor.types[i].id !== line.term.kind)
                                        editor.change(line.index, editor.defaults(editor.types[i]))
                                }
                            }
                            Picker {
                                objectName: "condition-op-" + line.index
                                Layout.preferredWidth: 66
                                visible: !!line.spec.op
                                model: ["≤", "≥"]
                                currentIndex: line.term.op === "ge" ? 1 : 0
                                onActivated: i => editor.change(line.index, {op: i ? "ge" : "le"})
                            }
                            Stepper {
                                objectName: "condition-value-" + line.index
                                visible: line.maximum > 0
                                Layout.preferredWidth: 111
                                from: line.spec.minimum; to: line.maximum
                                value: line.term.value
                                onValueModified: editor.change(line.index, {value: value})
                            }
                            LabelText {
                                Layout.fillWidth: true; font.pixelSize: 12; color: Theme.muted
                                text: {
                                    const cost = editor.crystal.cost
                                    if (line.term.kind === "cut") return "点  ·  ≤ " + (cost - line.term.value) + " 费"
                                    if (line.term.kind === "max" && !line.term.value) return "点  ·  免费"
                                    if (line.term.kind === "discount") return "标价低于 " + cost + " 费"
                                    if (line.term.kind === "shield") return "敌方紫盾生效中"
                                    if (line.term.kind === "before") return "有血条标记且尚未开盾"
                                    return line.spec.unit
                                }
                            }
                            AppButton {
                                objectName: "insert-condition-" + line.index
                                small: true; kind: "quiet"; tint: Theme.blue; glyph: "plus"
                                enabled: !editor.full
                                hint: "在下方插入同组条件"; Accessible.name: hint
                                onClicked: editor.add(false, "", line.index)
                            }
                            AppButton {
                                objectName: "remove-condition-" + line.index
                                small: true; kind: "quiet"; tint: Theme.muted; glyph: "close"
                                hint: "删除条件"; Accessible.name: hint
                                onClicked: editor.remove(line.index)
                            }
                        }
                    }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
        LabelText {
            id: formula
            objectName: "condition-preview"
            Layout.fillWidth: true; font.pixelSize: 13
            text: editor.groups.length ? editor.owner.expression(editor.groups)
                                       : "可组合血量、人数、紫盾、时间、能量和费用。"
            color: editor.groups.length ? Theme.strong : Theme.muted
            wrapMode: Text.Wrap; maximumLineCount: 3
            HoverHandler { id: formulaHover }
            Tip { visible: formulaHover.hovered && formula.truncated; text: formula.text }
        }
        LabelText {
            objectName: "condition-hint"
            Layout.fillWidth: true; font.pixelSize: 12; color: editor.warning ? Theme.amber : Theme.muted
            text: editor.warning || (editor.rows.length > 1 ? "「且」需同时满足，「或」另起一组。点行首可切换。"
                  : editor.rows.length && ["cut", "max", "discount"].includes(editor.rows[0].kind)
                  ? "同一段降费只触发一次费用条件。" : "左侧要求始终生效。每次释放前会再次核对。")
        }
    }
}
