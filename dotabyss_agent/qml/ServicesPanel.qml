pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: panel
    required property var shell
    readonly property var app: shell.app
    readonly property bool writable: !app.modelProblem && !shell.busy
    spacing: 15

    Panel {
        Layout.fillWidth: true
        implicitHeight: 92
        RowLayout {
            anchors.fill: parent
            anchors.margins: 20
            spacing: 15
            IconTile { glyph: "screen"; tint: panel.app.bridgePort > 0 ? Theme.mint : Theme.amber; implicitHeight: 38 }
            ColumnLayout {
                spacing: 5
                Layout.fillWidth: true
                LabelText {
                    text: panel.app.bridgePort > 0 ? "游戏已连接" : panel.app.bridgePort === 0 ? "等待游戏连接" : "检测连接中…"
                    font.weight: Font.DemiBold; color: Theme.strong; font.pixelSize: 15
                }
                LabelText {
                    Layout.fillWidth: true
                    text: panel.app.bridgePort > 0 ? "DotAbyssBridge  ·  本机端口 " + panel.app.bridgePort
                        : "启动已安装 DotAbyssBridge 的游戏，工具会自动连接。"
                    color: Theme.muted; font.pixelSize: 13
                }
            }
            AppButton { text: "重新检测"; glyph: "reload"; small: true; onClicked: panel.app.probe() }
        }
    }
    Panel {
        Layout.fillWidth: true
        Layout.fillHeight: true
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 20
            spacing: 14
            RowLayout {
                Layout.fillWidth: true
                LabelText {
                    text: "模型服务"
                    font.pixelSize: 17; font.weight: Font.DemiBold; color: Theme.strong
                    Layout.fillWidth: true
                }
                AppButton {
                    objectName: "add-service"
                    text: "添加服务"; kind: "primary"; glyph: "plus"; small: true
                    enabled: panel.writable
                    onClicked: editor.show({})
                }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
            LabelText {
                Layout.fillWidth: true
                visible: panel.app.modelProblem !== "" || panel.shell.busy
                color: Theme.amber
                text: panel.app.modelProblem || "任务运行中，结束后可修改模型服务。"
                wrapMode: Text.Wrap
            }
            ListView {
                id: list
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                model: panel.app.services
                LabelText {
                    anchors.centerIn: parent
                    text: "暂未添加模型服务"
                    color: Theme.muted
                    visible: list.count === 0 && !panel.app.modelProblem
                }
                delegate: Item {
                    id: row
                    required property int index
                    required property var modelData
                    width: ListView.view.width
                    height: 85
                    RowLayout {
                        anchors.fill: parent
                        anchors.rightMargin: 5
                        spacing: 10
                        IconTile { glyph: "server"; tint: row.modelData.active ? Theme.mint : Theme.blue; Layout.rightMargin: 5 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            RowLayout {
                                spacing: 9
                                LabelText {
                                    text: row.modelData.name
                                    color: Theme.strong; font.weight: Font.DemiBold
                                    Layout.maximumWidth: panel.width / 4
                                }
                                LabelText {
                                    text: row.modelData.ready ? "已配置" : "未配置密钥"
                                    font.pixelSize: 12
                                    color: row.modelData.ready ? Theme.mint : Theme.muted
                                }
                            }
                            OverflowText {
                                Layout.fillWidth: true
                                text: row.modelData.model + "   ·   " + row.modelData.url
                                color: Theme.muted
                                font.pixelSize: 13
                            }
                        }
                        LabelText { text: "首选"; color: Theme.mint; font.pixelSize: 13; visible: row.modelData.active; Layout.rightMargin: 10 }
                        AppButton {
                            text: "设为首选"; small: true; kind: "quiet"
                            objectName: "pin-" + row.modelData.name
                            enabled: panel.writable; visible: !row.modelData.active
                            onClicked: {
                                let err = panel.app.updateService("activate", {name: row.modelData.name})
                                if (err) panel.shell.message(err)
                            }
                        }
                        AppButton {
                            objectName: "edit-" + row.modelData.name
                            text: "编辑"; small: true; glyph: "edit"; enabled: panel.writable
                            onClicked: editor.show(row.modelData)
                        }
                        AppButton {
                            objectName: "remove-" + row.modelData.name
                            glyph: "trash"; kind: "quiet"; small: true; tint: hovered ? Theme.red : Theme.muted
                            enabled: panel.writable; hint: "删除服务"; Accessible.name: hint
                            onClicked: {
                                remove.name = row.modelData.name
                                remove.open()
                            }
                        }
                    }
                    Rectangle { height: 1; width: parent.width; color: Theme.subtle; anchors.bottom: parent.bottom }
                }
            }
            LabelText {
                Layout.fillWidth: true
                font.pixelSize: 13; color: Theme.muted
                text: "支持兼容 OpenAI 的接口。密钥保存在本机的 .local 目录，请勿分享该目录。"
                wrapMode: Text.Wrap
            }
        }
    }
    ServiceSheet { id: editor; app: panel.app }
    Sheet {
        id: remove
        property string name: ""
        objectName: "remove-sheet"
        title: "删除模型服务"
        danger: true
        submitLabel: "删除"
        LabelText {
            Layout.fillWidth: true
            text: "确认删除 “" + remove.name + "” 和它保存在配置中的密钥？独立密钥文件和用量记录会保留。"
            wrapMode: Text.Wrap
        }
        onSubmitted: {
            let failure = panel.app.updateService("remove", {name: name})
            close()
            if (failure) panel.shell.message(failure)
        }
    }
}
