import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property string name: ""
    property color color: Theme.text
    property int size: 20
    property real weight: 1.65
    property bool solid: false
    implicitWidth: size
    implicitHeight: size

    Shape {
        layer.enabled: GraphicsInfo.api !== GraphicsInfo.Software
        layer.samples: 4
        layer.smooth: true
        width: 24
        height: 24
        anchors.centerIn: parent
        scale: root.size / 24
        ShapePath {
            strokeColor: root.color
            strokeWidth: root.weight
            joinStyle: ShapePath.RoundJoin
            capStyle: ShapePath.RoundCap
            fillColor: root.solid ? root.color : "transparent"
            PathSvg { path: Icons.paths[root.name] || "" }
        }
    }
}
