pragma Singleton
import QtQuick

QtObject {
    readonly property color base: "#101525"
    readonly property color rail: "#0e1322"
    readonly property color panel: "#1b2337"
    readonly property color raised: "#29334b"
    readonly property color hover: "#293650"
    readonly property color border: "#36425b"
    readonly property color subtle: "#2c374e"
    readonly property color outline: "#475774"
    readonly property color strong: "#f5f6ff"
    readonly property color text: "#cbd4e8"
    readonly property color muted: "#a1b0cb"
    readonly property color dim: "#7888a6"
    readonly property color gold: "#ffda91"
    readonly property color goldInk: "#41290b"
    readonly property color cream: "#fff3d7"
    readonly property color mint: "#75e5c0"
    readonly property color ink: "#112339"
    readonly property color selected: "#38323a"
    readonly property color amber: "#ffbf78"
    readonly property color red: "#ff979c"
    readonly property color blue: "#8abefc"
    readonly property color lilac: "#ceafff"
    readonly property int radius: 8
    readonly property var strategies: ["自动战斗", "崩坏连打"]
    readonly property var codes: [
        { id: "safe", name: "蓝", tint: "#76baff" },
        { id: "rush", name: "红", tint: "#ff888f" },
        { id: "impact", name: "黄", tint: "#f8ce6d" },
        { id: "risk", name: "紫", tint: "#c3a0f4" }
    ]

    function wash(color, a) {
        return Qt.rgba(color.r, color.g, color.b, a)
    }
    function statusText(status) {
        const labels = {
            done: "已完成", settled: "已结算", defeated: "战败", insurance: "等待决定",
            stopped: "已停止", incomplete: "已停止", blocked: "受阻", error: "出错",
            failed: "失败", rooms_exhausted: "达到上限", target_reached: "已到达",
            takeover: "等待接管", ended_early: "提前结算", no_candidates: "无路可走",
            running: "运行中"
        }
        return labels[status] || status || "—"
    }
    function statusColor(status) {
        if (["done", "settled", "running"].includes(status)) return mint
        if (["stopped", "incomplete"].includes(status)) return muted
        if (["failed", "defeated", "blocked", "error"].includes(status)) return red
        return amber
    }
    function elapsed(seconds) {
        const h = Math.floor(seconds / 3600)
        const two = n => String(n).padStart(2, "0")
        return (h ? two(h) + ":" : "") + two(Math.floor(seconds / 60) % 60) + ":" + two(seconds % 60)
    }
    function duration(seconds) {
        const m = Math.floor(seconds / 60)
        return (m ? m + " 分 " : "") + (seconds % 60) + " 秒"
    }
    function strategyIndex(key) { return key === "collapse" ? 1 : 0 }
    function strategyKey(i) { return i === 1 ? "collapse" : "auto" }
    function number(value) {
        return value == null ? "—" : String(value).replace(/\B(?=(\d{3})+(?!\d))/g, ",")
    }
    function scene(info, port) {
        if (port < 1) return port < 0 ? "连接中" : "游戏未连接"
        const scenes = {
            Home: "游戏主页", Title: "标题画面", TitleLoading: "加载中", Nether: "深渊地图",
            NetherTop: "深渊大厅", ExplorationBattle: "战斗中", ExplorarionNetherResult: "战斗结算",
            QuestSelect: "冒险", UnionRequest: "势力任务", Shop: "商店", DisasterTop: "迎击战",
            DisasterBattle: "迎击战中", DisasterResult: "迎击结算", IdleExploration: "探索队",
            Tavern: "酒馆", ExploreResult: "战斗结算"
        }
        return scenes[info.scene] || "游戏已连接"
    }
    function room(kind) {
        return ({battle: "普通战斗", elite: "精英战", boss: "首领战", treasure: "宝箱",
                 event: "事件", heal: "回复", shop: "商店"})[kind] || "未知房间"
    }
}
