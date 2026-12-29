pragma ComponentBehavior: Bound
import QtQuick

// 四幅 6:1 场景共用一张纹理。预留两侧的标题和操作区，宽屏仅延伸底色。
Rectangle {
    id: panorama
    required property var shell
    readonly property string scene: shell.pageKey
    readonly property bool slim: shell.run.owner === scene && (shell.busy || shell.compact)
    readonly property bool light: scene === "daily" || scene === "settings"
    readonly property color accent: scene === "daily" ? "#96471c" : scene === "settings" ? "#2a4d7e"
                                  : scene === "history" ? "#9bf4ec" : scene === "classic" ? "#a3ddff" : "#e0baff"
    readonly property bool ready: scenes.status === Image.Ready
    implicitHeight: Math.min(Math.round(width / 6.5), Math.round(shell.height * (slim ? 0.148 : 0.2)), 190)
    color: scene === "daily" ? "#fbe7d5" : scene === "settings" ? "#b2cffd"
         : scene === "history" ? "#145467" : "#2b2561"
    clip: true

    Item {
        id: art
        height: parent.height + 2
        width: height * 6
        // 日常的委托板在人物右侧，给最长的执行按钮多留一点空隙。
        x: Math.round((parent.width - width) / 2 + width * (panorama.scene === "daily" ? -0.045 : 0))
        y: -1
        Image {
            id: scenes
            objectName: "alicia-scenes"
            readonly property int band: ({daily: 0, refresh: 1, classic: 1, strategies: 1, history: 2, settings: 3})[panorama.scene] ?? 0
            source: "../assets/ui/alicia-scenes.png"
            width: art.width
            height: art.height * 4
            y: -band * art.height
            mipmap: true
        }
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: panorama.color }
                GradientStop { position: 0.21; color: Theme.wash(panorama.color, 0.72) }
                GradientStop { position: 0.38; color: "transparent" }
                GradientStop { position: panorama.scene === "settings" && panorama.shell.narrow ? 0.67 : 0.72; color: "transparent" }
                GradientStop { position: panorama.scene === "settings" && panorama.shell.narrow ? 0.75 : 0.9; color: panorama.color }
            }
        }
    }
}
