/* SPDX-License-Identifier: GPL-2.0-or-later
 * BookOS splash: the B∞kOS logo with a highlight that keeps re-tracing the
 * infinity (the "always renewing" motion of the boot animation). QtQuick only,
 * no blur or shaders: a handful of items on PathAnimation stay cheap on the
 * software renderer. */
import QtQuick
import "images/logo-geometry.js" as Geo

Rectangle {
    id: root
    color: "#0a1128"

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

        // Sized from the rendered art (logo-geometry.js), so it fits whatever font drew it.
        Item {
            id: logoBox
            width: Geo.imageWidth
            height: Geo.imageHeight
            x: (content.width - width) / 2
            y: 360 - height / 2

            Image {
                anchors.fill: parent
                source: "images/logo.png"
                asynchronous: true
            }

            // Head plus a fading tail; each follower starts a little later on the same path.
            Repeater {
                model: 5
                Rectangle {
                    id: dot
                    property int lag: index
                    visible: false
                    z: 10 - lag
                    width: 16 - lag * 1.5
                    height: width
                    radius: width / 2
                    color: lag === 0 ? "#f1f3f5" : "#ff8a1f"
                    opacity: 1 - lag * 0.18

                    SequentialAnimation {
                        running: true
                        PauseAnimation { duration: dot.lag * 70 }
                        ScriptAction { script: dot.visible = true }
                        PathAnimation {
                            target: dot
                            anchorPoint: Qt.point(dot.width / 2, dot.height / 2)
                            duration: 2400
                            loops: Animation.Infinite
                            path: Path { PathSvg { path: Geo.path } }
                        }
                    }
                }
            }
        }

        Rectangle {
            id: track
            x: 200; y: 470
            width: 320; height: 3
            radius: 1.5
            color: "#22ffffff"
            clip: true

            Rectangle {
                id: bar
                width: 110; height: parent.height
                radius: 1.5
                color: "#ff8a1f"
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
