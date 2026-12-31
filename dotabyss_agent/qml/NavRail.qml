pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: rail
    required property var shell
    readonly property bool ready: camp.ready && daily.iconReady && history.iconReady
    color: Theme.rail
    implicitWidth: shell.narrow ? 174 : 200

    component Section: RowLayout {
        property alias text: label.text
        Layout.fillWidth: true
        Layout.leftMargin: 12
        Layout.rightMargin: 12
        Layout.bottomMargin: 4
        spacing: 10
        LabelText {
            id: label
            font.pixelSize: 12
            font.letterSpacing: 2
            color: Theme.muted
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.subtle }
        Diamond { size: 4; color: Theme.outline }
    }

    component NavItem: AbstractButton {
        id: tab
        required property string key
        readonly property bool iconReady: tabArt.ready
        readonly property bool abyss: key === "abyss"
        readonly property bool current: abyss ? ["refresh", "classic"].includes(rail.shell.pageKey) : rail.shell.pageKey === key
        readonly property bool running: rail.shell.busy && (abyss ? rail.shell.run.mode === "abyss" : rail.shell.run.owner === key)
        objectName: "nav-" + key
        focusPolicy: Qt.StrongFocus
        Layout.fillWidth: true
        implicitHeight: rail.shell.compact ? 44 : 49
        horizontalPadding: rail.shell.narrow ? 9 : 12
        hoverEnabled: true
        Accessible.role: Accessible.PageTab
        Accessible.selected: current
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        onClicked: rail.shell.pageKey = abyss ? (running ? rail.shell.run.owner : rail.shell.abyssMode) : key
        background: Rectangle {
            radius: 6
            border.color: tab.visualFocus ? Theme.gold : tab.current ? "#64513d" : "transparent"
            color: tab.current ? Theme.selected : tab.hovered ? Theme.panel : "transparent"
            Behavior on color { ColorAnimation { duration: 140 } }
            Rectangle {
                anchors.fill: parent
                anchors.margins: 1
                radius: 5
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "#32ffc15d" }
                    GradientStop { position: 1; color: "#101525" }
                }
                opacity: tab.current ? 0.66 : 0
                Behavior on opacity { NumberAnimation { duration: 135 } }
            }
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                x: 0
                height: tab.current ? 23 : 0
                width: 3
                radius: 1
                color: Theme.gold
                Behavior on height { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
            }
        }
        contentItem: RowLayout {
            spacing: rail.shell.narrow ? 8 : 11
            Relic {
                id: tabArt
                name: tab.abyss ? "refresh" : tab.key
                size: 27
                opacity: tab.current || tab.hovered ? 1 : 0.8
                scale: tab.hovered && !tab.down ? 1.1 : 1
                Behavior on scale { NumberAnimation { duration: 125 } }
            }
            LabelText {
                objectName: "label-" + tab.key
                Layout.fillWidth: true
                text: tab.text
                font.pixelSize: 14
                font.weight: tab.current ? Font.Bold : Font.Medium
                color: tab.current ? Theme.gold : tab.hovered ? Theme.strong : Theme.text
            }
            Diamond { visible: tab.current && !tab.running; size: 5; Layout.rightMargin: 2 }
            Glyph { name: "play"; visible: tab.running; size: 12; color: Theme.mint; solid: true }
        }
    }

    ColumnLayout {
        id: menu
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 12
        spacing: 4
        Brand {
            compact: rail.shell.narrow
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: rail.shell.compact ? 16 : 23
            Layout.bottomMargin: rail.shell.compact ? 14 : 24
        }
        Section { text: "任务" }
        NavItem { id: daily; key: "daily"; text: "清日常" }
        NavItem { key: "abyss"; text: "深渊探索" }
        Section { text: "工具"; Layout.topMargin: rail.shell.compact ? 13 : 22 }
        NavItem { key: "strategies"; text: "策略管理" }
        NavItem { id: history; key: "history"; text: "运行记录" }
        NavItem { key: "settings"; text: "设置" }
    }

    Camp {
        id: camp
        shell: rail.shell
        width: parent.width - 1
        height: Math.min(implicitHeight, rail.height - menu.height)
        anchors.bottom: parent.bottom
    }
    Rectangle { width: 1; height: parent.height; anchors.right: parent.right; color: Theme.subtle }
}
