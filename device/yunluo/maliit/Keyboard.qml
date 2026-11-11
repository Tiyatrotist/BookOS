/*
 * BookOS on-screen keyboard. Maliit stays the input-method engine (auto-show,
 * Turkish text commit via MaliitEventHandler); only the UI is replaced. The
 * Maliit-facing contract (fullScreenItem, event_handler, MaliitGeometry,
 * reportKeyboardVisibleRect) follows the stock Keyboard.qml (Openismus GmbH,
 * BSD-style licence, see the maliit-keyboard package copyright file).
 */
import QtQuick 2.15
import QtQuick.Window 2.15
import MaliitKeyboard 2.0

import "bookos/"
import "bookos/Pages.js" as Pages
import "bookos/OskBridge.js" as Osk

Item {
    id: fullScreenItem
    objectName: "fullScreenItem"

    property bool landscape: width > height
    property variant input_method: Keyboard
    property variant event_handler: MaliitEventHandler

    property string page: "abc"      // abc | sym | fn
    property string shift: "off"     // off | one | caps
    property string ctrl: "off"      // off | one | lock
    property string alt: "off"
    property bool autoCaps: false    // shift=one was set by Maliit, not the user
    property real lastShiftTap: 0
    property bool bkspToMaliit: false

    readonly property real stripH: 56
    readonly property real btnW: landscape ? 96 : 76

    onXChanged: fullScreenItem.reportKeyboardVisibleRect();
    onYChanged: fullScreenItem.reportKeyboardVisibleRect();
    onWidthChanged: fullScreenItem.reportKeyboardVisibleRect();
    onHeightChanged: fullScreenItem.reportKeyboardVisibleRect();

    Item {
        id: canvas
        objectName: "MaliitKeyboard"

        anchors.bottom: parent.bottom
        anchors.left: parent.left
        width: parent.width
        height: fullScreenItem.height * (fullScreenItem.landscape ? Device.keyboardHeightLandscape
                                                                  : Device.keyboardHeightPortrait)
        opacity: Keyboard.opacity

        property bool wordribbon_visible: WordEngine.enabled
        property bool firstShow: true
        property bool hidingComplete: false

        onXChanged: fullScreenItem.reportKeyboardVisibleRect();
        onYChanged: fullScreenItem.reportKeyboardVisibleRect();
        onWidthChanged: fullScreenItem.reportKeyboardVisibleRect();
        onHeightChanged: fullScreenItem.reportKeyboardVisibleRect();

        Rectangle {
            id: surface
            objectName: "keyboardSurface"
            x: 0
            y: 0
            width: parent.width
            height: canvas.height
            color: "#14161b"

            onXChanged: fullScreenItem.reportKeyboardVisibleRect();
            onYChanged: fullScreenItem.reportKeyboardVisibleRect();
            onWidthChanged: fullScreenItem.reportKeyboardVisibleRect();
            onHeightChanged: fullScreenItem.reportKeyboardVisibleRect();

            // Always-visible strip: Esc/Tab/Ctrl/Alt | suggestions | arrows + hide.
            Rectangle {
                id: strip
                width: parent.width
                height: fullScreenItem.stripH
                color: "#1a1e25"

                Rectangle { width: parent.width; height: 1; color: "#2a303a" }

                Row {
                    id: leftKeys
                    x: 8
                    y: 6
                    spacing: 4
                    Repeater {
                        model: ["Esc", "Tab", "Ctrl", "Alt"]
                        delegate: BKey {
                            width: fullScreenItem.btnW
                            height: 44
                            inset: 0
                            tone: "special"
                            label: modelData
                            labelSize: 20
                            labelWeight: Font.Medium
                            fireOnPress: true
                            latched: (modelData === "Ctrl" && fullScreenItem.ctrl !== "off")
                                  || (modelData === "Alt" && fullScreenItem.alt !== "off")
                            locked: (modelData === "Ctrl" && fullScreenItem.ctrl === "lock")
                                 || (modelData === "Alt" && fullScreenItem.alt === "lock")
                            onActivated: fullScreenItem.stripKey(modelData)
                        }
                    }
                }

                Row {
                    id: rightKeys
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    y: 6
                    spacing: 4
                    Repeater {
                        model: ["left", "up", "down", "right"]
                        delegate: BKey {
                            width: 64
                            height: 44
                            inset: 0
                            tone: "special"
                            glyph: modelData
                            fireOnPress: true
                            repeat: true
                            onActivated: fullScreenItem.sendKey(modelData)
                        }
                    }
                    BKey {
                        width: 64
                        height: 44
                        inset: 0
                        tone: "special"
                        glyph: "hide"
                        onActivated: Keyboard.hide()
                    }
                }

                Item {
                    x: leftKeys.x + leftKeys.width + 8
                    width: Math.max(0, rightKeys.x - 8 - x)
                    height: parent.height
                    clip: true
                    WordRibbon {
                        objectName: "wordRibbon"
                        anchors.fill: parent
                        visible: canvas.wordribbon_visible
                    }
                }
            }

            Item {
                id: keysArea
                y: fullScreenItem.stripH
                width: parent.width
                height: parent.height - fullScreenItem.stripH
                readonly property real unitW: width / 13
                readonly property real rowH: height / 5

                Repeater {
                    model: Pages.rows(fullScreenItem.page)
                    delegate: Item {
                        id: rowItem
                        property int rowIndex: index
                        property var rowKeys: modelData
                        y: index * keysArea.rowH
                        width: keysArea.width
                        height: keysArea.rowH

                        Repeater {
                            model: rowItem.rowKeys
                            delegate: BKey {
                                id: bk
                                property var kd: modelData
                                x: kd.x * keysArea.unitW
                                width: kd.w * keysArea.unitW
                                height: rowItem.height
                                visible: kd.t !== "gap"
                                label: fullScreenItem.labelFor(kd)
                                hint: fullScreenItem.shift === "off" ? kd.h : ""
                                glyph: kd.g || ""
                                tone: kd.t === "enter" ? "accent" : kd.t === "char" ? "letter" : "special"
                                latched: kd.t === "shift" && fullScreenItem.shift !== "off"
                                locked: kd.t === "shift" && fullScreenItem.shift === "caps"
                                fireOnPress: kd.t === "hk"
                                labelSize: kd.t === "char" ? 30 : kd.t === "space" ? 18 : 20
                                labelWeight: kd.t === "char" ? Font.Normal : Font.Medium
                                labelColor: kd.t === "space" ? "#8a91a0" : "#eef1f6"
                                onTouched: fullScreenItem.keyDown(kd, bk, rowItem.rowIndex)
                                onLifted: fullScreenItem.keyUp(kd)
                                onActivated: fullScreenItem.act(kd)
                            }
                        }
                    }
                }
            }

            // One shared bubble; rows 2-5 only because row 1 sits under the strip.
            Rectangle {
                id: bubble
                width: 84
                height: 96
                radius: 12
                color: "#444a58"
                visible: false
                z: 20
                property string text: ""
                Text {
                    anchors.centerIn: parent
                    text: bubble.text
                    color: "#eef1f6"
                    font.family: "Noto Sans"
                    font.pixelSize: 40
                }
                function show(item, t) {
                    var p = surface.mapFromItem(item, 0, 0);
                    text = t;
                    x = Math.max(0, Math.min(surface.width - width, p.x + item.width / 2 - width / 2));
                    y = p.y - height - 12;
                    visible = true;
                }
            }
        }

        state: "HIDDEN"

        states: [
            State {
                name: "SHOWN"
                PropertyChanges { target: surface; y: 0 }
                onCompleted: {
                    canvas.firstShow = false;
                    canvas.hidingComplete = false;
                }
                when: MaliitGeometry.shown === true
            },
            State {
                name: "HIDDEN"
                PropertyChanges { target: surface; y: canvas.height }
                onCompleted: {
                    // A key held in uinput would repeat forever in the focused app.
                    Osk.releaseAll();
                    bubble.visible = false;
                    fullScreenItem.ctrl = "off";
                    fullScreenItem.alt = "off";
                    fullScreenItem.shift = "off";
                    fullScreenItem.page = "abc";
                    Keyboard.close();
                    canvas.hidingComplete = true;
                    fullScreenItem.reportKeyboardVisibleRect();
                }
                // The first show must finish before hiding is allowed; a never-visible
                // keyboard can otherwise be told to hide.
                when: MaliitGeometry.shown === false && canvas.firstShow === false
            }
        ]
        transitions: Transition {
            enabled: Keyboard.animationEnabled
            NumberAnimation { target: surface; property: "y"; duration: 165; easing.type: Easing.OutCubic }
        }

        Connections {
            target: input_method
            function onActivateAutocaps() {
                if (fullScreenItem.page === "abc" && fullScreenItem.shift !== "caps") {
                    fullScreenItem.shift = "one";
                    fullScreenItem.autoCaps = true;
                }
            }
            function onDeactivateAutocaps() {
                if (fullScreenItem.autoCaps && fullScreenItem.shift === "one")
                    fullScreenItem.shift = "off";
                fullScreenItem.autoCaps = false;
            }
            function onKeyboardReset() {
                fullScreenItem.page = "abc";
            }
        }
    }

    function labelFor(kd) {
        if (kd.t === "char")
            return shift === "off" ? kd.l : kd.s;
        if (kd.t === "space") {
            var names = { tr: "Türkçe", en: "English" };
            var code = Keyboard.activeLanguage.slice(0, 2);
            return names[code] || Keyboard.activeLanguage;
        }
        return kd.l;
    }

    function hasMods() { return ctrl !== "off" || alt !== "off"; }
    function nextMod(s) { return s === "off" ? "one" : s === "one" ? "lock" : "off"; }

    // Ctrl/Alt are sticky one-shots; they ride along with every helper key.
    function sendKey(name) {
        Osk.send((ctrl !== "off" ? "ctrl+" : "") + (alt !== "off" ? "alt+" : "") + name);
        if (ctrl === "one") ctrl = "off";
        if (alt === "one") alt = "off";
    }

    function stripKey(name) {
        if (name === "Ctrl") ctrl = nextMod(ctrl);
        else if (name === "Alt") alt = nextMod(alt);
        else sendKey(name.toLowerCase());
    }

    function tapShift() {
        var now = Date.now();
        autoCaps = false;
        if (shift === "one" && now - lastShiftTap < 350) shift = "caps";
        else shift = shift === "off" ? "one" : "off";
        lastShiftTap = now;
    }

    function keyDown(kd, item, row) {
        if (kd.t === "char" && row > 0) {
            bubble.show(item, labelFor(kd));
        } else if (kd.t === "bksp") {
            // Stock behaviour: backspace acts on press and Maliit repeats until release.
            bkspToMaliit = !hasMods();
            if (bkspToMaliit) event_handler.onKeyPressed("", "backspace");
            else sendKey("backspace");
        }
    }

    function keyUp(kd) {
        bubble.visible = false;
        if (kd.t === "bksp" && bkspToMaliit) {
            bkspToMaliit = false;
            event_handler.onKeyReleased("", "backspace");
        }
    }

    function act(kd) {
        switch (kd.t) {
        case "char": typeChar(kd); break;
        case "shift": tapShift(); break;
        case "enter": commitAction("return", "enter"); break;
        case "space": commitAction("space", "space"); break;
        case "page": page = kd.p; break;
        case "lang": Keyboard.selectNextLanguage(); break;
        case "hk": sendKey(kd.n); break;
        }
    }

    function typeChar(kd) {
        var c = shift === "off" ? kd.l : kd.s;
        // Shift is cleared before sending so Maliit's autocaps can re-arm it.
        if (shift === "one") shift = "off";
        autoCaps = false;
        if (hasMods() && c.charCodeAt(0) < 128) {
            event_handler.onKeyReleased("", "commit");  // flush preedit before the chord
            sendKey(c);
            return;
        }
        event_handler.onKeyPressed(c, "");
        event_handler.onKeyReleased(c, "");
    }

    function commitAction(action, name) {
        if (hasMods()) {
            event_handler.onKeyReleased("", "commit");
            sendKey(name);
            return;
        }
        if (shift === "one") shift = "off";
        if (action === "return") event_handler.onKeyPressed("", action);
        event_handler.onKeyReleased("", action);
        if (page === "sym") page = "abc";
    }

    function reportKeyboardVisibleRect() {
        var obj = mapFromItem(surface, 0, 0, surface.width, surface.height);
        // Report visible height of the keyboard to support anchorToKeyboard
        obj.height = fullScreenItem.height - obj.y;

        // Work around QT bug: https://bugreports.qt-project.org/browse/QTBUG-20435
        // which results in a 0 height being reported incorrectly immediately prior
        // to the keyboard closing animation starting, which causes us to report
        // an extra visibility change for the keyboard.
        if (obj.height <= 0 && !canvas.hidingComplete) {
            return;
        }

        MaliitGeometry.visibleRect = Qt.rect(obj.x, obj.y, obj.width, obj.height);
    }
}
