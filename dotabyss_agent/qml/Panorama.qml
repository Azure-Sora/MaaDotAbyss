pragma ComponentBehavior: Bound
import QtQuick

// 图集随窗口常驻。切页只移动取景范围，不在界面线程上重复解码 PNG。
Item {
    id: panorama
    required property var shell
    readonly property string scene: shell.pageKey
    readonly property bool slim: shell.run.owner === scene && (shell.busy || shell.compact)
    readonly property bool tools: scene === "history" || scene === "settings"
    readonly property color accent: scene === "refresh" ? "#e0baff" : scene === "classic" ? "#a3ddff"
                                    : scene === "settings" ? "#95ebdd" : Theme.gold
    readonly property bool ready: journeys.status === Image.Ready && workshop.status === Image.Ready
    implicitHeight: Math.min(Math.round(width / 5.9), Math.round(shell.height * (slim ? 0.148 : 0.21)), 196)

    Item {
        id: art
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(parent.width, Math.round(height * 7.1))
        height: parent.height
        clip: true

        // 裁掉相邻画面间的 1 像素，避免高 DPI 缩放时串色。
        Image {
            id: journeys
            objectName: "journeys"
            source: "../assets/ui/journeys.png"
            visible: !panorama.tools
            readonly property int band: panorama.scene === "classic" ? 2 : panorama.scene === "refresh" ? 1 : 0
            width: art.width
            height: (art.height + 2) * 3
            y: -(art.height + 2) * band - 1
        }
        Image {
            id: workshop
            objectName: "workshop"
            source: "../assets/ui/workshop.png"
            visible: panorama.tools
            asynchronous: true
            width: art.width
            height: (art.height + 2) * 2
            y: panorama.scene === "settings" ? -art.height - 3 : -1
        }
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Theme.base }
                GradientStop { position: 0.14; color: "#da0d1426" }
                GradientStop { position: 0.27; color: "#aa0d1426" }
                GradientStop { position: 0.43; color: "transparent" }
                GradientStop { position: 0.68; color: "transparent" }
                GradientStop { position: 0.88; color: "#770e1324" }
                GradientStop { position: 1; color: Theme.base }
            }
        }
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0.56; color: "transparent" }
                GradientStop { position: 0.90; color: "#38101525" }
                GradientStop { position: 1; color: "#dd101525" }
            }
        }
        Repeater {
            model: panorama.slim ? 0 : panorama.tools ? 5 : 11
            Rectangle {
                required property int index
                readonly property real phase: ((panorama.shell.sceneTick + 17 * index) % 48) / 48
                readonly property bool snow: panorama.scene === "classic"
                readonly property real origin: 0.29 + (index * 23 % 49) / 100
                width: index % 3 === 0 ? 3 : 2
                height: width
                x: Math.round(art.width * origin + Math.sin(phase * 6.28 + index) * 6)
                y: Math.round(art.height * (snow ? phase : 1 - phase) * 0.85 + art.height * 0.07)
                color: index % 2 === 0 ? panorama.accent : Theme.cream
                opacity: Math.sin(phase * Math.PI) * 0.85
            }
        }
    }

    // 在 125% / 150% 缩放下盖住裁剪边缘可能多出的半个逻辑像素。
    Rectangle { y: parent.height - 1; width: parent.width; height: 2; color: Theme.base }
    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width
        height: 1
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: Theme.subtle }
            GradientStop { position: 0.5; color: Theme.wash(panorama.accent, 0.42) }
            GradientStop { position: 1; color: Theme.subtle }
        }
    }
}
