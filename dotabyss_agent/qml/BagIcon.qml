pragma ComponentBehavior: Bound
import QtQuick

Canvas {
    id: icon
    required property string tier
    implicitWidth: 44; implicitHeight: 44
    onTierChanged: requestPaint()
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        const palette = {
            "红": ["#ffb1c8", "#f34270", "#a51c4c", "#531435"],
            "金": ["#ffe7a3", "#f5a62f", "#b45618", "#5a2a1f"],
            "紫": ["#f3caff", "#b56aff", "#6b35ad", "#39195d"],
            "普通": ["#d6e4ff", "#83a0cb", "#415988", "#182c52"]
        }
        const colors = (palette[tier] || ["#cfdded","#8191a5","#425067","#263246"])
                       .concat(["#f4fcff", "#9ed6fc"])
        const pixels = [
            "   11111111   ",
            "   12444431   ",
            "    122331    ",
            "    111111    ",
            "   12222331   ",
            "  1215555331  ",
            "  2135446532  ",
            " 123344563332 ",
            " 123345633332 ",
            " 123344443332 ",
            "  2333563332  ",
            "  2333444432  ",
            "   23333332   ",
            "    222222    "]
        const d = Math.floor(Math.min(width, height)/14)
        const ox = Math.floor((width-14*d)/2), oy = Math.floor((height-14*d)/2)
        pixels.forEach((row,y) => {
            for (let x=0;x<row.length;x++) if (row[x] !== " ") {
                ctx.fillStyle = colors[Number(row[x])-1]
                ctx.fillRect(ox+x*d,oy+y*d,d,d)
            }
        })
    }
}
