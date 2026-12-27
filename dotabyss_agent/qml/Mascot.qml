pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

AbstractButton {
    id: mascot
    required property bool working
    objectName: "mascot"
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    text: motion.name + "，点击切换动作"
    Accessible.name: text
    onClicked: nextAction()
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    Tip { visible: mascot.hovered; text: mascot.text }

    // 每张图上排空闲、下排工作。帧表中的每一项为 [列号, 停留毫秒]。
    readonly property var sheets: [
        {
            file: "alicia-errands.png",
            idle: { name: "喝茶", laps: 4, frames: [[0, 1350], [1, 300], [2, 860], [1, 240], [3, 720]] },
            busy: { name: "送信", laps: 21, frames: [[0, 130], [1, 115], [2, 130], [3, 115]] }
        },
        {
            file: "alicia-desk.png",
            idle: { name: "摸摸小猫", laps: 4, frames: [[0, 720], [1, 240], [2, 850], [1, 260], [3, 840]] },
            busy: { name: "伏案写字", laps: 7, frames: [[0, 260], [1, 170], [2, 185], [1, 155], [2, 190], [3, 550]] }
        },
        {
            file: "alicia-magic.png",
            idle: { name: "抱书打盹", laps: 3, frames: [[0, 650], [1, 420], [2, 960], [3, 1450], [2, 960], [1, 300]] },
            busy: { name: "水晶充能", laps: 6, frames: [[0, 370], [1, 220], [2, 240], [3, 590], [2, 230], [1, 220]] }
        },
        {
            file: "alicia-treasure.png",
            idle: { name: "挥手问好", laps: 4, frames: [[0, 1480], [1, 280], [2, 240], [3, 380], [2, 240], [3, 380], [1, 280]] },
            busy: { name: "清点战利品", laps: 6, frames: [[0, 380], [1, 390], [2, 260], [3, 660], [2, 200]] }
        }
    ]
    property int sheet: 0
    property int step: 0
    property int lap: 0
    readonly property var motion: working ? sheets[sheet].busy : sheets[sheet].idle
    readonly property var pose: motion.frames[step] || motion.frames[0]
    readonly property bool ready: sprites.count === sheets.length
                                  && sheets.every((s, i) => (sprites.itemAt(i) as Image)?.status === Image.Ready)
    readonly property bool animating: ready && visible && Window.visibility !== Window.Hidden
                                      && Window.visibility !== Window.Minimized

    // 两种状态分别随机抽取，播完一轮后再放回，跨轮也不重复上个动作。
    readonly property var idlePool: ({ left: [], last: -1 })
    readonly property var workPool: ({ left: [], last: -1 })
    function nextAction() {
        const pool = working ? workPool : idlePool
        if (!pool.left.length) {
            for (let i = 0; i < sheets.length; ++i) pool.left.push(i)
        }
        let pick = Math.floor(Math.random() * pool.left.length)
        if (pool.left[pick] === pool.last && pool.left.length > 1)
            pick = (pick + 1 + Math.floor(Math.random() * (pool.left.length - 1))) % pool.left.length
        step = 0
        lap = 0
        sheet = pool.left.splice(pick, 1)[0]
        pool.last = sheet
        if (animating) clock.restart()
    }
    function advance() {
        step = (step + 1) % motion.frames.length
        if (step !== 0) return
        if (++lap >= motion.laps) nextAction()
    }
    Component.onCompleted: nextAction()
    onWorkingChanged: if (idlePool.last >= 0 || workPool.last >= 0) nextAction()
    Timer {
        id: clock
        running: mascot.animating
        interval: mascot.pose[1]
        repeat: true
        onTriggered: mascot.advance()
    }

    background: Rectangle {
        color: "transparent"
        border.color: mascot.visualFocus ? Theme.gold : "transparent"
        radius: Theme.radius
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.round(parent.width * 0.72)
            height: width
            y: Math.round(parent.height * 0.87)
            radius: width / 2
            color: mascot.working ? "#353450" : "#242e49"
            transform: Scale { yScale: 0.11 }
        }
    }
    contentItem: Item {
        clip: true
        Repeater {
            id: sprites
            model: mascot.sheets
            Image {
                required property int index
                required property var modelData
                source: "../assets/ui/" + modelData.file
                asynchronous: true
                sourceSize.width: 1024
                visible: index === mascot.sheet
                width: mascot.width * 4
                height: mascot.height * 2
                x: -mascot.pose[0] * mascot.width
                y: mascot.working ? -mascot.height : 0
            }
        }
    }
}
