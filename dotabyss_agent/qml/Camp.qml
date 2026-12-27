pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: camp
    required property var shell
    readonly property bool ready: mascot.ready
    readonly property int port: shell.app.bridgePort
    readonly property color signalColor: port > 0 ? Theme.mint : port === 0 ? Theme.amber : Theme.muted
    implicitHeight: width + 36
    clip: true

    Mascot {
        id: mascot
        working: camp.shell.busy
        anchors.bottom: bridge.top
        anchors.bottomMargin: 5
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(Math.round(camp.width * 0.78), camp.height - bridge.height - 6)
        height: width
    }

    AbstractButton {
        id: bridge
        objectName: "connection"
        anchors.bottom: parent.bottom
        width: parent.width
        height: 47
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        text: camp.port > 0 ? "游戏已连接" : camp.port === 0 ? "游戏未连接" : "检测连接中…"
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        onClicked: {
            camp.shell.pageKey = "settings"
            camp.shell.showConnection()
        }
        Tip {
            visible: bridge.hovered
            text: camp.port > 0 ? "DotAbyssBridge · 本机端口 " + camp.port + "。点击查看连接设置。"
                : "请启动已安装 DotAbyssBridge 的游戏。每 5 秒自动检查一次。"
        }
        background: Rectangle {
            color: bridge.hovered ? Theme.panel : Theme.rail
            border.color: bridge.visualFocus ? Theme.gold : "transparent"
        }
        contentItem: RowLayout {
            spacing: 10
            Item { Layout.preferredWidth: camp.shell.narrow ? 13 : 17 }
            Row {
                spacing: 2
                Repeater {
                    model: 3
                    Rectangle {
                        required property int index
                        y: 8 - index * 4
                        width: 3
                        height: 5 + index * 4
                        color: camp.port > 0 || index === 0 ? camp.signalColor : Theme.border
                    }
                }
            }
            LabelText { text: bridge.text; font.pixelSize: 13; color: camp.signalColor; Layout.fillWidth: true }
            Glyph { name: "right"; size: 15; color: bridge.hovered ? Theme.strong : Theme.dim; Layout.rightMargin: 16 }
        }
    }
}
