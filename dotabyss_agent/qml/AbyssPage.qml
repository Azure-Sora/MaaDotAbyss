pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

TaskPage {
    id: abyssPage
    readonly property string version: shell.abyssMode
    readonly property bool old: version === "classic"
    readonly property var cfg: app.options[version]
    readonly property var checkpoints: [1, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
    readonly property int startFloor: old ? (cfg.start_floor ?? 1) : 1
    readonly property bool samePoint: old && startFloor > 1 && cfg.target === startFloor && app.overview.scene === "NetherTop"
    readonly property bool valid: cfg.target >= startFloor && !samePoint
    readonly property int finalFloor: Math.ceil(cfg.target / 10) * 10
    key: version
    title: "深渊探索"
    summary: monitor && record.id ? ((old ? "旧版" : "刷新版" + (record.difficulty ? " · 难度 " + record.difficulty : ""))
             + "  ·  " + Theme.statusText(record.status) + "  ·  " + (record.started || ""))
             : (old ? "旧版深渊" : "刷新版  ·  禁踏领域") + (app.overview.scene === "Home"
        ? "  ·  请先打开深渊入口" : old ? "  ·  检查点出发或接手地图"
        : app.overview.scene === "Nether" ? "  ·  接手沿用游戏难度，选路使用难度 " + cfg.difficulty + " 配置" : "  ·  难度 " + cfg.difficulty)
    property bool monitor: live || (own && !!run.id)
    onLiveChanged: { if (live || own) monitor = true; preview = false }
    onVersionChanged: monitor = live || (own && !!run.id)
    onMonitorChanged: if (!monitor) preview = false
    startText: app.overview.scene === "Nether" && app.overview.version === version ? "继续探索"
               : monitor && record.id ? "再次探索" : "开始探索"
    ready: valid && (old || !app.routes.error)
    function save(changes) { return app.save(version, changes) }

    setup: ColumnLayout {
        spacing: abyssPage.gutter
        Panel {
            Layout.fillWidth: true
            implicitHeight: config.implicitHeight + 8
            ColumnLayout {
                id: config
                anchors.fill: parent
                anchors.margins: 1
                spacing: 0
                OptionRow {
                    visible: !abyssPage.old
                    title: abyssPage.app.overview.scene === "Nether" ? "接手选路难度" : "新局难度"
                    sprite: "elite"
                    line: false
                    enabled: !abyssPage.live
                    Picker {
                        objectName: "difficulty"
                        Accessible.name: "刷新版新局难度"
                        model: ["难度 1", "难度 2"]
                        implicitWidth: abyssPage.shell.narrow ? 113 : 125
                        currentIndex: (abyssPage.cfg.difficulty ?? 1) - 1
                        onActivated: function(i) { abyssPage.save({difficulty: i + 1}) }
                    }
                }
                OptionRow {
                    title: abyssPage.old ? "检查点与目标层" : "目标层数"
                    sprite: "peak"
                    line: !abyssPage.old
                    stacked: true
                    enabled: !abyssPage.live
                    FloorRoute {
                        objectName: "target"
                        visible: !abyssPage.old
                        Layout.fillWidth: true
                        target: abyssPage.cfg.target
                        onSelected: function(floor) { abyssPage.save({target: floor}) }
                    }
                    Picker {
                        objectName: "checkpoint"
                        visible: abyssPage.old
                        Accessible.name: "起始检查点"
                        model: abyssPage.checkpoints.map(n => "第 " + n + " 层")
                        currentIndex: abyssPage.checkpoints.indexOf(abyssPage.cfg.start_floor)
                        implicitWidth: 105
                        Layout.fillWidth: true
                        leftPadding: 9
                        onActivated: function(i) { abyssPage.save({start_floor: abyssPage.checkpoints[i]}) }
                    }
                    LabelText { text: "至"; visible: abyssPage.old; color: Theme.muted }
                    Stepper {
                        objectName: "classic-target"
                        visible: abyssPage.old
                        Accessible.name: "旧版目标层数"
                        implicitWidth: 115
                        Layout.fillWidth: true
                        value: abyssPage.cfg.target
                        to: 200
                        onValueModified: abyssPage.save({target: value})
                    }
                }
                OptionRow {
                    title: "战斗策略"
                    sprite: abyssPage.cfg.battle_strategy === "auto" ? "adventure_intercept" : "collapse"
                    StrategyPicker {
                        objectName: "battle-strategy"
                        implicitWidth: abyssPage.shell.narrow ? 150 : 193
                        Accessible.name: "战斗策略"
                        app: abyssPage.app
                        selected: abyssPage.live ? abyssPage.run.strategy : abyssPage.cfg.battle_strategy
                        onChosen: function(key) { abyssPage.save({battle_strategy: key}) }
                    }
                }
                OptionRow {
                    title: "到达目标后"
                    sprite: "portal"
                    enabled: !abyssPage.live
                    Picker {
                        objectName: "settle-mode"
                        Accessible.name: "到达目标后的操作"
                        model: ["归还结算", "停下接管"]
                        implicitWidth: abyssPage.shell.narrow ? 113 : 125
                        currentIndex: abyssPage.cfg.settle_mode
                        onActivated: function(i) { abyssPage.save({settle_mode: i}) }
                    }
                }
                OptionRow {
                    objectName: "codes"
                    title: abyssPage.old ? "代码数量" : "代码总等级"
                    sprite: "codes"
                    stacked: true
                    clickable: true
                    enabled: !abyssPage.live
                    onTriggered: quota.open()
                    CodeCounts {
                        values: abyssPage.cfg.quota
                        dense: true
                        Layout.alignment: Qt.AlignHCenter
                    }
                }
                OptionRow {
                    objectName: "advanced"
                    title: "更多设置"
                    sprite: "settings"
                    note: "上限 " + abyssPage.cfg.max_rooms + " 房  ·  " + abyssPage.cfg.carry_cap + " 格  ·  "
                          + (abyssPage.cfg.provider || "本地识别")
                    clickable: true
                    enabled: !abyssPage.live
                    onTriggered: more.open()
                }
            }
        }
        Rectangle {
            id: noticeBar
            Layout.fillWidth: true
            Layout.preferredHeight: abyssPage.tight ? 52 : 61
            readonly property color tint: abyssPage.valid ? Theme.amber : Theme.red
            radius: 6
            color: Theme.wash(tint, 0.08)
            border.color: Theme.wash(tint, 0.2)
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 10
                spacing: 9
                Glyph { name: "info"; color: noticeBar.tint; size: 16 }
                LabelText {
                    Layout.fillWidth: true
                    font.pixelSize: 12
                    lineHeight: 1.25
                    color: noticeBar.tint
                    wrapMode: Text.Wrap
                    text: abyssPage.samePoint ? "从检查点的下一层开始，请提高目标层。"
                        : !abyssPage.valid ? "请将目标层调整至第 " + abyssPage.startFloor + " 层或更高。"
                        : "1 倍消耗，续行时装满安全箱寄送。\n背包满时游戏可能自动分解装备。"
                }
            }
        }
        QuotaSheet { id: quota; page: abyssPage }
        AdvancedSheet { id: more; page: abyssPage }
    }
    board: AbyssBoard { page: abyssPage }
    workspace: ColumnLayout {
        spacing: abyssPage.gutter
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Rectangle {
                Layout.preferredWidth: 224
                Layout.margins: 0
                implicitHeight: abyssPage.tight ? 38 : 42
                color: Theme.rail
                radius: 6
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 2
                    spacing: 2
                    Repeater {
                        model: ["refresh", "classic"]
                        AbstractButton {
                            id: tab
                            required property string modelData
                            readonly property bool current: modelData === abyssPage.version
                            readonly property color tint: modelData === "refresh" ? Theme.lilac : Theme.blue
                            objectName: "version-" + modelData
                            text: modelData === "refresh" ? "刷新版" : "旧版"
                            Layout.preferredWidth: 1
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            hoverEnabled: true
                            focusPolicy: Qt.StrongFocus
                            Accessible.role: Accessible.RadioButton
                            Accessible.checked: current
                            Accessible.name: text + "深渊"
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: abyssPage.shell.pageKey = modelData
                            background: Rectangle {
                                radius: 5
                                color: tab.current ? Theme.wash(tab.tint, 0.17) : tab.hovered ? Theme.panel : "transparent"
                                border.color: tab.visualFocus ? Theme.strong : tab.current ? Theme.wash(tab.tint, 0.47) : "transparent"
                            }
                            contentItem: Item {
                                RowLayout {
                                    anchors.centerIn: parent
                                    spacing: 7
                                    Relic { name: tab.modelData; size: 24 }
                                    LabelText {
                                        text: tab.text; font.pixelSize: 14; font.weight: Font.DemiBold
                                        color: tab.current ? tab.tint : Theme.text
                                    }
                                    Glyph {
                                        name: "play"; solid: true; color: Theme.mint; size: 11
                                        visible: abyssPage.shell.busy && abyssPage.run.owner === tab.modelData
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Item { Layout.fillWidth: true }
            OverflowText {
                visible: abyssPage.live && (body.contentY > 90 || !abyssPage.monitor)
                color: Theme.gold; font.weight: Font.DemiBold
                Layout.maximumWidth: abyssPage.shell.narrow ? 146 : 296
                text: "第 " + Math.max(abyssPage.run.ledger?.floor || 0, abyssPage.run.view?.room?.floor || 0)
                    + " / " + (abyssPage.run.target || abyssPage.cfg.target) + " 层  ·  " + Theme.room(abyssPage.run.view?.room?.kind)
            }
            Segment {
                objectName: "abyss-tab"; items: ["探索配置", "运行监控"]
                cellWidth: 104; index: abyssPage.monitor ? 1 : 0
                onSelected: i => abyssPage.monitor = !!i
            }
        }
        Flickable {
            id: body
            objectName: "abyss-scroll"
            // Qt 的软件渲染器可能在视口外绘制 Shape，单独合成可滚动区域。
            layer.enabled: GraphicsInfo.api === GraphicsInfo.Software
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true; contentHeight: content.implicitHeight + 6
            boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.VerticalFlick
            ScrollBar.vertical: ScrollBar {}
            Rectangle {
                visible: body.layer.enabled
                width: body.width; height: body.height; y: body.contentY
                color: Theme.base; z: -1
            }
            Connections {
                target: abyssPage
                function onMonitorChanged() { body.contentY = 0 }
                function onVersionChanged() { body.contentY = 0 }
            }
            RowLayout {
                id: content
                width: body.width - 12
                spacing: abyssPage.gutter
                Loader {
                    objectName: "setup"
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: Math.round(Math.max(290, content.width * 0.43))
                    visible: !abyssPage.monitor
                    sourceComponent: abyssPage.setup
                }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.minimumWidth: 0
                    spacing: abyssPage.gutter
                    Loader {
                        objectName: abyssPage.live ? "live" : "overview"
                        Layout.fillWidth: true; Layout.minimumWidth: 0
                        sourceComponent: abyssPage.board
                    }
                    RouteSettings {
                        Layout.fillWidth: true; page: abyssPage
                        visible: !abyssPage.monitor && !abyssPage.old
                    }
                    AppButton {
                        visible: !abyssPage.monitor
                        text: "管理战斗与选路策略"
                        kind: "quiet"; glyph: "right"; trailing: true; Layout.alignment: Qt.AlignRight
                        onClicked: abyssPage.shell.pageKey = "strategies"
                    }
                }
            }
        }
    }
}
