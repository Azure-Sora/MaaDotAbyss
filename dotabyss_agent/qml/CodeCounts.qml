pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

RowLayout {
    id: counts
    required property var values
    spacing: 19
    Repeater {
        model: Theme.codes
        RowLayout {
            required property var modelData
            spacing: 8
            CodeGem { tint: parent.modelData.tint }
            LabelText { color: Theme.strong; text: parent.modelData.name + " " + (counts.values[parent.modelData.id] ?? "—") }
        }
    }
}
