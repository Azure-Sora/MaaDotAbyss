pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    readonly property var app: shell.app
    readonly property var library: app.strategies
    readonly property var specs: app.strategySpecs
    readonly property var plan: library.find(p => p.id === shell.selectedStrategy) || library[1]
    readonly property bool locked: shell.busy && shell.run.strategy === plan.id
    readonly property bool small: shell.narrow || shell.compact
    readonly property int pad: small ? 12 : 16
    objectName: "strategies"
    property bool routing: false
    spacing: 0

    function clone(data) { return JSON.parse(JSON.stringify(data)) }
    function save(data) {
        const key = app.saveStrategy(data)
        if (!key) return false
        shell.selectedStrategy = key
        return true
    }
    function select(key) {
        shell.selectedStrategy = key
        editor.contentY = 0
    }
    function reveal(item) {
        if (!item) return
        const y = item.mapToItem(editor.contentItem, 0, 0).y
        if (y < editor.contentY) editor.contentY = Math.max(0, y - 6)
        else if (y + item.height > editor.contentY + editor.height)
            editor.contentY = Math.min(editor.contentHeight, y + item.height + 6) - editor.height
    }
    function create() { nameSheet.show("new") }

    PageHeading {
        shell: page.shell
        title: "策略管理"
        subtitle: page.routing ? "刷新版深渊  ·  路线规划与风险保护" : "水晶在游戏内装备，助手在释放前核对"
        Segment {
            items: ["战斗策略", "选路策略"]; cellWidth: 92; index: page.routing ? 1 : 0
            objectName: "strategy-tab"
            onSelected: i => page.routing = !!i
        }
        AppButton {
            objectName: "new-strategy"
            text: "新建策略"; glyph: "plus"; kind: "primary"
            enabled: page.routing ? !page.app.routes.error : !page.app.strategyError
            onClicked: page.routing ? routeLibrary.create() : page.create()
        }
    }
    RouteLibrary {
        id: routeLibrary; app: page.app; visible: page.routing
        Layout.fillHeight: true; Layout.fillWidth: true
    }
    LabelText {
        visible: !page.routing && text.length > 0
        text: page.app.strategyError; color: Theme.red; font.pixelSize: 13
        Layout.fillWidth: true; Layout.bottomMargin: 8
        wrapMode: Text.Wrap
    }
    RowLayout {
        visible: !page.routing
        Layout.fillHeight: true; Layout.fillWidth: true
        spacing: page.small ? 10 : 16
        Panel {
            Layout.preferredWidth: page.shell.narrow ? 161 : Math.round(Math.min(228, page.width * 0.235))
            Layout.fillHeight: true
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 7
                spacing: 6
                RowLayout {
                    Layout.leftMargin: 9; Layout.rightMargin: 9
                    Layout.preferredHeight: page.small ? 32 : 40
                    LabelText {
                        text: "策略库"; color: Theme.strong
                        font.pixelSize: 15; font.weight: Font.DemiBold
                        Layout.fillWidth: true
                    }
                    LabelText { text: page.library.length + " 套"; font.pixelSize: 12; color: Theme.muted }
                }
                Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
                ListView {
                    id: list
                    Layout.fillHeight: true; Layout.fillWidth: true
                    clip: true; reuseItems: true
                    boundsBehavior: Flickable.StopAtBounds
                    model: page.library
                    currentIndex: page.library.findIndex(p => p.id === page.plan.id)
                    spacing: 4
                    ScrollIndicator.vertical: ScrollIndicator {}
                    delegate: AbstractButton {
                        id: entry
                        required property var modelData
                        required property int index
                        readonly property bool current: page.plan.id === modelData.id
                        objectName: "strategy-" + index
                        width: list.width
                        height: page.small ? 58 : 64
                        text: modelData.name
                        hoverEnabled: true
                        horizontalPadding: 9
                        onClicked: page.select(modelData.id)
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        Tip { visible: entry.hovered && nameLabel.truncated; text: entry.text }
                        background: Rectangle {
                            radius: 6
                            color: entry.current ? "#37334a" : entry.hovered ? Theme.hover : "transparent"
                            border.color: entry.visualFocus ? Theme.gold : entry.current ? "#8e735e" : "transparent"
                            Rectangle {
                                height: 25; width: 3; radius: 2
                                anchors.verticalCenter: parent.verticalCenter
                                visible: entry.current; color: Theme.gold
                            }
                        }
                        contentItem: RowLayout {
                            spacing: page.small ? 7 : 10
                            Relic {
                                visible: entry.modelData.id === "auto"
                                name: "adventure_intercept"
                                size: page.small ? 25 : 30
                            }
                            ChainGem {
                                visible: entry.modelData.id !== "auto"
                                gemId: entry.modelData.gems?.back ?? "collapse"
                                size: page.small ? 28 : 34
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 4
                                LabelText {
                                    id: nameLabel
                                    Layout.fillWidth: true
                                    text: entry.text; font.weight: Font.DemiBold
                                    font.pixelSize: 14; color: entry.current ? Theme.gold : Theme.strong
                                }
                                LabelText {
                                    Layout.fillWidth: true
                                    font.pixelSize: 11; color: Theme.muted
                                    text: (entry.modelData.builtin ? "内置" : "自定义")
                                        + (entry.modelData.uses.length ? "  ·  已选用" : "")
                                }
                            }
                        }
                    }
                }
                AppButton {
                    Layout.fillWidth: true
                    objectName: "copy-strategy"
                    visible: !page.plan.builtin
                    glyph: "copy"; small: true; text: "复制这套策略"
                    onClicked: nameSheet.show("copy")
                }
            }
        }
        Panel {
            Layout.fillWidth: true; Layout.fillHeight: true
            ColumnLayout {
                anchors.fill: parent; anchors.margins: page.pad
                spacing: page.small ? 9 : 12
                RowLayout {
                    Layout.fillWidth: true; spacing: 5
                    LabelText {
                        objectName: "strategy-name"
                        text: page.plan.name
                        font.pixelSize: page.small ? 17 : 19; font.weight: Font.Bold; color: Theme.strong
                        Layout.fillWidth: true
                    }
                    LabelText {
                        visible: page.plan.builtin || page.locked
                        text: page.plan.builtin ? "内置策略" : "运行中"
                        color: page.locked ? Theme.mint : Theme.muted; font.pixelSize: 12
                    }
                    AppButton {
                        objectName: "rename-strategy"
                        visible: !page.plan.builtin; enabled: !page.locked
                        small: true; kind: "quiet"; glyph: "edit"; text: "改名"
                        onClicked: nameSheet.show("rename")
                    }
                    AppButton {
                        objectName: "remove-strategy"
                        visible: !page.plan.builtin; enabled: !page.locked
                        small: true; kind: "quiet"; glyph: "trash"; tint: Theme.red
                        hint: "删除策略"; Accessible.name: hint
                        onClicked: removeSheet.open()
                    }
                    AppButton {
                        objectName: "trial-strategy"
                        visible: !page.plan.builtin
                        small: true; glyph: "play"; text: "试算"
                        Layout.leftMargin: 6
                        onClicked: trial.show()
                    }
                }
                Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.subtle }
                Flickable {
                    id: editor
                    objectName: "strategy-scroll"
                    Layout.fillWidth: true; Layout.fillHeight: true
                    Layout.rightMargin: -8
                    clip: true
                    // 软件后端的 Shape 会越过滚动裁剪区。只在需要滚动时合成可视区域。
                    layer.enabled: GraphicsInfo.api === GraphicsInfo.Software && contentHeight > height
                    contentWidth: width
                    contentHeight: content.implicitHeight
                    boundsBehavior: Flickable.StopAtBounds
                    flickableDirection: Flickable.VerticalFlick
                    ScrollBar.vertical: ScrollBar { policy: editor.contentHeight > editor.height ? ScrollBar.AlwaysOn : ScrollBar.AsNeeded }
                    Loader {
                        id: content
                        width: editor.width - 8
                        sourceComponent: page.plan.builtin ? builtin : builder
                    }
                    Component { id: builtin; BuiltinPlan { host: page } }
                    Component { id: builder; PlanEditor { host: page } }
                }
                Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.subtle }
                RowLayout {
                    Layout.fillWidth: true; spacing: 7
                    Glyph { name: "check"; color: Theme.mint; size: 15; visible: page.plan.uses.length > 0 }
                    LabelText {
                        Layout.fillWidth: true
                        font.pixelSize: 12; color: Theme.muted
                        text: page.plan.uses.length ? "已选用  ·  " + page.plan.uses.join("、")
                              : "尚未用于任务"
                    }
                    LabelText {
                        visible: !page.plan.builtin
                        text: page.locked ? "运行中只读" : "已保存"
                        color: Theme.mint; font.pixelSize: 12
                    }
                    AppButton {
                        objectName: "assign-strategy"
                        small: true; kind: "link"; implicitHeight: 24
                        text: "用于任务"; glyph: "right"; trailing: true
                        onClicked: assignSheet.open()
                    }
                }
            }
        }
    }

    Sheet {
        id: assignSheet
        title: "选用「" + page.plan.name + "」"
        submitLabel: ""
        LabelText {
            Layout.fillWidth: true; wrapMode: Text.Wrap
            text: "只保存对应任务的策略选择，游戏里的编队和水晶保持原样。"
            font.pixelSize: 13; color: Theme.muted
        }
        Repeater {
            model: [{key: "refresh", title: "刷新版深渊"}, {key: "classic", title: "旧版深渊"},
                    {key: "daily", title: "日常战斗"}]
            RowLayout {
                id: mode
                required property var modelData
                readonly property string key: modelData.key
                readonly property bool running: page.shell.busy && page.shell.run.owner === key
                readonly property string value: key === "daily" ? page.app.options.daily.strategy :
                                                page.app.options[key].battle_strategy
                readonly property bool selected: value === page.plan.id
                Layout.fillWidth: true; spacing: 12
                Relic { name: mode.key === "daily" ? "adventure_intercept" : mode.key; size: 28 }
                LabelText {
                    text: mode.modelData.title; color: Theme.strong; Layout.preferredWidth: 83
                }
                LabelText {
                    Layout.fillWidth: true; font.pixelSize: 13
                    color: mode.selected ? Theme.mint : Theme.text
                    text: page.library.find(p => p.id === mode.value)?.name || "策略缺失"
                }
                AppButton {
                    objectName: "apply-" + mode.key
                    small: true; Layout.preferredWidth: 80
                    text: mode.selected ? "已选用" : mode.running ? "运行中" : "选用"
                    enabled: !mode.selected && !mode.running
                    onClicked: page.app.save(mode.key, mode.key === "daily" ? {strategy: page.plan.id}
                                                                             : {battle_strategy: page.plan.id})
                }
            }
        }
        AppButton {
            objectName: "assign-close"
            Layout.alignment: Qt.AlignRight; Layout.topMargin: 6
            text: "完成"; kind: "primary"; onClicked: assignSheet.close()
        }
    }
    Sheet {
        id: nameSheet
        objectName: "name-strategy"
        property string mode: "new"
        readonly property bool fresh: mode === "new"
        readonly property var template: page.specs.templates[Math.max(0, preset.currentIndex)]
        title: fresh ? "新建策略" : mode === "copy" ? "复制策略" : "修改策略名称"
        submitLabel: fresh || mode === "copy" ? "创建" : "保存"
        canSubmit: field.text.trim().length > 0 && !duplicate.visible
        function suggest(base) {
            let candidate = base
            for (let n = 2; page.library.some(p => p.name === candidate); ++n)
                candidate = base.slice(0, 16) + " " + n
            field.text = candidate
        }
        function show(action) {
            mode = action
            preset.currentIndex = 0
            if (fresh) suggest(template.name)
            else if (mode === "copy") suggest(page.plan.name.slice(0, 16) + " 副本")
            else field.text = page.plan.name
            open()
            // 入场动画结束时用户可能已展开模板列表，不能再把焦点抢回名称框。
            field.forceActiveFocus()
            field.selectAll()
        }
        LabelText { visible: nameSheet.fresh; text: "选择起点"; color: Theme.muted; font.pixelSize: 13 }
        Picker {
            id: preset
            objectName: "strategy-template"
            visible: nameSheet.fresh
            Layout.fillWidth: true
            model: page.specs.templates.map(p => p.name)
            onActivated: nameSheet.suggest(nameSheet.template.name)
        }
        LabelText {
            visible: nameSheet.fresh
            Layout.fillWidth: true
            text: nameSheet.template.description
            font.pixelSize: 13; color: Theme.text; wrapMode: Text.Wrap
        }
        LabelText { text: "策略名称"; color: Theme.muted; font.pixelSize: 13; Layout.topMargin: 4 }
        Field {
            id: field
            objectName: "strategy-field"
            Layout.fillWidth: true
            maximumLength: 20
            placeholderText: "最多 20 个字符"
            onAccepted: if (nameSheet.canSubmit) nameSheet.submitted()
        }
        LabelText {
            id: duplicate
            visible: page.library.some(p => (nameSheet.mode !== "rename" || p.id !== page.plan.id)
                && p.name.toLowerCase() === field.text.trim().toLowerCase())
            text: "已有同名策略，请换个名字"; color: Theme.red; font.pixelSize: 12
        }
        onSubmitted: {
            const draft = page.clone(fresh ? template : page.plan)
            if (mode !== "rename") draft.id = ""
            draft.name = field.text.trim()
            if (page.save(draft)) {
                close()
                editor.contentY = 0
                Qt.callLater(() => list.positionViewAtIndex(list.currentIndex, ListView.Contain))
            }
        }
    }
    Sheet {
        id: removeSheet
        objectName: "delete-strategy"
        title: "删除「" + page.plan.name + "」？"
        danger: true
        submitLabel: "删除"
        canSubmit: !page.plan.uses.length
        LabelText {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: removeSheet.canSubmit ? "这套策略的优先规则和固定轮换都会被删除。"
                : "请先为" + page.plan.uses.join("、") + "选择其他策略。"
        }
        onSubmitted: if (page.app.deleteStrategy(page.plan.id)) {
            page.select("collapse")
            close()
        }
    }
    TrialSheet { id: trial; host: page }
}
