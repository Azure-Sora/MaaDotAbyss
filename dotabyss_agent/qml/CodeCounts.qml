pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

RowLayout {
    id: counts
    required property var values
    spacing: 14
    Repeater {
        model: Theme.codes
        RowLayout {
            required property var modelData
            spacing: 6
            Rectangle { implicitWidth: 8; implicitHeight: 8; radius: 4; color: parent.modelData.tint }
            LabelText { text: parent.modelData.name + " " + (counts.values[parent.modelData.id] ?? "—") }
        }
    }
}
