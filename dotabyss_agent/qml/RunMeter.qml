pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: meter
    required property int position
    required property int goal
    required property bool daily
    readonly property int limit: Math.max(goal, 1)
    readonly property int step: daily ? 1 : 10
    implicitHeight: 9
    Rectangle {
        anchors.fill: parent
        color: meter.daily ? Theme.border : Theme.rail
        border.color: Theme.border
        radius: meter.daily ? 1 : 3
    }
    Item {
        anchors.fill: parent
        anchors.margins: meter.daily ? 0 : 2
        Rectangle {
            height: parent.height
            property real fraction: Math.max(0, Math.min(1, meter.position / meter.limit))
            width: Math.round(parent.width * fraction)
            radius: 1
            gradient: Gradient {
                GradientStop { position: 0; color: Theme.cream }
                GradientStop { position: 0.35; color: Theme.gold }
                GradientStop { position: 1; color: "#db913e" }
            }
            Behavior on fraction { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        }
        Repeater {
            model: Math.ceil(meter.limit / meter.step) - 1
            Rectangle {
                required property int index
                x: Math.round((index + 1) * meter.step / meter.limit * parent.width) - 1
                width: 2
                height: parent.height
                color: Theme.rail
            }
        }
    }
}
