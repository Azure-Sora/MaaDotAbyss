pragma Singleton
import QtQuick

QtObject {
    // quests.png 和 status.png 各四行，以任务 ID / 含义查找，不依赖清单顺序。
    readonly property var sprites: ({
        claim_idle_reward: 0, claim_gifts: 1, adventure_forces: 2, adventure_intercept: 3,
        expedition: 4, daily_pack: 5, tavern: 6, claim_missions: 7,
        peak: 8, collapse: 9, strategies: 9, portal: 10, codes: 11,
        settings: 12, daily: 13, refresh: 14, classic: 15,
        stamina: 16, gem: 17, coin: 18, ticket: 19,
        key: 20, erosion: 21, fallen: 22, heal: 23,
        map: 24, elite: 25, event: 26, shop: 27,
        history: 28, resume: 29, screen: 30, server: 31
    })
    readonly property var paths: ({
        clock: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 6v6l4 2",
        map: "M2 5l7-3 6 3 7-3v17l-7 3-6-3-7 3Z M9 2v17M15 5v17",
        expand: "M4 10V4h6 M14 4h6v6 M20 14v6h-6 M10 20H4v-6",
        play: "M5 3.8Q5 2 7 3l14 8q1.5 1 0 2L7 21q-2 1-2-.8Z",
        stop: "M5 5h14v14H5Z",
        check: "M4 12l5 5L20 6",
        plus: "M5 12h14 M12 5v14",
        minus: "M5 12h14",
        down: "M6 9l6 6 6-6",
        up: "M6 15l6-6 6 6",
        left: "M15 5l-7 7 7 7",
        right: "M9 5l7 7-7 7",
        close: "M5 5l14 14 M19 5 5 19",
        info: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 11v6 M12 7v.5",
        copy: "M9 9h12v12H9Z M15 5V3H3v12h2",
        screen: "M2 4h20v13H2Z M8 21h8 M12 17v4",
        edit: "M16 4l4 4 M4 20l1-5L17 3q1-1 2 0l2 2q1 1 0 2L9 19Z M13 21h8",
        trash: "M3 6h18 M9 6V3h6v3 M5 6l1 15h12l1-15 M10 10v7 M14 10v7",
        reload: "M20 10a8.5 8.5 0 1 0-1 7 M21 4v7h-7"
    })
}
