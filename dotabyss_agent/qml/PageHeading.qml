pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

Item {
    id: heading
    required property var shell
    required property string title
    required property string subtitle
    default property alias actions: actions.data
    readonly property bool compact: shell.compact || shell.banner.slim
    readonly property color accent: shell.banner.accent
    readonly property bool light: shell.banner.light
    readonly property string chapter: ({
        daily: "DAILY QUESTS", refresh: "ABYSS", classic: "LEGACY ABYSS",
        history: "ACTIVITY LOG", settings: "SETTINGS", strategies: "BATTLE STRATEGY"
    })[shell.pageKey]
    Layout.fillWidth: true
    Layout.preferredHeight: shell.banner.height
    Layout.bottomMargin: compact ? 11 : 17

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 4
        spacing: 14
        ColumnLayout {
            Layout.fillWidth: true
            spacing: heading.compact ? 3 : 6
            RowLayout {
                spacing: 9
                Diamond { size: 5; color: heading.accent }
                LabelText {
                    font.family: "Segoe UI"
                    font.weight: Font.Bold
                    font.pixelSize: 11
                    font.letterSpacing: 2.1
                    text: heading.chapter
                    color: heading.accent
                }
                Rectangle {
                    implicitWidth: 37
                    implicitHeight: 1
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: heading.accent }
                        GradientStop { position: 1; color: "transparent" }
                    }
                }
            }
            LabelText {
                Layout.fillWidth: true
                text: heading.title
                font.pixelSize: heading.compact ? 26 : 31
                font.letterSpacing: 1
                font.weight: Font.Bold
                color: heading.light ? "#1c2d49" : "#fff9eb"
                style: heading.light ? Text.Normal : Text.Raised
                styleColor: "#0b1020"
            }
            LabelText {
                Layout.fillWidth: true
                objectName: "heading-subtitle"
                text: heading.subtitle
                font.pixelSize: 13
                color: heading.light ? "#344966" : "#e2e8f9"
                style: heading.light ? Text.Normal : Text.Raised
                styleColor: "#0b1020"
            }
        }
        RowLayout { id: actions }
    }
}
