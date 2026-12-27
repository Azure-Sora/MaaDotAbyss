import QtQuick

// 两张图集常驻复用。按各行列的实际中心取 300 × 300，避免小图标带上相邻图案。
Item {
    id: relic
    required property string name
    property int size: 36
    readonly property int cell: Icons.sprites[name] ?? -1
    readonly property bool resource: cell >= 16
    readonly property bool ready: atlas.status === Image.Ready && cell >= 0
    implicitWidth: size
    implicitHeight: size
    clip: true
    Image {
        id: atlas
        readonly property int column: Math.max(0, relic.cell) % 4
        readonly property int row: Math.floor(Math.max(0, relic.cell) / 4) % 4
        readonly property int cx: (relic.resource ? [167, 476, 778, 1083] : [156, 470, 782, 1094])[column]
        readonly property int cy: (relic.resource ? [172, 477, 782, 1091] : [167, 476, 778, 1086])[row]
        source: relic.resource ? "../assets/ui/status.png" : "../assets/ui/quests.png"
        visible: relic.cell >= 0
        width: relic.size * 1254 / 300
        height: width
        x: (150 - cx) * relic.size / 300
        y: (150 - cy) * relic.size / 300
        mipmap: true
    }
}
