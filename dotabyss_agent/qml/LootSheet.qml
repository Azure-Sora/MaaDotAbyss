pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Sheet {
    id: sheet
    required property var content
    readonly property var stats: content.stats
    readonly property var report: content.report
    readonly property string entries: visible ? JSON.stringify([report.returned, content.loot, stats.levels]) : ""
    readonly property var rows: {
        if (!visible) return []
        const [returned, loot, levels] = JSON.parse(entries || "[null,[],null]")
        const list = []
        for (const [key, count] of Object.entries(returned || ({})))
            list.push({sprite: "portal", title: key, value: "结算带回 " + count + " 格"})
        for (const item of loot.reverse().sort((a, b) => b.floor - a.floor)) {
            let purchase = item.source === "purchase"
            let debuff = item.source === "debuff"
            list.push({sprite: purchase ? "daily_pack" : debuff ? "collapse" : "claim_idle_reward",
                       title: item.floor + "F   " + item.name,
                       value: purchase ? item.price + " 深渊币" : debuff ? "侵蚀效果" : "掉落 " + item.count + " 格",
                       detail: item.description || ""})
        }
        for (const [key, level] of Object.entries(levels || ({})))
            list.push({sprite: "codes", title: key, value: "Lv. " + level})
        return list
    }
    objectName: "loot-sheet"
    width: 485
    title: content.board.page.live ? "本次探索明细" : "上次探索明细"
    submitLabel: ""
    LabelText {
        Layout.fillWidth: true
        text: "已战斗 " + (sheet.report.fights || 0) + " 场   ·   " + (sheet.report.custom ? "连锁 " : "崩坏 ")
            + (sheet.report.casts || 0)
            + " 次   ·   已寄送 " + (sheet.report.sent || 0) + " 件"
            + (sheet.report.score != null ? "   ·   得分 " + sheet.report.score : "")
        color: Theme.gold
    }
    LabelText {
        Layout.fillWidth: true
        text: "持码 " + (sheet.stats.slots ?? "—") + " / " + (sheet.stats.cap ?? "—") +
              (sheet.content.board.page.old ? "    ·    各色数量" : "    ·    各色总等级 / Combo")
    }
    RowLayout {
        Layout.fillWidth: true
        Repeater {
            model: Theme.codes
            RowLayout {
                required property var modelData
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                CodeGem { tint: parent.modelData.tint }
                LabelText {
                    text: parent.modelData.name + " " + ((sheet.stats.colors || ({}))[parent.modelData.id] ?? "—")
                        + (sheet.content.board.page.old ? "" : " / " + ((sheet.stats.combo || ({}))[parent.modelData.id] ?? "—"))
                }
                Item { Layout.fillWidth: true }
            }
        }
    }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
    ListView {
        id: list
        objectName: "loot-rows"
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(260, Math.max(68, contentHeight))
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: sheet.rows
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        LabelText {
            visible: !list.count
            anchors.centerIn: parent
            text: "还没有读到掉落、购买或代码"
            color: Theme.muted
        }
        delegate: ColumnLayout {
            id: row
            required property var modelData
            width: list.width - 16
            spacing: 0
            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: 38
                spacing: 9
                Relic { name: row.modelData.sprite; size: 23 }
                OverflowText { Layout.fillWidth: true; text: row.modelData.title; font.pixelSize: 13 }
                LabelText { text: row.modelData.value; color: Theme.cream; font.pixelSize: 13 }
            }
            LabelText {
                visible: !!row.modelData.detail
                Layout.fillWidth: true; Layout.leftMargin: 32
                wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 12
                text: row.modelData.detail || ""
            }
        }
    }
    LabelText {
        Layout.fillWidth: true
        text: "只统计画面中已识别的物品格。掉落、购买、寄送与结算分别展示。"
        wrapMode: Text.Wrap
        color: Theme.muted; font.pixelSize: 12
    }
}
