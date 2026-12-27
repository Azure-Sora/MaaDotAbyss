pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: camp
    required property var shell
    readonly property bool ready: scene.status === Image.Ready
    readonly property int port: shell.app.bridgePort
    readonly property color signalColor: port > 0 ? Theme.mint : port === 0 ? Theme.amber : Theme.muted
    implicitHeight: width + 36
    clip: true

    Image {
        id: scene
        anchors.bottom: bridge.top
        anchors.bottomMargin: -8
        width: camp.width
        height: width
        source: "../assets/ui/camp.png"
        sourceSize: Qt.size(560, 560)
        mipmap: true
        opacity: camp.port > 0 ? 1 : 0.62
        Behavior on opacity { NumberAnimation { duration: 400 } }
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0; color: Theme.rail }
                GradientStop { position: 0.38; color: "transparent" }
                GradientStop { position: 0.82; color: "transparent" }
                GradientStop { position: 0.97; color: Theme.rail }
            }
        }
        Repeater {
            model: 5
            Rectangle {
                required property int index
                readonly property int step: ((camp.port > 0 ? camp.shell.sceneTick : 0) + 9 * index) % 24
                color: index % 2 ? "#ffe18c" : "#ff934b"
                width: index % 2 ? 2 : 3
                height: width
                x: Math.round(scene.width * 0.60 + (index - 2) * 4 + Math.sin(step / 3 + index) * 5)
                y: Math.round(scene.height * 0.66 - step * 2.4)
                opacity: Math.max(0, 1 - step / 20)
            }
        }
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
