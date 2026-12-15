import QtQuick

// A static mark so the panel stays quiet when the fan is running.
Canvas {
    id: icon
    required property color ink
    onInkChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        const c = getContext("2d")
        c.reset()
        c.translate(width / 2, height / 2)
        const scale = Math.min(width, height) / 48
        c.scale(scale, scale)
        c.fillStyle = ink
        c.beginPath()
        c.arc(0, 0, 4.8, 0, Math.PI * 2)
        c.fill()
        for (let i = 0; i < 5; i++) {
            c.beginPath()
            c.moveTo(-2, -7)
            c.bezierCurveTo(-3, -18, 8, -27, 16, -16)
            c.bezierCurveTo(20, -9, 15, -12, 5, -5)
            c.quadraticCurveTo(2, -7, -2, -7)
            c.fill()
            c.rotate(2 * Math.PI / 5)
        }
    }
}
