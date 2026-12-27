pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: rail
    required property var shell
    readonly property int port: shell.app.bridgePort
    color: Theme.rail
    implicitWidth: shell.narrow ? 176 : 198

    component NavItem: AbstractButton {
        id: tab
        required property string key
        required property string glyph
        readonly property bool current: rail.shell.pageKey === key
        readonly property bool running: rail.shell.busy && rail.shell.run.owner === key
        objectName: "nav-" + key
        focusPolicy: Qt.StrongFocus
        Layout.fillWidth: true
        implicitHeight: 43
        leftPadding: 14
        rightPadding: 16
        hoverEnabled: true
        Accessible.role: Accessible.PageTab
        Accessible.selected: current
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        onClicked: rail.shell.pageKey = key
        background: Rectangle {
            radius: 9
            border.color: tab.visualFocus ? Theme.mint : "transparent"
            color: tab.current ? Theme.selected : tab.hovered ? Theme.panel : "transparent"
            Behavior on color { ColorAnimation { duration: 125 } }
        }
        contentItem: RowLayout {
            spacing: 12
            Glyph {
                name: tab.glyph
                size: 19
                color: tab.current ? Theme.mint : Theme.text
            }
            LabelText {
                Layout.fillWidth: true
                text: tab.text
                font.pixelSize: 14
                font.weight: tab.current ? Font.DemiBold : Font.Normal
                color: tab.current ? Theme.mint : Theme.text
            }
            Rectangle {
                visible: tab.running
                implicitHeight: 7
                implicitWidth: 7
                radius: 4
                color: Theme.mint
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: 13
        anchors.rightMargin: 13
        spacing: 4
        Brand { Layout.topMargin: 26; Layout.leftMargin: 10; Layout.bottomMargin: 28 }
        LabelText { text: "任务"; font.pixelSize: 12; color: Theme.muted; Layout.leftMargin: 14; Layout.bottomMargin: 5 }
        NavItem { key: "daily"; text: "清日常"; glyph: "tasks" }
        NavItem { key: "refresh"; text: "刷新版深渊"; glyph: "abyss" }
        NavItem { key: "classic"; text: "旧版深渊"; glyph: "flag" }
        LabelText { text: "工具"; font.pixelSize: 12; color: Theme.muted; Layout.leftMargin: 14; Layout.topMargin: 25; Layout.bottomMargin: 5 }
        NavItem { key: "history"; text: "运行记录"; glyph: "history" }
        Item { Layout.fillHeight: true }
        NavItem { key: "settings"; text: "设置"; glyph: "settings"; Layout.bottomMargin: 6 }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.subtle }
        RowLayout {
            Layout.preferredHeight: 51
            Layout.leftMargin: 15
            spacing: 9
            Rectangle {
                implicitWidth: 7
                implicitHeight: 7
                radius: 4
                color: rail.port > 0 ? Theme.mint : rail.port === 0 ? Theme.amber : Theme.dim
            }
            LabelText {
                text: rail.port > 0 ? "Bridge 已连接" : rail.port === 0 ? "Bridge 未连接" : "检测连接中…"
                font.pixelSize: 13
            }
            HoverHandler { id: infoHover }
            Tip {
                visible: infoHover.hovered
                text: rail.port > 0 ? "本机游戏桥端口 " + rail.port
                        : "请启动已安装 DotAbyssBridge 的游戏。每 5 秒自动检查一次。"
            }
        }
    }
}
