pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: live
    required property var shell
    readonly property var app: shell.app
    readonly property var run: shell.run
    readonly property bool daily: run.owner === "daily"
    readonly property bool old: run.owner === "classic"
    readonly property var stats: run.ledger || ({})
    readonly property bool known: stats.floor !== undefined
    readonly property bool compact: height < 540
    readonly property int position: daily ? run.results.length : (stats.floor ?? 0)
    readonly property int goal: daily ? run.ids.length : run.target
    readonly property int gap: compact || shell.narrow ? 14 : 18
    readonly property var queue: app.tasks.filter(t => run.ids.includes(t.id))
    objectName: "live"
    spacing: 15

    RowLayout {
        Layout.fillWidth: true
        Layout.fillHeight: false
        Layout.preferredHeight: Math.min(474, Math.max(270, Math.round(live.height * 0.56)))
        spacing: 15
        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: Theme.rail
            Image {
                id: frame
                objectName: "preview"
                anchors.fill: parent
                anchors.margins: 9
                cache: false
                fillMode: Image.PreserveAspectFit
                source: live.app.preview
            }
            // 四角只沿着等比预览的外侧，保留游戏 HUD 的全部像素。
            Item {
                anchors.centerIn: frame
                width: frame.paintedWidth + 8
                height: frame.paintedHeight + 8
                visible: frame.status === Image.Ready
                Repeater {
                    model: 4
                    Item {
                        required property int index
                        width: 14
                        height: width
                        x: index % 2 ? parent.width - width : 0
                        y: index > 1 ? parent.height - height : 0
                        rotation: [0, 90, 270, 180][index]
                        Rectangle { width: parent.width; height: 2; color: "#c4ac82" }
                        Rectangle { height: parent.height; width: 2; color: "#c4ac82" }
                    }
                }
            }
            ColumnLayout {
                anchors.centerIn: parent
                visible: frame.status !== Image.Ready
                spacing: 12
                Glyph { name: "screen"; color: Theme.dim; size: 32; Layout.alignment: Qt.AlignHCenter }
                LabelText {
                    color: Theme.muted; font.pixelSize: 13
                    text: live.run.stopping ? "正在停止" : "等待游戏画面…"
                }
            }
        }
        Panel {
            Layout.preferredWidth: live.shell.narrow ? 290 : 328
            Layout.fillHeight: true
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: live.gap
                spacing: live.compact ? 8 : 12
                RowLayout {
                    Layout.fillWidth: true
                    LabelText {
                        Layout.fillWidth: true
                        text: live.daily ? "日常进度" : "探索进度"
                        color: Theme.strong
                        font.weight: Font.DemiBold
                        font.pixelSize: 16
                    }
                    LabelText {
                        font.pixelSize: 15
                        font.weight: Font.DemiBold
                        color: Theme.gold
                        text: (live.daily || live.known ? live.position : "—") + "  /  " + live.goal + (live.daily ? " 项" : " 层")
                    }
                }
                RunMeter {
                    objectName: "run-meter"
                    Layout.fillWidth: true
                    position: live.position
                    goal: live.goal
                    daily: live.daily
                }
                Loader {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    sourceComponent: live.daily ? queueView : ledgerView
                }
            }
        }
    }
    Panel {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredHeight: 210
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: live.gap
            spacing: 6
            RowLayout {
                Layout.fillWidth: true
                spacing: 9
                Relic { name: "daily"; size: 23 }
                LabelText {
                    Layout.fillWidth: true
                    font.weight: Font.DemiBold; color: Theme.strong; font.pixelSize: 15
                    text: "执行日志"
                }
                AppButton {
                    objectName: "details"
                    text: "完整日志"; glyph: "right"; trailing: true; small: true; kind: "link"
                    onClicked: live.shell.showLog(live.run)
                }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.subtle }
            Column {
                id: lines
                Layout.fillHeight: true
                Layout.fillWidth: true
                readonly property int count: Math.max(1, Math.min(5, Math.floor(height / 23)))
                Repeater {
                    model: live.app.recent.slice(-lines.count)
                    RowLayout {
                        required property string modelData
                        required property int index
                        width: lines.width
                        height: Math.min(34, lines.height / lines.count)
                        spacing: 14
                        LabelText {
                            font.family: "Consolas"; font.pixelSize: 13; color: Theme.muted
                            text: parent.modelData.slice(0, 8)
                        }
                        OverflowText {
                            Layout.fillWidth: true
                            font.pixelSize: 13
                            color: parent.index === Math.min(lines.count, live.app.recent.length) - 1 ? Theme.cream : Theme.text
                            text: parent.modelData.slice(10)
                        }
                    }
                }
            }
        }
    }
    Component {
        id: queueView
        Column {
            Repeater {
                model: live.queue
                RowLayout {
                    required property int index
                    required property var modelData
                    readonly property var result: live.run.results[index]
                    readonly property bool active: !result && modelData.id === live.run.current
                    height: Math.min(43, parent.height / Math.max(live.queue.length, 1))
                    width: parent.width
                    spacing: 9
                    Relic {
                        name: parent.modelData.id
                        size: live.compact ? 19 : 23
                        opacity: parent.active || parent.result ? 1 : 0.55
                    }
                    LabelText {
                        Layout.fillWidth: true
                        text: parent.modelData.name
                        color: parent.active ? Theme.gold : parent.result ? Theme.text : Theme.muted
                        font.weight: parent.active ? Font.DemiBold : Font.Normal
                        font.pixelSize: 13
                    }
                    Glyph {
                        visible: parent.active
                        name: "play"; color: Theme.gold; solid: true; size: 13
                    }
                    LabelText {
                        text: parent.active ? (live.run.stopping ? "停止中" : "执行中")
                            : parent.result ? Theme.statusText(parent.result.status) : "等待"
                        font.pixelSize: 12
                        color: parent.active ? Theme.gold : parent.result ? Theme.statusColor(parent.result.status) : Theme.muted
                    }
                }
            }
        }
    }
    Component {
        id: ledgerView
        ColumnLayout {
            spacing: 6
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                uniformCellSizes: true
                spacing: 5
                Repeater {
                    model: [
                        {name: "深渊币", value: live.stats.coins, icon: "coin", tint: Theme.gold},
                        {name: "侵蚀", value: live.stats.erosion, icon: "erosion", tint: Theme.lilac},
                        {name: "钥匙", value: live.stats.keys, icon: "key", tint: Theme.amber},
                        {name: "倒下", value: live.stats.fallen, icon: "fallen", tint: Theme.red},
                        {name: "持码", value: live.known ? live.stats.slots + "/" + live.stats.cap : null,
                         icon: "slots", tint: Theme.blue}
                    ]
                    ColumnLayout {
                        required property var modelData
                        visible: modelData.icon !== "fallen" || !live.old
                        Layout.fillWidth: true
                        Layout.preferredWidth: 44
                        spacing: 3
                        Glyph {
                            Layout.alignment: Qt.AlignHCenter
                            name: parent.modelData.icon
                            size: live.compact ? 16 : 19
                            color: parent.modelData.tint
                        }
                        LabelText {
                            Layout.alignment: Qt.AlignHCenter
                            text: parent.modelData.name
                            color: Theme.muted
                            font.pixelSize: 12
                        }
                        LabelText {
                            Layout.alignment: Qt.AlignHCenter
                            text: parent.modelData.value ?? "—"
                            color: parent.modelData.icon === "fallen" && parent.modelData.value > 0 ? Theme.red : Theme.strong
                            font.pixelSize: live.compact ? 14 : 15
                            font.weight: Font.DemiBold
                        }
                    }
                }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.subtle }
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                ColumnLayout {
                    Layout.preferredWidth: 62
                    spacing: 4
                    LabelText { text: "代码"; font.pixelSize: 12; color: Theme.muted }
                    LabelText { text: live.old ? "数量" : "总等级"; font.pixelSize: 13 }
                    LabelText { text: "Combo"; font.pixelSize: 13; visible: !live.old }
                }
                Repeater {
                    model: Theme.codes
                    ColumnLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.preferredWidth: 44
                        spacing: 4
                        RowLayout {
                            id: colorLabel
                            Layout.alignment: Qt.AlignHCenter
                            property var code: parent.modelData
                            spacing: 6
                            CodeGem { tint: colorLabel.code.tint; size: 8 }
                            LabelText { text: colorLabel.code.name; color: colorLabel.code.tint; font.pixelSize: 12 }
                        }
                        LabelText {
                            text: live.stats.colors?.[parent.modelData.id] ?? "—"
                            font.pixelSize: 13
                            Layout.alignment: Qt.AlignHCenter
                        }
                        LabelText {
                            visible: !live.old
                            text: live.stats.combo?.[parent.modelData.id] ?? "—"
                            font.pixelSize: 13
                            Layout.alignment: Qt.AlignHCenter
                        }
                    }
                }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.subtle }
            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 5
                Relic { name: live.run.strategy === "collapse" ? "collapse" : "adventure_intercept"; size: 23 }
                LabelText { text: "战斗策略"; Layout.fillWidth: true; font.pixelSize: 13 }
                Picker {
                    objectName: "live-strategy"
                    model: Theme.strategies
                    Accessible.name: "运行中切换策略"
                    implicitWidth: 130
                    enabled: !live.run.stopping
                    currentIndex: Theme.strategyIndex(live.run.strategy)
                    onActivated: function(i) { live.app.save(live.run.owner, {battle_strategy: Theme.strategyKey(i)}) }
                }
            }
        }
    }
}
