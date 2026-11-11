/* SPDX-License-Identifier: GPL-2.0-or-later
 * BookOS splash: same art and layout as the boot animation. QtQuick only, no
 * blur or shaders, so it stays cheap on the software renderer. */
import QtQuick

Rectangle {
    id: root
    color: "#000000"

    property int stage

    // Stage 6 is "desktop ready" in the Breeze splash; fade out then.
    onStageChanged: {
        if (stage >= 6) {
            fadeIn.stop();
            fadeOut.start();
        }
    }

    // Same 720x720 composition as the bootanimation frame, scaled down on small screens.
    Item {
        id: content
        width: 720
        height: 720
        anchors.centerIn: parent
        scale: Math.min(1, Math.min(root.width, root.height) / 760)
        opacity: 0

        Image {
            id: emblem
            x: 210; y: 70
            width: 300; height: 300
            source: "images/emblem.png"
            asynchronous: true

            SequentialAnimation on opacity {
                loops: Animation.Infinite
                running: true
                NumberAnimation { from: 1.0; to: 0.78; duration: 1000; easing.type: Easing.InOutSine }
                NumberAnimation { from: 0.78; to: 1.0; duration: 1000; easing.type: Easing.InOutSine }
            }
        }

        Image {
            x: 210; y: 430
            width: 300; height: 90
            source: "images/wordmark.png"
            asynchronous: true
        }

        Rectangle {
            id: track
            x: 200; y: 596
            width: 320; height: 4
            radius: 2
            color: "#22ffffff"
            clip: true

            Rectangle {
                id: bar
                width: 110; height: parent.height
                radius: 2
                color: "#4cc9f0"
                x: -width
                XAnimator on x {
                    from: -bar.width
                    to: track.width
                    duration: 2000
                    loops: Animation.Infinite
                    running: true
                }
            }
        }
    }

    OpacityAnimator {
        id: fadeIn
        target: content
        from: 0; to: 1
        duration: 250
        running: true
    }

    OpacityAnimator {
        id: fadeOut
        target: content
        from: 1
        to: 0
        duration: 300
        running: false
    }
}
