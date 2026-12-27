pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

TaskPage {
    id: abyssPage
    required property string version
    readonly property bool old: version === "classic"
    readonly property var cfg: app.options[version]
    readonly property var checkpoints: [1, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
    readonly property bool valid: !old || cfg.target >= cfg.start_floor
    readonly property int finalFloor: Math.ceil(cfg.target / 10) * 10
    key: version
    title: old ? "旧版深渊" : "刷新版深渊"
    summary: old ? "从检查点出发，或接手旧版地图" : "禁踏领域  ·  难度 1  ·  从第 1 层开始"
    startText: "开始探索"
    ready: valid
    function save(changes) { return app.save(version, changes) }

    idle: ColumnLayout {
        spacing: abyssPage.shell.compact ? 9 : 13
        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ColumnLayout {
                anchors.fill: parent
                anchors.topMargin: 6
                anchors.bottomMargin: 6
                spacing: 0
                OptionRow {
                    title: abyssPage.old ? "起始层与目标层" : "目标层数"
                    sprite: "peak"
                    line: false
                    note: !abyssPage.old ? "每 10 层一场 Boss 战，最高 30 层"
                          : !abyssPage.valid ? "目标层不能低于起始层"
                          : "按下一处续行点结算，预计第 " + abyssPage.finalFloor + " 层"
                    FloorRoute {
                        objectName: "target"
                        visible: !abyssPage.old
                        target: abyssPage.cfg.target
                        onSelected: function(floor) { abyssPage.save({target: floor}) }
                    }
                    Picker {
                        objectName: "checkpoint"
                        visible: abyssPage.old
                        Accessible.name: "起始检查点"
                        model: abyssPage.checkpoints.map(n => "第 " + n + " 层")
                        currentIndex: abyssPage.checkpoints.indexOf(abyssPage.cfg.start_floor)
                        implicitWidth: 120
                        onActivated: function(i) { abyssPage.save({start_floor: abyssPage.checkpoints[i]}) }
                    }
                    LabelText { text: "至"; visible: abyssPage.old; color: Theme.muted }
                    Stepper {
                        objectName: "classic-target"
                        visible: abyssPage.old
                        Accessible.name: "旧版目标层数"
                        value: abyssPage.cfg.target
                        to: 200
                        onValueModified: abyssPage.save({target: value})
                    }
                    LabelText { text: "层"; visible: abyssPage.old; color: Theme.muted }
                }
                OptionRow {
                    title: "战斗策略"
                    sprite: abyssPage.cfg.battle_strategy === "auto" ? "adventure_intercept" : "collapse"
                    note: abyssPage.cfg.battle_strategy === "auto" ? "进入战斗自动开启游戏内的 AUTO"
                        : abyssPage.old ? "关闭 AUTO，优先释放 3 人以上的后排崩坏" : "优先 3 人以上崩坏，Boss 紫盾前留能量"
                    Picker {
                        objectName: "battle-strategy"
                        Accessible.name: "战斗策略"
                        model: Theme.strategies
                        currentIndex: Theme.strategyIndex(abyssPage.cfg.battle_strategy)
                        onActivated: function(i) { abyssPage.save({battle_strategy: Theme.strategyKey(i)}) }
                    }
                }
                OptionRow {
                    title: "到达目标后"
                    sprite: "portal"
                    note: !abyssPage.old && abyssPage.cfg.target === 30 ? "若第 30 层直接结算，本次探索随即结束"
                         : abyssPage.cfg.settle_mode ? "停在续行页，等待你手动操作" : "在续行页选择归还并结算本局物品"
                    Picker {
                        objectName: "settle-mode"
                        Accessible.name: "到达目标后的操作"
                        model: ["归还结算", "停下接管"]
                        currentIndex: abyssPage.cfg.settle_mode
                        onActivated: function(i) { abyssPage.save({settle_mode: i}) }
                    }
                }
                OptionRow {
                    objectName: "codes"
                    title: abyssPage.old ? "代码数量" : "代码总等级"
                    sprite: "codes"
                    note: abyssPage.old ? "按持有数量选择各色代码" : "同名代码可升至 3 级，按总等级计算 Combo"
                    clickable: true
                    onTriggered: quota.open()
                    CodeCounts { values: abyssPage.cfg.quota }
                }
                OptionRow {
                    objectName: "advanced"
                    title: "更多设置"
                    sprite: "settings"
                    note: "房间上限 " + abyssPage.cfg.max_rooms + "  ·  持码 " + abyssPage.cfg.carry_cap + " 格  ·  "
                        + (abyssPage.cfg.provider ? abyssPage.cfg.provider + (abyssPage.cfg.allow_rescue ? "（含操作）" : "（辅助识别）") : "本地识别")
                    clickable: true
                    onTriggered: more.open()
                }
            }
        }
        Rectangle {
            id: noticeBar
            Layout.fillWidth: true
            Layout.preferredHeight: abyssPage.shell.compact ? 37 : 43
            readonly property color tint: abyssPage.valid ? Theme.amber : Theme.red
            radius: 6
            color: Theme.wash(tint, 0.09)
            border.color: Theme.wash(tint, 0.18)
            RowLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 9
                Glyph { name: "info"; color: noticeBar.tint; size: 17 }
                LabelText {
                    Layout.fillWidth: true
                    font.pixelSize: 13
                    color: noticeBar.tint
                    text: !abyssPage.valid ? "请将目标层调整至第 " + abyssPage.cfg.start_floor + " 层或更高。"
                        : "只用 1 倍消耗。续行时按顺序装满安全箱并寄送，背包满时游戏可能自动分解装备。"
                }
            }
        }
        QuotaSheet { id: quota; page: abyssPage }
        AdvancedSheet { id: more; page: abyssPage }
    }
}
