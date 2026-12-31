pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: lib
    required property var app
    readonly property var plans: app.routes.plans
    property string selected: "safe"
    readonly property var plan: plans.find(p => p.id === selected) || plans[0]
    readonly property bool builtin: !plan.id.startsWith("route_")
    function create() { editor.load(plan, true) }
    spacing: 12
    LabelText { visible: !!text; text: lib.app.routes.error; color: Theme.red; Layout.fillWidth: true }
    RowLayout {
        Layout.fillWidth: true; spacing: 12
        Panel {
            Layout.preferredWidth: Math.max(175, lib.width * .26); Layout.fillHeight: true
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 12; spacing: 8
                LabelText { text: "选路方案   " + lib.plans.length; color: Theme.gold; font.weight: Font.DemiBold }
                ListView {
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                    model: lib.plans; spacing: 5
                    ScrollBar.vertical: ScrollBar {}
                    delegate: AbstractButton {
                        id: row
                        required property var modelData
                        required property int index
                        width: ListView.view.width; height: 55
                        objectName: "route-plan-" + index
                        onClicked: lib.selected = modelData.id
                        background: Rectangle {
                            color: lib.plan.id === row.modelData.id ? Theme.selected : row.hovered ? Theme.hover : "transparent"
                            border.color: lib.plan.id === row.modelData.id ? Theme.gold : "transparent"; radius: 6
                        }
                        contentItem: RowLayout {
                            Relic { name: row.modelData.mode === "most" ? "elite" : "map"; size: 27; Layout.leftMargin: 8 }
                            OverflowText { text: row.modelData.name; Layout.fillWidth: true; color: Theme.strong }
                        }
                    }
                }
            }
        }
        Panel {
            Layout.fillWidth: true; Layout.fillHeight: true
            ScrollView {
                id: scroll
                anchors.fill: parent; anchors.margins: 18; clip: true; contentWidth: availableWidth
                ColumnLayout {
                    width: scroll.availableWidth - 10; spacing: 15
                    RowLayout {
                        OverflowText { text: lib.plan.name; color: Theme.strong; font.pixelSize: 18; font.weight: Font.Bold; Layout.fillWidth: true }
                        AppButton { visible: !lib.builtin; text: "编辑"; small: true; onClicked: editor.load(lib.plan, false) }
                        AppButton { text: "复制"; small: true; onClicked: lib.create() }
                        AppButton { visible: !lib.builtin; text: "删除"; small: true; kind: "danger"; onClicked: removal.open() }
                    }
                    LabelText {
                        Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.cream
                        text: ({avoid: "尽量避开精英，优先选择精英最少的路线。", score: "综合收益，按整段路线的总得分选房。",
                                most: "精英数量优先，同等数量下比较路线得分。"})[lib.plan.mode]
                    }
                    GridLayout {
                        columns: 2; columnSpacing: 20; rowSpacing: 8; Layout.fillWidth: true
                        Repeater {
                            model: editor.fields
                            RowLayout {
                                id: metric
                                required property var modelData
                                Layout.fillWidth: true
                                LabelText { text: metric.modelData[1]; font.pixelSize: 13; Layout.preferredWidth: 78 }
                                Rectangle {
                                    Layout.fillWidth: true; implicitHeight: 5; radius: 3; color: Theme.border
                                    Rectangle { color: Theme.lilac; radius: 3; height: 5; width: parent.width * lib.plan.weights[metric.modelData[0]] / 30 }
                                }
                                LabelText { text: lib.plan.weights[metric.modelData[0]]; color: Theme.gold; Layout.preferredWidth: 22 }
                            }
                        }
                    }
                    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
                    LabelText { text: "生效规则"; color: Theme.strong; font.weight: Font.DemiBold }
                    LabelText {
                        Layout.fillWidth: true; wrapMode: Text.Wrap; lineHeight: 1.5
                        text: [lib.plan.revive && "减员时优先回复",lib.plan.retreat && "减员时避开精英",
                               lib.plan.consecutive && "避免连续精英",lib.plan.limit && ("每段最多 " + lib.plan.limit + " 场精英"),
                               lib.plan.keys && "按钥匙计分",lib.plan.coins && "按金袋预算计分",lib.plan.last && "归还前优先进店"].filter(Boolean).join("  ·  ") || "无附加规则"
                    }
                    LabelText {
                        Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 12; color: Theme.muted
                        text: "在「深渊探索」按难度和楼层选择方案。运行中的探索沿用启动时的方案，临时切换从下一次选房生效。"
                    }
                }
            }
        }
    }
    RouteEditor { id: editor; app: lib.app; onSaved: key => lib.selected = key }
    Sheet {
        id: removal; title: "删除选路方案？"; danger: true; submitLabel: "删除"
        LabelText { text: lib.plan.name; Layout.fillWidth: true }
        onSubmitted: { if (lib.app.changeRoute("delete", {id:lib.plan.id})) { lib.selected = "safe"; close() } }
    }
}
