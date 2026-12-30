pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    property int tab: -1
    objectName: "settings"
    spacing: 0
    Connections {
        target: page.shell
        function onShowConnection() { page.tab = -1 }
    }
    PageHeading {
        shell: page.shell
        title: page.tab < 0 ? "设置" : "模型设置"
        subtitle: page.tab < 0 ? "管理游戏连接，检查助手更新" :
                  page.tab === 0 ? "仅深渊可选用模型，日常无需配置" : "统计本机保存的模型调用"
        AppButton {
            objectName: "back-settings"
            visible: page.tab >= 0
            text: "返回设置"; glyph: "left"; small: true
            onClicked: page.tab = -1
        }
        Segment {
            visible: page.tab >= 0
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
        sourceComponent: page.tab < 0 ? general : page.tab === 0 ? services : usage
    }
    Component { id: general; GeneralPanel { shell: page.shell; onModels: page.tab = 0 } }
    Component { id: services; ServicesPanel { shell: page.shell } }
    Component { id: usage; UsagePanel { shell: page.shell } }
}
