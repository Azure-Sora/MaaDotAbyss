pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: fold
    required property var app
    required property string tag
    required property string label
    required property int expandedHeight
    property bool folded: app.collapsed(tag)
    property bool foldable: true
    default property alias contents: slot.data
    implicitHeight: foldable && folded ? 40 : expandedHeight
    function toggle() { folded = !folded; app.collapse(tag, folded) }
    property Item container: Item {
        id: slot
        parent: fold
        visible: !fold.foldable || !fold.folded
        anchors.fill: parent
    }
    property Item control: AppButton {
        parent: fold
        anchors.right: parent.right; anchors.top: parent.top
        anchors.margins: fold.folded ? 0 : 4
        width: fold.folded ? parent.width : 28
        z: 3; small: true; kind: fold.folded ? "normal" : "quiet"
        glyph: fold.folded ? "down" : "minus"
        text: fold.folded ? fold.label : ""
        hint: (fold.folded ? "展开" : "折叠") + fold.label
        Accessible.name: hint
        objectName: "fold-" + fold.tag
        visible: fold.foldable
        onClicked: fold.toggle()
    }
}
