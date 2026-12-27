import QtQuick

Diamond {
    id: gem
    required property color tint
    size: 10
    border.color: Qt.lighter(tint, 1.1)
    gradient: Gradient {
        GradientStop { position: 0; color: Qt.lighter(gem.tint, 1.3) }
        GradientStop { position: 0.48; color: gem.tint }
        GradientStop { position: 0.5; color: Qt.darker(gem.tint, 1.25) }
        GradientStop { position: 1; color: Qt.darker(gem.tint, 1.6) }
    }
}
