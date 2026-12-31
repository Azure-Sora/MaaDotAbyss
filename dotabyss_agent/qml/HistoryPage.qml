pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    readonly property var records: shell.app.records
    objectName: "history"
    spacing: 0
    property bool earnings: false
    PageHeading {
        shell: page.shell
        title: "运行记录"
        subtitle: page.earnings ? "刷新版深渊 · 按实际选路方案比较收益" : "保留最近 30 次，点击记录查看日志"
        Segment {
            objectName: "history-tab"; items: ["运行记录", "收益统计"]; index: page.earnings ? 1 : 0
            cellWidth: 88; onSelected: i => page.earnings = !!i
        }
        AppButton {
            visible: page.shell.busy
            kind: "normal"; glyph: "right"; trailing: true
            text: page.shell.run.title ? "查看" + page.shell.run.title + "进度" : ""
            onClicked: page.shell.pageKey = page.shell.run.owner
        }
    }
    EarningsPanel {
        app: page.shell.app; visible: page.earnings
        Layout.fillWidth: true; Layout.fillHeight: true
    }
    Panel {
        visible: !page.earnings
        Layout.fillWidth: true
        Layout.fillHeight: true
        ColumnLayout {
            anchors.centerIn: parent
            visible: !page.records.length
            spacing: 10
            Relic { name: "history"; size: 62; Layout.alignment: Qt.AlignHCenter }
            LabelText {
                text: "还没有运行记录"
                font.pixelSize: 17; font.weight: Font.DemiBold; color: Theme.strong
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 5
            }
            LabelText { text: "日常和深渊任务结束后，结果和日志会保存在这里。"; color: Theme.muted; font.pixelSize: 13 }
        }
        ListView {
            anchors.fill: parent
            anchors.margins: 6
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: page.records
            delegate: AbstractButton {
                id: entry
                required property int index
                required property var modelData
                objectName: "record-" + index
                width: ListView.view.width
                height: 81
                leftPadding: 16
                rightPadding: 20
                focusPolicy: Qt.StrongFocus
                hoverEnabled: true
                text: modelData.title + "  " + modelData.started
                onClicked: page.shell.showLog(modelData)
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                background: Rectangle {
                    radius: 8
                    color: entry.hovered ? Theme.hover : "transparent"
                    border.color: entry.visualFocus ? Theme.gold : "transparent"
                    Rectangle { height: 1; color: Theme.subtle; width: parent.width; visible: entry.index > 0 }
                }
                contentItem: RowLayout {
                    spacing: 15
                    Relic { name: entry.modelData.owner; size: 39 }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 5
                        RowLayout {
                            spacing: 13
                            LabelText { text: entry.modelData.title; color: Theme.strong; font.weight: Font.DemiBold }
                            LabelText { text: entry.modelData.started; color: Theme.muted; font.pixelSize: 12 }
                        }
                        LabelText { Layout.fillWidth: true; text: entry.modelData.detail; color: Theme.text; font.pixelSize: 13 }
                    }
                    LabelText { text: Theme.duration(entry.modelData.duration); color: Theme.muted; font.pixelSize: 13 }
                    Rectangle {
                        implicitWidth: 83
                        implicitHeight: 27
                        radius: 4
                        readonly property color tint: Theme.statusColor(entry.modelData.status)
                        color: Theme.wash(tint, 0.12)
                        LabelText {
                            anchors.centerIn: parent
                            text: Theme.statusText(entry.modelData.status)
                            color: parent.tint
                            font.pixelSize: 13
                        }
                    }
                    Glyph { name: "right"; color: Theme.muted; size: 16 }
                }
            }
        }
    }
}
