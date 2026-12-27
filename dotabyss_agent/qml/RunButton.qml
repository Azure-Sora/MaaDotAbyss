pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Shapes

AbstractButton {
    id: control
    required property bool light
    required property bool narrow
    required property bool live
    required property bool elsewhere
    readonly property bool ready: !live && !elsewhere && enabled
    readonly property color ink: ready ? Theme.goldInk : live ? "#ffcbca" : Theme.strong
    implicitHeight: narrow ? 42 : 46
    implicitWidth: Math.max(narrow ? 146 : 156, body.implicitWidth + (narrow ? 32 : 46))
    focusPolicy: Qt.StrongFocus
    hoverEnabled: true
    HoverHandler { cursorShape: Qt.PointingHandCursor }

    component Cut: Shape {
        id: cut
        required property color startColor
        required property color endColor
        required property color edge
        anchors.fill: parent
        layer.enabled: GraphicsInfo.api !== GraphicsInfo.Software
        layer.samples: 4
        ShapePath {
            strokeWidth: 1
            strokeColor: cut.edge
            fillGradient: LinearGradient {
                y2: cut.height
                GradientStop { position: 0; color: cut.startColor }
                GradientStop { position: 1; color: cut.endColor }
            }
            startX: 9; startY: 1
            PathLine { x: cut.width - 9; y: 1 }
            PathLine { x: cut.width - 1; y: 9 }
            PathLine { x: cut.width - 1; y: cut.height - 9 }
            PathLine { x: cut.width - 9; y: cut.height - 1 }
            PathLine { x: 9; y: cut.height - 1 }
            PathLine { x: 1; y: cut.height - 9 }
            PathLine { x: 1; y: 9 }
            PathLine { x: 9; y: 1 }
        }
    }
    background: Item {
        Cut {
            anchors.margins: -2
            visible: !control.light || !control.ready || control.visualFocus
            edge: control.visualFocus ? "white" : control.ready ? "#e6b867" : control.live ? "#e47a74" : Theme.outline
            startColor: "#251e24"
            endColor: "#15182a"
        }
        Cut {
            anchors.margins: 1
            edge: control.ready ? (control.light ? "#d29746" : "#fff3bf") : control.live ? "#b46165" : Theme.outline
            startColor: control.ready ? (control.hovered ? "#fff4c1" : "#ffe6a9") : control.live ? "#65333e" : Theme.raised
            endColor: control.ready ? (control.down ? "#e19935" : control.hovered ? "#ffcb6c" : "#f1ae50")
                    : control.live ? (control.hovered ? "#8b3940" : "#3f202c") : control.hovered ? Theme.border : Theme.base
        }
        scale: control.down ? 0.975 : control.hovered ? 1.02 : 1
        Behavior on scale { NumberAnimation { duration: 115 } }
    }
    contentItem: Item {
        RowLayout {
            id: body
            anchors.centerIn: parent
            spacing: control.narrow ? 7 : 9
            layoutDirection: control.elsewhere ? Qt.RightToLeft : Qt.LeftToRight
            Glyph {
                visible: control.enabled || control.live
                name: control.live ? "stop" : control.elsewhere ? "right" : "play"
                color: control.ink
                size: 18
                solid: !control.elsewhere
            }
            LabelText {
                text: control.text
                font.pixelSize: control.narrow ? 14 : 15
                color: control.ink
                font.weight: Font.Bold
            }
        }
    }
}
