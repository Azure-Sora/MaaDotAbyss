pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Sheet {
    id: editor
    required property var app
    property var draft: ({})
    property var weights: ({})
    signal saved(string key)
    readonly property var types: ["avoid", "score", "most"]
    readonly property var fields: [["battle", "普通战斗"], ["elite", "精英战斗"], ["treasure", "宝箱基础分"],
        ["keyed", "有钥匙宝箱"], ["shop", "商店基础分"], ["gold", "可买金袋"], ["heal", "普通回复"],
        ["hurt", "受伤回复"], ["event", "事件房"]]
    function load(row, copy) {
        draft = Object.assign({}, row, {id: copy ? "" : row.id})
        weights = Object.assign({}, row.weights)
        let name = row.name
        if (copy) {
            let i = 1
            do {
                const suffix = " · 副本" + (i > 1 ? i : "")
                name = row.name.slice(0, 24 - suffix.length) + suffix
                ++i
            } while (app.routes.plans.some(p => p.name === name))
        }
        nameField.text = name
        open()
        scroll.contentY = 0
    }
    function update(key, value) {
        const next = Object.assign({}, draft)
        next[key] = value
        draft = next
    }
    function weight(key, value) {
        const next = Object.assign({}, weights)
        next[key] = value
        weights = next
    }
    width: Math.min(740, parent.width - 48)
    objectName: "route-editor"
    title: draft.id ? "编辑选路方案" : "新建选路方案"
    canSubmit: !!nameField.text.trim()
    onSubmitted: {
        const key = app.changeRoute("save", Object.assign({}, draft, {name: nameField.text, weights: weights}))
        if (key) { close(); saved(key) }
    }
    RowLayout {
        Layout.fillWidth: true
        LabelText { text: "方案名称" }
        Field { id: nameField; objectName: "route-name"; maximumLength: 24; Layout.fillWidth: true }
        AppButton {
            text: "恢复稳健默认"; small: true
            onClicked: {
                const row = editor.app.routes.plans[0]
                editor.draft = Object.assign({}, row, {id: editor.draft.id})
                editor.weights = Object.assign({}, row.weights)
            }
        }
    }
    Flickable {
        id: scroll
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(506, editor.parent.height - 236)
        clip: true; contentHeight: form.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        ColumnLayout {
            id: form
            width: scroll.width - 16
            spacing: 10
            RowLayout {
                LabelText { text: "精英偏好"; Layout.fillWidth: true; color: Theme.strong }
                Segment {
                    objectName: "elite-mode"
                    items: ["尽量避开", "综合收益", "数量优先"]; cellWidth: 103
                    index: editor.types.indexOf(editor.draft.mode)
                    onSelected: i => editor.update("mode", editor.types[i])
                }
            }
            LabelText {
                Layout.fillWidth: true; font.pixelSize: 12; color: Theme.muted
                text: editor.draft.mode === "score" ? "将精英和其他房间一起计分，选择整段总分最高的路线。"
                    : "先比较整段精英数量，数量相同时按房间得分择优。风险保护可限制主动挑战。"
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
            LabelText { text: "房间权重"; color: Theme.gold; font.weight: Font.DemiBold }
            Repeater {
                model: editor.fields
                RowLayout {
                    id: line
                    required property var modelData
                    readonly property string key: modelData[0]
                    Layout.fillWidth: true
                    enabled: !(key === "gold" && !editor.draft.coins || key === "keyed" && !editor.draft.keys)
                    opacity: enabled ? 1 : .45
                    LabelText { text: line.modelData[1]; Layout.preferredWidth: 106 }
                    Slider {
                        id: slider
                        Layout.fillWidth: true
                        from: 0; to: 30; stepSize: 1; snapMode: Slider.SnapAlways
                        value: editor.weights[line.key] ?? 0
                        Accessible.name: line.modelData[1]
                        onMoved: editor.weight(line.key, Math.round(value))
                        background: Rectangle {
                            x: slider.leftPadding; y: (slider.height - height) / 2
                            width: slider.availableWidth; height: 5; radius: 3; color: Theme.border
                            Rectangle { width: slider.visualPosition * parent.width; height: 5; radius: 3; color: Theme.lilac }
                        }
                        handle: Rectangle {
                            x: slider.leftPadding + slider.visualPosition * (slider.availableWidth - width)
                            y: (slider.height - height) / 2
                            width: 14; height: 14; radius: 7; color: slider.pressed ? Theme.gold : Theme.strong
                        }
                    }
                    Stepper {
                        objectName: "weight-" + line.key
                        from: 0; to: 30; value: editor.weights[line.key] ?? 0; implicitWidth: 110
                        onValueModified: editor.weight(line.key, value)
                    }
                }
            }
            LabelText { text: "风险保护与资源利用"; color: Theme.gold; font.weight: Font.DemiBold }
            GridLayout {
                columns: 2; columnSpacing: 25; rowSpacing: 7; Layout.fillWidth: true
                Repeater {
                    model: [["revive","减员时优先回复"],["retreat","减员时暂时避开精英"],
                        ["consecutive","避免连续挑战精英"],["last","归还前优先寻找商店"],
                        ["keys","按钥匙数量计分"],["coins","按金袋预算计分"]]
                    AbstractButton {
                        id: toggle
                        required property var modelData
                        Layout.fillWidth: true; implicitHeight: 32
                        text: modelData[1]
                        onClicked: editor.update(modelData[0], !editor.draft[modelData[0]])
                        contentItem: RowLayout {
                            CheckMark { selected: !!editor.draft[toggle.modelData[0]]; highlight: toggle.visualFocus }
                            LabelText { text: toggle.text; Layout.fillWidth: true }
                        }
                    }
                }
            }
            RowLayout {
                LabelText { text: "每十层精英上限"; color: Theme.strong }
                Stepper {
                    from: 0; to: 9; implicitWidth: 110; value: editor.draft.limit ?? 0
                    onValueModified: editor.update("limit", value)
                }
                LabelText { text: "0 为不限，必经精英仍会挑战"; font.pixelSize: 12; color: Theme.muted }
            }
        }
    }
}
