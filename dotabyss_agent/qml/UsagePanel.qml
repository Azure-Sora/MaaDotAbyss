pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: panel
    required property var shell
    property int range: 1
    property int tab: 0
    property var dataSet: ({})
    readonly property var total: dataSet.total || ({})
    readonly property var rows: [dataSet.by_model, dataSet.by_scene, dataSet.by_day?.slice().reverse(), dataSet.recent][tab] || []
    readonly property bool detail: tab === 3
    objectName: "usage"
    spacing: 15

    function num(value) {
        return value === null || value === undefined ? "—" : value.toLocaleString(Qt.locale("zh_CN"), "f", 0)
    }
    function reload() { dataSet = shell.app.totals([7, 30, 0][range]) }
    function title(row) {
        return [row.model + "  ·  " + row.provider, row.scene_zh, row.date,
                (row.ts || "").replace("T", " ") + "  ·  " + row.scene_zh][tab]
    }
    Component.onCompleted: reload()

    RowLayout {
        Layout.fillWidth: true
        Segment {
            objectName: "period"
            items: ["近 7 天", "近 30 天", "全部"]
            cellWidth: 78
            index: panel.range
            onSelected: function(i) { panel.range = i; panel.reload() }
        }
        Item { Layout.fillWidth: true }
        AppButton { text: "刷新"; glyph: "reload"; small: true; onClicked: panel.reload() }
    }
    Panel {
        Layout.fillWidth: true
        implicitHeight: 100
        RowLayout {
            anchors.fill: parent
            anchors.margins: 19
            spacing: 16
            Repeater {
                model: [
                    ["调用次数", panel.num(panel.total.requests)],
                    ["总 Token", panel.num(panel.total.total_tokens)],
                    ["输入", panel.num(panel.total.prompt_tokens)],
                    ["输出", panel.num(panel.total.completion_tokens)],
                    ["失败", panel.num(panel.total.fail)]
                ]
                ColumnLayout {
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    spacing: 8
                    LabelText { text: parent.modelData[0]; font.pixelSize: 13; color: Theme.muted }
                    LabelText {
                        text: parent.modelData[1]
                        font.pixelSize: panel.shell.narrow ? 18 : 21
                        font.weight: Font.DemiBold
                        color: parent.index === 1 ? Theme.gold : parent.index === 4 && panel.total.fail ? Theme.red : Theme.strong
                    }
                }
            }
        }
    }
    Panel {
        Layout.fillHeight: true
        Layout.fillWidth: true
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 18
            spacing: 10
            RowLayout {
                Layout.fillWidth: true
                Segment {
                    objectName: "usage-tab"
                    items: ["模型", "用途", "按天", "最近调用"]
                    cellWidth: 83
                    cellHeight: 32
                    index: panel.tab
                    onSelected: function(i) { panel.tab = i }
                }
                Item { Layout.fillWidth: true }
                LabelText {
                    text: panel.detail ? "最多 60 条" : "平均耗时按秒计算"
                    font.pixelSize: 12
                    color: Theme.muted
                }
            }
            component TableRow: RowLayout {
                id: row
                property var cells
                property bool header: false
                spacing: 12
                Repeater {
                    model: row.cells
                    OverflowText {
                        required property int index
                        required property string modelData
                        Layout.fillWidth: index === 0
                        Layout.preferredWidth: index === 0 ? 240 : panel.shell.narrow ? 79 : 105
                        horizontalAlignment: index === 0 ? Text.AlignLeft : Text.AlignRight
                        color: row.header ? Theme.muted : modelData === "失败" ? Theme.red : Theme.text
                        text: modelData
                        font.pixelSize: 13
                    }
                }
            }
            TableRow {
                Layout.fillWidth: true
                Layout.preferredHeight: 28
                header: true
                cells: panel.detail ? ["时间与用途", "模型", "结果", "耗时", "Token"]
                    : [["模型与服务", "用途", "日期"][panel.tab], "调用", "失败", "平均耗时", "Token"]
            }
            Rectangle { implicitHeight: 1; Layout.fillWidth: true; color: Theme.border }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                ScrollBar.vertical: ScrollBar {}
                model: panel.rows
                boundsBehavior: Flickable.StopAtBounds
                delegate: TableRow {
                    required property var modelData
                    readonly property var rowData: modelData
                    width: ListView.view.width
                    height: 39
                    cells: [panel.title(rowData),
                            panel.detail ? rowData.model : panel.num(rowData.requests),
                            panel.detail ? (rowData.ok ? "成功" : "失败") : panel.num(rowData.fail),
                            (panel.detail ? rowData.latency_s : rowData.latency_avg)?.toFixed(2) ?? "—",
                            panel.num(rowData.total_tokens)]
                }
                LabelText {
                    anchors.centerIn: parent
                    text: "这段时间没有模型调用记录"
                    color: Theme.muted
                    visible: !panel.rows.length
                }
            }
        }
    }
}
