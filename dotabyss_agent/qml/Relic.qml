import QtQuick

// 共用一张纹理。第三行和第四行之间的留白略偏上。
Item {
    id: relic
    required property string name
    property int size: 36
    readonly property int cell: Icons.sprites[name] ?? -1
    implicitWidth: size
    readonly property bool ready: atlas.status === Image.Ready && cell >= 0
    implicitHeight: cell >= 8 && cell < 12 ? Math.floor(size * 0.95) : size
    clip: true
    Image {
        id: atlas
        source: "../assets/ui/relics.png"
        visible: relic.cell >= 0
        width: relic.size * 4
        height: width
        x: -(relic.cell % 4) * relic.size
        y: -Math.floor(relic.cell / 4) * relic.size + (relic.cell >= 12 ? Math.round(relic.size * 0.05) : 0)
        mipmap: true
    }
}
