pragma ComponentBehavior: Bound
import QtQuick

// 日常委托台、禁踏领域和旧版雪谷各占一个横幅。
Item {
    id: art
    required property int band
    property real dim: 0
    clip: true
    Image {
        objectName: "board-art"
        source: "../assets/ui/boards.png"
        width: Math.max(art.width, (art.height + 2) * 2.32)
        height: Math.max(art.height + 2, width / 3.6) * 3
        x: (art.width - width) * (art.band === 0 ? 0.64 : 0.5)
        y: (art.height - height / 3) / 2 - height / 3 * art.band
    }
    Rectangle { anchors.fill: parent; color: "#090e20"; opacity: art.dim }
}
