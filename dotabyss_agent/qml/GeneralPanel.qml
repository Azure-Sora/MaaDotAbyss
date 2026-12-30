pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    readonly property var updater: shell.app.updater
    readonly property var status: updater.state
    readonly property string project: "https://github.com/Azure-Sora/MaaDotAbyss"
    signal models()
    spacing: shell.compact ? 10 : 15
    Panel {
        Layout.fillWidth: true
        implicitHeight: 92
        RowLayout {
            anchors.fill: parent
            anchors.margins: 20
            spacing: 15
            IconTile { glyph: "screen"; tint: page.shell.app.bridgePort > 0 ? Theme.mint : Theme.amber; implicitHeight: 38 }
            ColumnLayout {
                spacing: 5
                Layout.fillWidth: true
                LabelText {
                    text: page.shell.app.bridgePort > 0 ? "游戏已连接" : page.shell.app.bridgePort === 0 ? "等待游戏连接" : "检测连接中…"
                    font.weight: Font.DemiBold; color: Theme.strong; font.pixelSize: 15
                }
                LabelText {
                    Layout.fillWidth: true
                    text: page.shell.app.bridgePort > 0 ? "DotAbyssBridge  ·  本机端口 " + page.shell.app.bridgePort
                        : "启动已安装 DotAbyssBridge 的游戏，工具会自动连接。"
                    color: Theme.muted; font.pixelSize: 13
                }
            }
            AppButton { text: "重新检测"; glyph: "reload"; small: true; onClicked: page.shell.app.probe() }
        }
    }
    Panel {
        Layout.fillWidth: true
        implicitHeight: page.shell.compact ? 126 : 144
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 20
            spacing: 8
            RowLayout {
                Layout.fillWidth: true
                spacing: 15
                IconTile { glyph: "codes"; tint: Theme.gold; implicitHeight: 38 }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 5
                    LabelText {
                        text: "软件更新    " + page.status.current
                        font.weight: Font.DemiBold; color: Theme.strong; font.pixelSize: 15
                    }
                    LabelText {
                        Layout.fillWidth: true
                        objectName: "update-status"
                        text: page.status.message
                        color: ["error", "failed"].includes(page.status.phase) ? Theme.amber :
                               page.status.tag ? Theme.mint : Theme.muted
                        font.pixelSize: 13
                    }
                }
                AppButton {
                    objectName: "show-update"
                    visible: !!page.status.tag
                    text: page.status.phase === "saved" ? "查看下载" : "查看更新"
                    kind: "primary"; small: true
                    onClicked: page.shell.showUpdate()
                }
                AppButton {
                    objectName: "check-update"
                    text: page.status.phase === "checking" ? "检查中…" : "检查更新"
                    enabled: !["checking", "downloading", "verifying", "installing"].includes(page.status.phase)
                    glyph: "reload"; small: true
                    onClicked: page.updater.check()
                }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.subtle }
            RowLayout {
                Layout.fillWidth: true
                AbstractButton {
                    id: autoCheck
                    objectName: "auto-update"
                    text: "启动时自动检查更新"
                    hoverEnabled: true
                    onClicked: page.updater.setAuto(!page.status.auto)
                    contentItem: RowLayout {
                        spacing: 9
                        CheckMark { selected: page.status.auto; highlight: autoCheck.hovered || autoCheck.visualFocus }
                        LabelText { text: autoCheck.text; font.pixelSize: 13 }
                    }
                }
                Item { Layout.fillWidth: true }
                LabelText { text: "GitHub  /  gh-proxy.com"; font.pixelSize: 12; color: Theme.muted }
            }
        }
    }
    Panel {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 122
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 20
            spacing: 6
            RowLayout {
                spacing: 8
                Diamond { size: 5; color: Theme.gold }
                LabelText { text: "关于"; font.pixelSize: 15; color: Theme.strong; font.weight: Font.DemiBold }
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 12
                Image {
                    source: "../../packaging/icon.png"; sourceSize.width: 128
                    Layout.preferredWidth: page.shell.compact ? 46 : 62
                    Layout.preferredHeight: Layout.preferredWidth
                    fillMode: Image.PreserveAspectFit; mipmap: true
                }
                ColumnLayout {
                    spacing: 5
                    Layout.fillWidth: true
                    RowLayout {
                        spacing: 10
                        LabelText {
                            objectName: "about-title"
                            text: "MaaDotAbyss"
                            font.pixelSize: 19; font.weight: Font.Bold; color: Theme.cream
                        }
                        LabelText { text: page.status.current; color: Theme.muted; font.pixelSize: 13 }
                    }
                    LabelText {
                        Layout.fillWidth: true
                        text: "Azure-Sora   ·   AGPL-3.0   ·   MaaFramework 5.12.3"
                        font.pixelSize: 12; color: Theme.muted
                    }
                }
                AppButton { text: "项目主页"; small: true; onClicked: Qt.openUrlExternally(page.project) }
                AppButton { text: "反馈问题"; small: true; onClicked: Qt.openUrlExternally(page.project + "/issues") }
            }
            LabelText {
                visible: !page.shell.compact
                Layout.fillWidth: true; font.pixelSize: 13; color: Theme.muted
                text: "非官方日常与深渊助手。自动化操作存在账号风险，请自行评估后使用。"
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Item { Layout.fillWidth: true }
        AppButton {
            objectName: "model-settings"
            text: "模型设置"; glyph: "right"; trailing: true; kind: "quiet"; small: true
            tint: Theme.muted; hint: "模型服务与用量统计"
            onClicked: page.models()
        }
    }
}
