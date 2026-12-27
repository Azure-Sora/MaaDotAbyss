import QtQuick
import QtQuick.Shapes

Row {
    spacing: 10
    Shape {
        layer.enabled: GraphicsInfo.api !== GraphicsInfo.Software
        layer.samples: 4
        layer.smooth: true
        width: 34
        height: 34
        ShapePath {
            strokeWidth: -1
            fillColor: Theme.mint
            fillRule: ShapePath.OddEvenFill
            PathSvg { path: "M17 2 33 10 17 18 1 10Z M17 7.5 12 10 17 12.5 22 10Z" }
        }
        ShapePath {
            strokeWidth: -1
            fillColor: "#419b95"
            PathSvg { path: "M1.5 14.5 15.5 21.5 15.5 31 1.5 22Z" }
        }
        ShapePath {
            strokeWidth: -1
            fillColor: "#62cbb9"
            PathSvg { path: "M32.5 14.5 18.5 21.5 18.5 31 32.5 22Z" }
        }
    }
    LabelText {
        text: "DotAbyss"
        height: 33
        color: Theme.strong
        font.pixelSize: 20
        font.weight: Font.Bold
        font.family: "Segoe UI"
    }
}
