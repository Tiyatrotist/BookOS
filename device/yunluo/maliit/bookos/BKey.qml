import QtQuick 2.15
import MaliitKeyboard 2.0

// One key. Touch handling is a per-key MultiPointTouchArea like the stock
// PressArea, because that is the path already proven to give simultaneous
// touches on this device's software backend (TapHandler is untested there).
Item {
    id: key
    property string label: ""
    property string hint: ""
    property string glyph: ""
    property string tone: "letter"      // letter | special | accent
    property bool latched: false        // Ctrl/Alt/Shift armed: accent colour
    property bool locked: false         // adds the on-accent bar
    property bool fireOnPress: false    // helper keys act on touch-down
    property bool repeat: false         // auto-repeat while held (arrows)
    property real labelSize: 30
    property int labelWeight: Font.Normal
    property color labelColor: "#f1f3f5"
    property real inset: 3
    property bool pressed: false

    signal touched()
    signal lifted()
    signal activated()

    Rectangle {
        anchors.fill: parent
        anchors.margins: key.inset
        radius: 10
        color: key.pressed ? "#34436b"
             : (key.latched || key.tone === "accent") ? "#ff8a1f"
             : key.tone === "special" ? "#283559" : "#1c2748"
    }
    Text {
        visible: key.hint !== ""
        text: key.hint
        color: "#aab3c8"
        font.family: "Noto Sans"
        font.pixelSize: 13
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.topMargin: key.inset + 4
        anchors.rightMargin: key.inset + 7
    }
    Text {
        visible: key.glyph === ""
        anchors.centerIn: parent
        text: key.label
        color: (key.latched || key.tone === "accent") ? "#0a1128" : key.labelColor
        font.family: "Noto Sans"
        font.pixelSize: key.labelSize
        font.weight: key.labelWeight
    }
    Glyphs {
        visible: key.glyph !== ""
        anchors.centerIn: parent
        kind: key.glyph
        filled: key.locked || key.latched
        color: (key.latched || key.tone === "accent") ? "#0a1128" : "#f1f3f5"
        width: 28
        height: 28
    }
    Rectangle {
        visible: key.locked
        width: 18
        height: 3
        color: "#0a1128"
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: key.inset + 6
    }

    function release(fire) {
        if (!pressed) return;
        pressed = false;
        timer.stop();
        if (fire && !fireOnPress) activated();
        lifted();
    }

    Timer {
        id: timer
        interval: 400
        repeat: true
        onTriggered: { interval = 55; key.activated(); }
    }

    MultiPointTouchArea {
        anchors.fill: parent
        maximumTouchPoints: 1
        touchPoints: [ TouchPoint { id: tp } ]
        onPressed: {
            key.pressed = true;
            Feedback.keyPressed();
            key.touched();
            if (key.fireOnPress) {
                key.activated();
                if (key.repeat) { timer.interval = 400; timer.restart(); }
            }
        }
        onReleased: key.release(tp.x >= -10 && tp.x <= width + 10 && tp.y >= -10 && tp.y <= height + 10)
        onCanceled: key.release(false)
    }
}
