pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Panel {
    id: card
    required property var page
    readonly property var app: page.app
    readonly property string difficulty: String(page.cfg.difficulty || 1)
    readonly property var plans: app.routes.plans
    readonly property var schedule: app.routes.schedule[difficulty]
    readonly property bool locked: page.live || !!app.routes.error
    implicitHeight: layout.implicitHeight + 30
    function setRow(row, dest) {
        let copy = JSON.parse(JSON.stringify(app.routes.schedule))
        copy[dest || difficulty] = row
        return !!app.changeRoute("schedule", copy)
    }
    function assign(index, key) {
        const ids = schedule.ids.slice()
        ids[index] = key
        if (!schedule.split) ids.fill(key)
        setRow({split: schedule.split, ids: ids})
    }
    ColumnLayout {
        id: layout
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        anchors.margins: 15; spacing: 10
        RowLayout {
            Relic { name: "map"; size: 25 }
            LabelText { text: "选路策略 · 难度 " + card.difficulty; font.weight: Font.DemiBold; color: Theme.strong; Layout.fillWidth: true }
            AppButton {
                text: "分楼层"; kind: "quiet"; small: true; enabled: !card.locked
                objectName: "route-split"
                leftPadding: 30
                CheckMark { selected: card.schedule.split; x: 5; anchors.verticalCenter: parent.verticalCenter }
                onClicked: card.setRow({split: !card.schedule.split, ids: card.schedule.ids.slice()})
            }
        }
        Repeater {
            model: card.schedule.split ? 3 : 1
            RowLayout {
                id: row
                required property int index
                readonly property string key: card.schedule.ids[index]
                readonly property var plan: card.plans.find(v => v.id === key) || card.plans[0]
                Layout.fillWidth: true
                LabelText {
                    text: card.schedule.split ? (row.index * 10 + 1) + "～" + (row.index+1)*10 + " 层" : "全程"
                    Layout.preferredWidth: 76; font.pixelSize: 13
                    color: row.index*10 < card.page.cfg.target ? Theme.text : Theme.muted
                }
                Picker {
                    objectName: "route-choice-" + row.index
                    Layout.fillWidth: true; Layout.minimumWidth: 80; implicitWidth: 106
                    enabled: !card.locked
                    model: card.plans.map(p => p.name)
                    currentIndex: card.plans.findIndex(p => p.id === row.key)
                    menuWidth: Math.max(width, 240)
                    Tip { text: row.plan.name; visible: parent.hovered && parent.contentItem.truncated }
                    onActivated: i => card.assign(row.index, card.plans[i].id)
                }
                AppButton {
                    text: row.key.startsWith("route_") ? "编辑" : "自定义"; kind: "link"; small: true
                    enabled: !card.locked; objectName: "route-edit-" + row.index
                    onClicked: { editor.segment = row.index; editor.load(row.plan, !row.key.startsWith("route_")) }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            AppButton {
                text: "复制分段"; small: true; kind: "quiet"; visible: card.schedule.split
                enabled: !card.locked
                onClicked: copySegment.open()
            }
            Item { Layout.fillWidth: true }
            AppButton {
                text: "复制到难度 " + (3-Number(card.difficulty)); small: true; kind: "quiet"
                enabled: !card.locked; onClicked: copyConfirm.open()
            }
        }
        LabelText {
            visible: !!text; text: card.app.routes.error
            color: Theme.red; Layout.fillWidth: true; wrapMode: Text.Wrap
        }
    }
    Sheet {
        id: copySegment
        title: "复制分段方案"
        submitLabel: "应用"
        LabelText { text: "选择要应用到全部楼层的方案"; Layout.fillWidth: true }
        Picker {
            id: sourceSegment
            Layout.fillWidth: true
            model: card.schedule.ids.map((key, i) => (i*10+1) + "～" + (i+1)*10 + " 层  ·  " +
                                         (card.plans.find(p => p.id === key)?.name || ""))
        }
        onSubmitted: if (card.setRow({split:true,ids:Array(3).fill(card.schedule.ids[sourceSegment.currentIndex])})) close()
    }
    Sheet {
        id: copyConfirm
        title: "覆盖另一难度的选路设置？"
        submitLabel: "复制"
        LabelText { text: "复制分段设置和引用的方案，两个难度共用同名方案。"; wrapMode: Text.Wrap; Layout.fillWidth: true }
        onSubmitted: if (card.setRow(card.schedule, String(3-Number(card.difficulty)))) close()
    }
    RouteEditor {
        id: editor; app: card.app; property int segment: 0
        onSaved: key => card.assign(segment, key)
    }
}
