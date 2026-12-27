import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Sheet {
    id: sheet
    required property var page
    readonly property var services: page.app.services
    readonly property var names: services.map(s => s.name)
    readonly property string selectedName: names[provider.currentIndex - 1] || ""
    readonly property bool missingKey: provider.currentIndex > 0 && !services[provider.currentIndex - 1]?.ready
    objectName: "advanced-sheet"
    title: "更多设置"
    width: 484
    RowLayout {
        Layout.fillWidth: true
        LabelText { Layout.fillWidth: true; text: "本次最多推进的房间数" }
        Stepper { id: rooms; objectName: "room-limit"; to: sheet.page.old ? 200 : 30; Accessible.name: "房间上限" }
    }
    RowLayout {
        Layout.fillWidth: true
        LabelText { Layout.fillWidth: true; text: "持码格数上限" }
        Stepper { id: slots; objectName: "code-limit"; to: sheet.page.old ? 99 : 10; Accessible.name: "持码格数" }
    }
    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border; Layout.topMargin: 6; Layout.bottomMargin: 6 }
    RowLayout {
        Layout.fillWidth: true
        LabelText { Layout.fillWidth: true; text: "辅助识别" }
        Picker {
            id: provider
            objectName: "provider"
            Accessible.name: "辅助识别模型"
            implicitWidth: 212
            model: ["仅本地识别"].concat(sheet.services.map(s => s.name + (s.active ? "（首选）" : "")))
            onActivated: rescue.checked = false
        }
    }
    LabelText {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: sheet.missingKey ? "未配置密钥，将使用本地识别。可在设置中编辑模型服务。"
            : provider.currentIndex > 0 ? "需要复核时会向该服务发送游戏画面，可能产生模型费用。"
            : "使用本地规则，无需配置模型，也不会发送游戏画面。"
        color: sheet.missingKey ? Theme.amber : Theme.muted
        font.pixelSize: 13
    }
    AbstractButton {
        id: rescue
        objectName: "rescue"
        text: "卡住时允许模型点击按钮或尝试跳过浮层"
        checkable: true
        focusPolicy: Qt.StrongFocus
        enabled: !!sheet.selectedName && !sheet.missingKey
        opacity: enabled ? 1 : 0.5
        Accessible.role: Accessible.CheckBox
        Layout.fillWidth: true
        implicitHeight: 36
        contentItem: RowLayout {
            spacing: 10
            CheckMark { selected: rescue.checked; border.color: rescue.visualFocus || selected ? Theme.mint : "#657487" }
            LabelText { text: rescue.text; color: Theme.text; Layout.fillWidth: true }
        }
    }
    LabelText {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        visible: rescue.checked
        text: "将额外发送界面按钮和文本。模型可能判断错误，请留意游戏进度。"
        font.pixelSize: 13
        color: Theme.amber
    }
    onAboutToShow: {
        rooms.value = page.cfg.max_rooms
        slots.value = page.cfg.carry_cap
        provider.currentIndex = names.indexOf(page.cfg.provider) + 1
        rescue.checked = rescue.enabled && page.cfg.allow_rescue
    }
    onSubmitted: {
        if (page.save({max_rooms: rooms.value, carry_cap: slots.value,
                       provider: selectedName, allow_rescue: rescue.enabled && rescue.checked})) close()
    }
}
