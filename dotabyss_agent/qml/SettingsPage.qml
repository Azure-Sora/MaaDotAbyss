pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    property int tab: 0
    objectName: "settings"
    spacing: 0
    Connections {
        target: page.shell
        function onShowConnection() { page.tab = 0 }
    }
    PageHeading {
        shell: page.shell
        title: "设置"
        subtitle: page.tab === 0 ? "仅深渊可选用模型，日常无需配置" : "统计本机保存的模型调用"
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
