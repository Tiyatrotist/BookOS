import QtQuick 2.15

// Vector icons drawn once on a Canvas; the software scene graph has no icon
// theme guarantee, so the Text fallback shows until the first paint lands.
Item {
    id: g
    property string kind: ""
    property color color: "#eef1f6"
    property bool filled: false
    property bool painted: false
    width: 28
    height: 28

    // Polylines in 0..1 space; the globe's circle is added below.
    readonly property var paths: ({
        shift: [[[0.5, 0.08], [0.92, 0.52], [0.66, 0.52], [0.66, 0.9], [0.34, 0.9], [0.34, 0.52], [0.08, 0.52], [0.5, 0.08]]],
        bksp: [[[0.3, 0.2], [0.92, 0.2], [0.92, 0.8], [0.3, 0.8], [0.06, 0.5], [0.3, 0.2]],
               [[0.48, 0.38], [0.72, 0.62]], [[0.72, 0.38], [0.48, 0.62]]],
        enter: [[[0.88, 0.15], [0.88, 0.6], [0.2, 0.6]], [[0.38, 0.4], [0.18, 0.6], [0.38, 0.8]]],
        hide: [[[0.12, 0.35], [0.5, 0.72], [0.88, 0.35]]],
        left: [[[0.9, 0.5], [0.12, 0.5]], [[0.4, 0.2], [0.12, 0.5], [0.4, 0.8]]],
        right: [[[0.1, 0.5], [0.88, 0.5]], [[0.6, 0.2], [0.88, 0.5], [0.6, 0.8]]],
        up: [[[0.5, 0.9], [0.5, 0.12]], [[0.2, 0.4], [0.5, 0.12], [0.8, 0.4]]],
        down: [[[0.5, 0.1], [0.5, 0.88]], [[0.2, 0.6], [0.5, 0.88], [0.8, 0.6]]],
        globe: [[[0.08, 0.5], [0.92, 0.5]], [[0.5, 0.08], [0.5, 0.92]]]
    })
    readonly property var fallback: ({
        shift: "⇧", bksp: "⌫", enter: "⏎", hide: "⌄", left: "←", right: "→", up: "↑", down: "↓", globe: "◍"
    })

    onColorChanged: cv.requestPaint()
    onKindChanged: cv.requestPaint()
    onFilledChanged: cv.requestPaint()

    Canvas {
        id: cv
        anchors.fill: parent
        renderTarget: Canvas.Image  // no FBO on the software scene graph
        onPaint: {
            var ctx = getContext("2d");
            var w = width, h = height;
            ctx.reset();
            ctx.strokeStyle = g.color;
            ctx.fillStyle = g.color;
            ctx.lineWidth = Math.max(2, w / 12);
            ctx.lineJoin = "round";
            ctx.lineCap = "round";
            var list = g.paths[g.kind] || [];
            for (var i = 0; i < list.length; i++) {
                ctx.beginPath();
                for (var j = 0; j < list[i].length; j++) {
                    var p = list[i][j];
                    if (j === 0) ctx.moveTo(p[0] * w, p[1] * h); else ctx.lineTo(p[0] * w, p[1] * h);
                }
                if (g.kind === "shift" && g.filled) ctx.fill();
                ctx.stroke();
            }
            if (g.kind === "globe") {
                ctx.beginPath();
                ctx.arc(w / 2, h / 2, w * 0.42, 0, Math.PI * 2);
                ctx.stroke();
            }
            g.painted = true;
        }
    }
    Text {
        anchors.centerIn: parent
        visible: !g.painted
        text: g.fallback[g.kind] || ""
        color: g.color
        font.pixelSize: g.height
    }
}
