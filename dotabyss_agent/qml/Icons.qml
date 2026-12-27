pragma Singleton
import QtQuick

QtObject {
    // relics.png 以 4 × 4 排列。按任务 ID 查找，不依赖清单当前的顺序。
    readonly property var sprites: ({
        claim_idle_reward: 0, claim_gifts: 1, adventure_forces: 2, adventure_intercept: 3,
        expedition: 4, daily_pack: 5, tavern: 6, claim_missions: 7,
        peak: 8, collapse: 9, portal: 10, codes: 11,
        settings: 12, daily: 13, refresh: 14, classic: 15
    })
    readonly property var paths: ({
        bolt: "M14 2 4 14h7l-1 8 10-12h-7Z",
        gem: "M6 4h12l4 6-10 11L2 10Z M2 10h20M9 10l3-6 3 6-3 11Z",
        ticket: "M2 5h20v5a2 2 0 0 0 0 4v5H2v-5a2 2 0 0 0 0-4Z M15 6v2 M15 11v2 M15 16v2",
        clock: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 6v6l4 2",
        map: "M2 5l7-3 6 3 7-3v17l-7 3-6-3-7 3Z M9 2v17M15 5v17",
        heart: "M12 21 4 13C-2 5 7 1 12 6c5-5 14-1 8 7Z",
        expand: "M4 10V4h6 M14 4h6v6 M20 14v6h-6 M10 20H4v-6",
        coin: "M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20 M12 6l4 6-4 6-4-6Z",
        erosion: "M12 2C9 7 4 11 4 14a8 8 0 0 0 16 0c0-3-5-7-8-12ZM9 10c0 2 6 2 6 5 0 4-6 3-6 0",
        key: "M16 2a6 6 0 1 0 0 12 6 6 0 1 0 0-12 M12 12 3 21H2v-4l2-2h3v-3l3-3 M17 6h.5",
        fallen: "M12 21 4 13C-2 5 7 1 11 5l1 1 1-1c4-4 13 0 7 8Z M14 5l-4 6h4l-3 5",
        slots: "M9 7h12v14H9ZM6 18H3V3h13v1M15 10l3 4-3 4-3-4Z",
        play: "M5 3.8Q5 2 7 3l14 8q1.5 1 0 2L7 21q-2 1-2-.8Z",
        stop: "M5 5h14v14H5Z",
        check: "M4 12l5 5L20 6",
        plus: "M5 12h14 M12 5v14",
        minus: "M5 12h14",
        down: "M6 9l6 6 6-6",
        right: "M9 5l7 7-7 7",
        close: "M5 5l14 14 M19 5 5 19",
        info: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 11v6 M12 7v.5",
        save: "M3 4q0-1 1-1h12l5 5v12q0 1-1 1H4q-1 0-1-1Z M7 3v6h9V3 M7 21v-7h10v7",
        copy: "M9 9h12v12H9Z M15 5V3H3v12h2",
        screen: "M2 4h20v13H2Z M8 21h8 M12 17v4",
        edit: "M16 4l4 4 M4 20l1-5L17 3q1-1 2 0l2 2q1 1 0 2L9 19Z M13 21h8",
        trash: "M3 6h18 M9 6V3h6v3 M5 6l1 15h12l1-15 M10 10v7 M14 10v7",
        server: "M3 3h18v7H3Z M3 14h18v7H3Z M7 6.5h.5 M7 17.5h.5",
        reload: "M20 10a8.5 8.5 0 1 0-1 7 M21 4v7h-7"
    })
}
