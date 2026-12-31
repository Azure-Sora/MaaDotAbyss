pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

Panel {
    id: activity
    required property var page
    readonly property var record: page.record
    readonly property bool thin: height < 78
    readonly property int margin: page.shell.narrow || thin ? 12 : 16
    readonly property var lines: page.live ? page.app.recent : []
    readonly property string status: Theme.statusText(record.status)
    readonly property color tint: Theme.statusColor(record.status)
    implicitHeight: 48
    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: activity.margin
        anchors.rightMargin: activity.page.key === "daily" ? activity.margin - 5 : 36
        anchors.topMargin: activity.thin ? 0 : 7
        anchors.bottomMargin: activity.thin ? 0 : 10
        spacing: 2
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Relic { name: "daily"; size: 22 }
            LabelText {
                text: activity.page.live ? "执行日志" : activity.status
                color: activity.page.live ? Theme.strong : activity.tint
                font.pixelSize: activity.thin ? 13 : 14
                font.weight: Font.DemiBold
            }
            OverflowText {
                Layout.fillWidth: true
                font.pixelSize: 13
                color: Theme.text
                text: activity.thin ? (activity.lines.length ? activity.lines[activity.lines.length - 1].slice(10)
                    : (activity.record.detail || "").replace(/^已停止，/, "")) : ""
            }
            AppButton {
                objectName: "details"
                text: "完整日志"
                kind: "link"; glyph: "right"; trailing: true; small: true
                onClicked: activity.page.shell.showLog(activity.record)
            }
        }
        Column {
            id: lines
            visible: !activity.thin
            Layout.fillHeight: true
            Layout.fillWidth: true
            readonly property int count: Math.max(1, Math.min(5, Math.floor(height / 21)))
            Repeater {
                model: activity.lines.slice(-lines.count)
                RowLayout {
                    required property string modelData
                    required property int index
                    width: lines.width
                    height: Math.min(33, lines.height / lines.count)
                    spacing: 12
                    LabelText {
                        font.family: "Consolas"; font.pixelSize: 13; color: Theme.muted
                        text: parent.modelData.slice(0, 8)
                    }
                    OverflowText {
                        Layout.fillWidth: true
                        font.pixelSize: 13
                        color: parent.index === Math.min(lines.count, activity.lines.length) - 1 ? Theme.cream : Theme.text
                        text: parent.modelData.slice(10)
                    }
                }
            }
        }
    }
}
