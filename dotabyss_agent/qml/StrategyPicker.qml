import QtQuick

Picker {
    id: picker
    required property var app
    required property string selected
    signal chosen(string key)
    readonly property var choices: app.strategies
    model: choices.map(s => s.name)
    currentIndex: choices.findIndex(s => s.id === selected)
    displayText: currentIndex < 0 ? "策略缺失" : currentText
    menuWidth: Math.max(width, Math.min(336, 48 + Math.max(...model.map(s => s.length)) * 14))
    onActivated: function(i) { if (i >= 0) chosen(choices[i].id) }
    Tip { text: picker.displayText; visible: picker.hovered && !picker.down && picker.contentItem.truncated }
}
