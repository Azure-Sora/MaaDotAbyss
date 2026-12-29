import QtQuick

Item {
    id: gem
    required property string gemId
    property int size: 36
    readonly property bool ready: icon.status === Image.Ready
    implicitWidth: size
    implicitHeight: size
    Image {
        id: icon
        anchors.centerIn: parent
        // 虚空和活力两张 152px 原图透明留白较大，对齐水晶主体的视觉尺寸。
        width: gem.size * (gem.gemId === "void" ? 1.40 : gem.gemId === "vigor" ? 1.20 : 1)
        height: width
        fillMode: Image.PreserveAspectFit
        source: "../assets/crystals/" + gem.gemId + ".png"
        mipmap: true
    }
}
