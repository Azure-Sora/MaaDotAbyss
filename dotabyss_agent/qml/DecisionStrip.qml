pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Panel {
    id: strip
    required property var board
    readonly property var decision: board.report.decision || ({})
    readonly property var log: board.report.decisions || (board.report.decision ? [board.report.decision] : [])
    property int selected: -1
    readonly property var current: log[selected] || decision
    readonly property var route: decision.rows?.[0]?.route || []
    implicitHeight: 48
    RowLayout {
        anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 10; spacing: 12
        LabelText { text: (strip.decision.floor || "") + "F"; color: Theme.gold; font.weight: Font.Bold }
        OverflowText {
            Layout.fillWidth: true; color: Theme.strong
            text: (strip.decision.name || "") + "  ·  " + (strip.decision.reason || "")
        }
        LabelText {
            text: ["elite","shop","treasure"].map(k => Theme.room(k) + " " + strip.route.filter(x => x===k).length).join("   ")
            font.pixelSize: 12; color: Theme.muted
        }
        AppButton { text: "选路详情"; objectName: "route-decisions"; kind: "link"; small: true; onClicked: { strip.selected = strip.log.length - 1; details.open() } }
    }
    Sheet {
        id: details
        width: Math.min(760, parent.width - 60)
        title: (strip.current.floor || "") + " 层选路  ·  " + (strip.current.reason || "")
        RowLayout {
            Layout.fillWidth: true
            Picker {
                objectName: "decision-floor"
                model: strip.log.map(d => "第 " + d.floor + " 层")
                currentIndex: strip.selected
                onActivated: i => { strip.selected = i; scroll.contentItem.contentY = 0 }
            }
            OverflowText { Layout.fillWidth: true; text: strip.current.name || ""; color: Theme.gold }
        }
        submitLabel: ""
        LabelText {
            Layout.fillWidth: true; color: Theme.muted; font.pixelSize: 13; wrapMode: Text.Wrap
            text: "每个入口展示一条最佳路径。分数包含末店加分，精英偏好和保护规则可以优先于分数。Boss 不计分。"
        }
        ScrollView {
            id: scroll; Layout.fillWidth: true
            Layout.preferredHeight: Math.min(320, rows.implicitHeight)
            clip: true; contentWidth: availableWidth
            ColumnLayout {
                id: rows; width: scroll.availableWidth - 12; spacing: 10
                Repeater {
                    model: strip.current.rows || []
                    ColumnLayout {
                        id: choice
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        LabelText {
                            color: choice.index === 0 ? Theme.mint : Theme.strong
                            text: (choice.index ? "候选 " + choice.index : "已选") + "    " +
                                  Theme.room(choice.modelData.route[0]) + "  ·  " + choice.modelData.score + " 分" +
                                  "    " + ["elite", "battle", "event", "shop", "treasure"].map(k => {
                                      const n = choice.modelData.route.filter(x => x === k).length
                                      return n ? Theme.room(k) + " " + n : ""
                                  }).filter(Boolean).join("   ") +
                                  (choice.modelData.complete ? "" : "  ·  地图不完整，仅比较已知房间")
                        }
                        LabelText {
                            text: choice.modelData.route.map(k => Theme.room(k)).join(" → ")
                            Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 13; color: Theme.text
                        }
                    }
                }
            }
        }
    }
}
