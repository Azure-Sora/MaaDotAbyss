pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

// 未读到地图时只显示起点和每十层的续行点。这里不生成虚构的房间与分岔。
Item {
    id: plan
    required property var page
    property int start: page.startFloor
    property int target: page.finalFloor
    property bool interactive: !page.live && !page.old
    readonly property int last: Math.max(start, target)
    readonly property var stops: {
        if (!page.old) return start <= 1 ? [1, 10, 20, 30] : [start].concat([10, 20, 30].filter(n => n > start))
        const result = [start]
        for (let n = (Math.floor(start / 10) + 1) * 10; n <= last; n += 10) result.push(n)
        const cap = width < 490 ? 6 : 8
        if (result.length <= cap) return result
        return result.slice(0, 2).concat([0], result.slice(3 - cap))
    }
    readonly property int count: stops.length
    readonly property int size: Math.max(29, Math.min(51, Math.round(width / (count * 1.57)), Math.round(height * 0.34)))
    readonly property int edge: Math.max(35, Math.round(width * (count <= 4 ? 0.115 : 0.08)))
    function px(i) {
        return Math.round(count < 2 ? width / 2 : edge + i * (width - 2 * edge) / (count - 1))
    }
    function py(i) {
        const offset = count <= 4 ? [0.13, -0.13, 0.09, -0.16][i] : i % 2 ? -0.105 : 0.105
        return Math.round(height * (0.44 + offset))
    }
    Canvas {
        id: path
        anchors.fill: parent
        property string pathId: JSON.stringify([plan.stops, plan.target, width, height])
        onPathIdChanged: requestPaint()
        onPaint: {
            const c = getContext("2d")
            c.clearRect(0, 0, width, height)
            c.lineCap = "round"
            for (let i = 1; i < plan.count; i++) {
                const x = plan.px(i - 1), y = plan.py(i - 1), dx = plan.px(i) - x, dy = plan.py(i) - y
                c.beginPath()
                c.moveTo(x, y)
                c.bezierCurveTo(x + dx * 0.48, y, x + dx * 0.52, y + dy, x + dx, y + dy)
                c.lineWidth = 5
                c.strokeStyle = "#8c0b1022"
                c.setLineDash([])
                c.stroke()
                c.lineWidth = 2.3
                c.strokeStyle = plan.stops[i] <= plan.target ? "#ffdb95" : "#a2a4c8"
                c.setLineDash([3, 6])
                c.stroke()
            }
            c.setLineDash([])
        }
    }
    Repeater {
        model: plan.count
        AbstractButton {
            id: stop
            required property int index
            readonly property int floor: plan.stops[index] ?? 0
            readonly property bool end: floor === plan.target
            readonly property bool included: floor <= plan.target
            readonly property color tint: end ? Theme.gold : included ? Theme.cream : Theme.muted
            readonly property int diameter: floor === 0 ? 26 : plan.size + (end ? 5 : 0)
            objectName: "plan-stop-" + index
            x: plan.px(index) - width / 2
            y: plan.py(index) - diameter / 2
            width: Math.max(50, diameter + 6)
            height: diameter + 25
            text: floor ? floor + "F" : "…"
            enabled: plan.interactive && index > 0
            hoverEnabled: true
            focusPolicy: Qt.StrongFocus
            Accessible.name: "目标 " + floor + " 层"
            onClicked: plan.page.save({target: floor})
            HoverHandler { cursorShape: stop.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor }
            background: Item {}
            contentItem: Item {
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: stop.diameter; height: width; radius: width / 2
                    color: stop.end ? "#452f30" : "#e2111830"
                    border.width: stop.end ? 2 : 1
                    border.color: stop.visualFocus || stop.hovered ? "white" : stop.tint
                    scale: stop.hovered ? 1.08 : 1
                    Behavior on scale { NumberAnimation { duration: 100 } }
                    Rectangle {
                        visible: stop.end
                        anchors.fill: parent; anchors.margins: -4
                        radius: width / 2
                        color: "transparent"
                        border.color: "#b1ffc874"
                    }
                    Relic {
                        anchors.centerIn: parent
                        size: Math.round(parent.width * 0.75)
                        visible: stop.floor > 0
                        opacity: stop.included ? 1 : 0.55
                        name: stop.index === 0 ? "portal" : stop.end ? "peak" : "classic"
                    }
                    LabelText { visible: !stop.floor; text: "···"; anchors.centerIn: parent }
                    Rectangle {
                        y: parent.height + 5
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: caption.implicitWidth + 12; height: 20; radius: 4
                        color: "#d0111628"
                        visible: stop.floor > 0
                        LabelText {
                            id: caption
                            anchors.centerIn: parent
                            text: stop.text
                            font.family: "Segoe UI"; font.weight: Font.Bold; font.pixelSize: 13
                            color: stop.tint
                        }
                    }
                }
            }
        }
    }
}
