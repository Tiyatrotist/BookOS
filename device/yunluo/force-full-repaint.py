#!/usr/bin/python3
"""Force one complete KWin QPainter output repaint after a panel transform."""

import sys

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QColor, QGuiApplication
from PyQt6.QtWidgets import QApplication, QWidget


class RepaintWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowType.BypassWindowManagerHint)
        palette = self.palette()
        palette.setColor(self.backgroundRole(), QColor(0, 0, 0))
        self.setAutoFillBackground(True)
        self.setPalette(palette)


app = QApplication(sys.argv)
screen = QGuiApplication.primaryScreen()
if screen is None:
    raise SystemExit("BookOS: no screen available for full repaint")

window = RepaintWindow()
window.setGeometry(screen.geometry())
window.showFullScreen()

# Mapping and then removing an opaque output-sized surface invalidates every
# logical output pixel. This resets stale swapchain damage after our software
# scanout transform without restarting Plasma or touching the DRM mode.
QTimer.singleShot(180, window.close)
QTimer.singleShot(260, app.quit)
raise SystemExit(app.exec())
