pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Sheet {
    id: form
    required property var app
    property bool editing: false
    property bool requesting: false
    property int serial: 0
    property var found: []
    property string error: ""
    objectName: "service-sheet"
    width: 508
    title: editing ? "编辑模型服务" : "添加模型服务"
    canSubmit: !!name.text.trim() && !!endpoint.text.trim() && !!modelId.text.trim() && !requesting
    function resetDiscovery() {
        serial++
        requesting = false
        found = []
        error = ""
    }
    function show(row) {
        resetDiscovery()
        editing = !!row.name
        name.text = row.name || ""
        endpoint.text = row.url || ""
        key.clear()
        modelId.text = row.model || ""
        open()
        if (editing) modelId.forceActiveFocus()
        else name.forceActiveFocus()
    }
    onClosed: {
        resetDiscovery()
        key.clear()
    }
    onSubmitted: {
        error = app.updateService(editing ? "edit" : "add", {
            name: name.text.trim(), url: endpoint.text.trim(), model: modelId.text.trim(), key: key.text
        })
        if (!error) close()
    }
    Connections {
        target: form.app
        function onDiscovered(serial, models, error) {
            if (serial !== form.serial || !form.visible) return
            form.requesting = false
            form.error = error
            form.found = models
            if (models.length) {
                choices.currentIndex = models.indexOf(modelId.text)
                if (models.length === 1 && !modelId.text) modelId.text = models[0]
            }
        }
    }
    component FormLabel: LabelText {
        font.pixelSize: 13
        color: Theme.text
        Layout.bottomMargin: -5
    }
    FormLabel { text: "名称" }
    Field {
        id: name
        objectName: "service-name"; Layout.fillWidth: true
        placeholderText: "便于识别的服务名称"
        readOnly: form.editing
        Accessible.name: "服务名"
    }
    FormLabel { text: "服务地址" }
    Field {
        id: endpoint
        objectName: "service-url"; Layout.fillWidth: true
        placeholderText: "https://example.com/v1"
        Accessible.name: "服务地址"
        onTextEdited: form.resetDiscovery()
    }
    FormLabel { text: "API Key" }
    Field {
        id: key
        objectName: "service-key"; Layout.fillWidth: true
        echoMode: TextInput.Password
        placeholderText: form.editing ? "不更换地址时留空沿用原密钥" : "本地免密服务可填写 EMPTY"
        Accessible.name: "API Key"
        onTextEdited: form.resetDiscovery()
    }
    FormLabel { text: "模型名" }
    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        Field {
            id: modelId
            objectName: "service-model"; Layout.fillWidth: true
            placeholderText: "手动输入或获取模型列表"
            Accessible.name: "模型名"
            onAccepted: if (form.canSubmit) form.submitted()
        }
        AppButton {
            objectName: "discover-models"
            text: form.requesting ? "获取中…" : "获取列表"
            small: true
            implicitHeight: 37
            enabled: !!endpoint.text.trim() && (!!key.text || form.editing) && !form.requesting
            onClicked: {
                form.resetDiscovery()
                form.requesting = true
                form.app.discover(form.serial, form.editing ? name.text : "", endpoint.text.trim(), key.text)
            }
        }
    }
    Picker {
        id: choices
        objectName: "discovered-models"
        Layout.fillWidth: true
        visible: form.found.length > 0
        Accessible.name: "可用模型"
        displayText: currentIndex >= 0 ? currentText : "从 " + form.found.length + " 个可用模型中选择"
        model: form.found
        onActivated: modelId.text = currentText
    }
    LabelText {
        Layout.fillWidth: true
        font.pixelSize: 13
        text: form.error || "密钥将以明文保存在本机，获取列表会请求上方的服务地址。"
        color: form.error ? Theme.red : Theme.muted
        wrapMode: Text.Wrap
    }
}
