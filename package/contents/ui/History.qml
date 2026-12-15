import QtQuick
import org.kde.kirigami as Kirigami

Canvas {
    id: chart
    required property var samples
    readonly property color ink: Kirigami.Theme.highlightColor
    readonly property color grid: Kirigami.Theme.textColor
    onSamplesChanged: requestPaint()
    onInkChanged: requestPaint()
    onGridChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        const c = getContext("2d")
        c.reset()
        c.lineWidth = 1
        c.strokeStyle = Qt.alpha(grid, 0.13)
        const h = height - 4
        for (let i = 0; i <= 2; i++) {
            const y = Math.floor(2 + h * i / 2) + 0.5
            c.beginPath()
            c.moveTo(0, y)
            c.lineTo(width, y)
            c.stroke()
        }
        // Samples are [seconds before now, percent]. Leave actual gaps blank.
        const fill = c.createLinearGradient(0, 0, 0, height)
        fill.addColorStop(0, Qt.alpha(ink, 0.40))
        fill.addColorStop(1, Qt.alpha(ink, 0.04))
        c.fillStyle = fill
        c.strokeStyle = ink
        c.lineWidth = 2
        c.lineJoin = "round"
        let start = 0
        let last = 0
        for (let i = 0; i < samples.length; i++) {
            const x = width * (1 - samples[i][0] / 600)
            const y = 2 + h * (1 - samples[i][1] / 100)
            if (i === 0 || samples[i-1][0] - samples[i][0] > 2.5) {
                c.beginPath()
                c.moveTo(x, y)
                start = x
            } else {
                c.lineTo(x, last)
                c.lineTo(x, y)
            }
            last = y
            if (i === samples.length - 1 || samples[i][0] - samples[i+1][0] > 2.5) {
                c.stroke()
                c.lineTo(x, height)
                c.lineTo(start, height)
                c.closePath()
                c.fill()
            }
        }
    }
}
