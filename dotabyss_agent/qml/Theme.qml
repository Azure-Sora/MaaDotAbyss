pragma Singleton
import QtQuick

QtObject {
    readonly property color base: "#15191f"
    readonly property color rail: "#101419"
    readonly property color panel: "#1d232b"
    readonly property color raised: "#262d36"
    readonly property color hover: "#252d36"
    readonly property color border: "#303945"
    readonly property color subtle: "#2b333e"
    readonly property color strong: "#f1f5fa"
    readonly property color text: "#c2cdda"
    readonly property color muted: "#96a5b8"
    readonly property color dim: "#768598"
    readonly property color mint: "#78ecda"
    readonly property color ink: "#0c302d"
    readonly property color selected: "#1b3534"
    readonly property color amber: "#f6bc72"
    readonly property color red: "#ff9398"
    readonly property color blue: "#82baff"
    readonly property color lilac: "#bea4fc"
    readonly property int radius: 12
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
    function duration(seconds) {
        const m = Math.floor(seconds / 60)
        return (m ? m + " 分 " : "") + (seconds % 60) + " 秒"
    }
    function strategyIndex(key) { return key === "collapse" ? 1 : 0 }
    function strategyKey(i) { return i === 1 ? "collapse" : "auto" }
}
