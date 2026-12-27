pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    property int tab: 0
    objectName: "settings"
    spacing: 0
    PageHeading {
        title: "设置"
        subtitle: page.tab === 0 ? "清日常无需模型，深渊可在更多设置中选用模型。" : "用量来自本机保存的调用记录。"
        Segment {
            objectName: "settings-tab"
            items: ["模型服务", "用量统计"]
            cellWidth: 94
            index: page.tab
            onSelected: function(i) { page.tab = i }
        }
    }
    Loader {
        Layout.fillWidth: true
        Layout.fillHeight: true
        sourceComponent: page.tab === 0 ? services : usage
    }
    Component { id: services; ServicesPanel { shell: page.shell } }
    Component { id: usage; UsagePanel { shell: page.shell } }
}
