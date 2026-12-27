pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

RowLayout {
    id: counts
    required property var values
    property bool dense: false
    spacing: dense ? 15 : 19
    Repeater {
        model: Theme.codes
        RowLayout {
            required property var modelData
            spacing: counts.dense ? 6 : 8
            CodeGem { tint: parent.modelData.tint }
            LabelText {
                color: Theme.strong
                font.pixelSize: counts.dense ? 13 : 14
                text: parent.modelData.name + " " + (counts.values[parent.modelData.id] ?? "—")
            }
        }
    }
}
