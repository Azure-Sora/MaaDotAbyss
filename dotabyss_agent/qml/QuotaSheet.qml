pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

Sheet {
    id: sheet
    required property var page
    objectName: "quota-sheet"
    title: page.old ? "各色代码数量" : "各色代码总等级"
    LabelText {
        Layout.fillWidth: true
        text: sheet.page.old ? "按配额优先补足缺少的颜色。设为 0 表示不主动追求该颜色。"
            : "每次升级都计入目标，同名代码只占一格。蓝紫、红黄互相抵消 Combo，目标仍按各色总等级计算。"
        wrapMode: Text.Wrap
        font.pixelSize: 13
        color: Theme.muted
    }
    Repeater {
        id: quotas
        model: Theme.codes
        delegate: CodeRow {}
    }
    component CodeRow: RowLayout {
        id: row
        required property var modelData
        property alias value: step.value
        Layout.fillWidth: true
        spacing: 10
        Rectangle { implicitWidth: 10; implicitHeight: 10; radius: 5; color: row.modelData.tint }
        LabelText { Layout.fillWidth: true; text: row.modelData.name + "色代码"; color: Theme.strong }
        Stepper {
            id: step
            objectName: "quota-" + row.modelData.id
            Accessible.name: row.modelData.name + "色代码"
            from: 0
            to: sheet.page.old ? 99 : 30
        }
    }
    onAboutToShow: {
        for (let i = 0; i < quotas.count; ++i) {
            const row = quotas.itemAt(i) as CodeRow
            row.value = page.cfg.quota[row.modelData.id]
        }
    }
    onSubmitted: {
        let result = {}
        for (let i = 0; i < quotas.count; ++i) {
            const row = quotas.itemAt(i) as CodeRow
            result[row.modelData.id] = row.value
        }
        if (page.save({quota: result})) close()
    }
}
