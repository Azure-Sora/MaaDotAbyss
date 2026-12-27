pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: graph
    required property var chart
    required property bool live
    readonly property var nodes: chart.nodes || []
    readonly property var visited: chart.visited || []
    readonly property var forecast: chart.plan || []
    readonly property int current: visited.length ? visited[visited.length - 1] : -1
    readonly property int size: Math.round(Math.min(33, (field.height - 8) / 5, width / 14))
    readonly property int edge: Math.max(19, Math.round(width * 0.05))
    readonly property var pictures: ({battle: "adventure_intercept", elite: "adventure_forces",
                                      boss: "classic", shop: "daily_pack", treasure: "claim_idle_reward"})
    function px(floor) {
        return Math.round(edge + (floor - chart.start) * (width - edge * 2) / 9)
    }
    function py(lane) {
        return Math.round((size + 6) / 2 + lane * (field.height - size - 6) / 8)
    }
    Item {
        id: field
        width: parent.width
        height: parent.height - 19
        Canvas {
            id: paths
            anchors.fill: parent
            property string graphId: JSON.stringify([graph.chart, width, height])
            onGraphIdChanged: requestPaint()
            onPaint: {
                const c = getContext("2d")
                c.clearRect(0, 0, width, height)
                const nodes = {}
                for (const n of graph.nodes) nodes[n.id] = n
                function connect(a, b) {
                    if (!a || !b) return
                    c.beginPath()
                    c.moveTo(graph.px(a.floor), graph.py(a.lane))
                    c.lineTo(graph.px(b.floor), graph.py(b.lane))
                    c.stroke()
                }
                c.lineWidth = 1.4
                c.strokeStyle = "#738b9fcb"
                for (const n of graph.nodes) for (const to of n.links) connect(n, nodes[to])
                c.lineCap = "round"
                c.lineWidth = 3
                c.strokeStyle = "#82efcf"
                for (let i = 1; i < graph.visited.length; i++) {
                    const a = nodes[graph.visited[i - 1]], b = nodes[graph.visited[i]]
                    if (a && b && b.floor === a.floor + 1) connect(a, b)
                }
                c.lineWidth = 2.5
                c.setLineDash([4, 4])
                c.strokeStyle = "#ffda84"
                let from = nodes[graph.current]
                for (const key of graph.forecast) {
                    const dest = nodes[key]
                    if (from && dest && from.links.includes(key)) connect(from, dest)
                    from = dest
                }
                c.setLineDash([])
            }
        }
        Repeater {
            model: graph.nodes.length
            Item {
                id: pin
                required property int index
                readonly property var node: graph.nodes[index] || ({})
                readonly property bool past: graph.visited.includes(node.id)
                readonly property bool planned: graph.forecast.includes(node.id)
                readonly property bool here: node.id === graph.current
                readonly property bool next: graph.forecast[0] === node.id
                readonly property color tint: past ? Theme.mint : planned ? Theme.gold : node.available ? Theme.blue : "#8797bb"
                readonly property string kind: node.kind || "unknown"
                objectName: "room-" + (node.id ?? 0)
                width: graph.size
                height: width
                x: graph.px(node.floor ?? 1) - width / 2
                y: graph.py(node.lane ?? 4) - height / 2
                Accessible.name: node.floor + " 层  " + Theme.room(kind)
                HoverHandler { id: over }
                Tip {
                    visible: over.hovered
                    text: pin.node.floor + "F  " + Theme.room(pin.kind)
                          + (pin.here && graph.live ? "  ·  当前" : pin.past ? "  ·  已进入"
                              : pin.next ? "  ·  下一间" : pin.planned ? "  ·  预计路线" : "")
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width - (pin.past || pin.planned || pin.kind === "boss" ? 1 : 3)
                    height: width
                    radius: width / 2
                    border.width: pin.past || pin.planned ? 2 : 1
                    border.color: pin.tint
                    color: pin.past ? "#164239" : pin.planned ? "#43303a" : "#151c33"
                    opacity: pin.planned || pin.past || over.hovered ? 1 : 0.85
                    scale: over.hovered ? 1.12 : 1
                    Rectangle {
                        anchors.fill: parent; anchors.margins: -3; radius: width / 2
                        border.color: pin.tint; color: "transparent"
                        visible: pin.here || (pin.next && graph.current < 0)
                    }
                    Relic {
                        visible: !!graph.pictures[pin.kind]
                        anchors.centerIn: parent; size: Math.max(12, Math.round(parent.width * 0.77))
                        name: graph.pictures[pin.kind] || "daily"
                    }
                    Glyph {
                        visible: pin.kind === "heal"
                        name: "heart"; size: Math.round(parent.width * 0.64); color: Theme.mint; solid: true
                        anchors.centerIn: parent
                    }
                    LabelText {
                        visible: pin.kind === "event" || pin.kind === "unknown"
                        text: pin.kind === "event" ? "?" : "·"; color: Theme.lilac
                        anchors.centerIn: parent
                        font.family: "Segoe UI"; font.pixelSize: Math.round(graph.size * 0.67); font.weight: Font.Bold
                    }
                }
            }
        }
    }
    Repeater {
        model: 10
        LabelText {
            required property int index
            readonly property int floor: (graph.chart.start ?? 1) + index
            x: graph.px(floor) - width / 2
            anchors.bottom: parent.bottom
            text: floor + "F"
            color: Math.floor(graph.current / 10) === floor ? Theme.mint : Theme.text
            font.family: "Segoe UI"
            font.pixelSize: 11
            font.weight: Font.DemiBold
        }
    }
}
