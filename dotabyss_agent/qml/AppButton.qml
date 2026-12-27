import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

AbstractButton {
    id: control
    property string glyph: ""
    property string kind: "normal"  // primary / danger / quiet / link
    property bool small: false
    property bool trailing: false
    property color tint: kind === "primary" ? Theme.goldInk : kind === "danger" ? Theme.red
                         : kind === "link" ? Theme.gold : kind === "quiet" ? Theme.text : Theme.strong
    property string hint: ""
    readonly property bool flat: kind === "link" || kind === "quiet"
    implicitHeight: small ? 32 : 40
    implicitWidth: body.implicitWidth + leftPadding + rightPadding
    horizontalPadding: !text ? 8 : flat ? 6 : small ? 12 : 19
    focusPolicy: Qt.StrongFocus
    opacity: enabled ? 1 : 0.48
    hoverEnabled: true
    Tip { text: control.hint; visible: control.hovered && text !== "" }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    background: Rectangle {
        radius: 6
        border.color: control.visualFocus ? Theme.strong : control.kind === "danger" ? "#88464c"
                      : control.flat || control.kind === "primary" ? "transparent" : Theme.outline
        color: {
            if (control.kind === "primary") return control.down ? "#e9b467" : control.hovered ? "#ffe6b0" : Theme.gold
            if (control.kind === "danger") return Theme.wash(Theme.red, control.hovered ? 0.2 : 0.11)
            if (control.flat) return control.down ? Theme.subtle : control.hovered ? Theme.hover : "transparent"
            return control.down ? Theme.subtle : control.hovered ? Theme.border : Theme.raised
        }
        Behavior on color { ColorAnimation { duration: 100 } }
    }
    contentItem: Item {
        RowLayout {
            id: body
            anchors.centerIn: parent
            spacing: control.small ? 6 : 9
            layoutDirection: control.trailing ? Qt.RightToLeft : Qt.LeftToRight
            Glyph {
                visible: control.glyph !== ""
                name: control.glyph
                color: control.tint
                size: control.small ? 16 : 18
                solid: name === "play" || name === "stop"
            }
            LabelText {
                text: control.text
                visible: text !== ""
                color: control.tint
                font.pixelSize: control.small ? 13 : 14
                font.weight: control.kind === "primary" || control.kind === "danger" ? Font.DemiBold : Font.Normal
            }
        }
    }
}
