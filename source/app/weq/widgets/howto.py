"""FolderHowTo: a drop-down that shows, step by step with pictures, how to find the wallpaper app folder."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

STEPS = (
    "Open Steam and go to your Library. Click the wallpaper app to open its page.",
    "Click the gear icon on that page (or right-click the app in your Library list), then choose Manage, then Browse local files.",
    "A File Explorer window opens. You should see files like wallpaper64.exe and a projects folder. That is the right folder.",
    "Click the address bar once and press Ctrl + C to copy the path.",
    "Come back here, click the folder box and press Ctrl + V, or press Browse and pick that folder.",
)


def _image_dir() -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "assets" / "howto"
    return Path(__file__).resolve().parents[3] / "assets" / "howto"


class _Picture(QLabel):
    """Shows a pixmap scaled to the label's width (keeps the aspect ratio)."""

    def __init__(self, pm: QPixmap, parent=None):
        super().__init__(parent)
        self._pm = pm
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setMinimumWidth(1)
        self._fit(self.width() or pm.width())

    def _fit(self, w: int) -> None:
        if not self._pm.isNull() and w > 0:
            w = min(w, self._pm.width())
            self.setPixmap(self._pm.scaledToWidth(w, Qt.SmoothTransformation))
            self.setFixedHeight(self.pixmap().height())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit(ev.size().width())


class FolderHowTo(QWidget):
    """Collapsed by default; the button toggles the step list."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.toggle = QPushButton("Show me how, with pictures", self)
        self.toggle.setProperty("variant", "secondary")     # a real button, so people notice it
        self.toggle.setCursor(Qt.PointingHandCursor)
        self.toggle.clicked.connect(lambda: self._toggled(not self.scroll.isVisible()))
        lay.addWidget(self.toggle, 0, Qt.AlignLeft)

        self.body = QWidget(self)
        b = QVBoxLayout(self.body)
        b.setContentsMargins(0, 0, 0, 0)
        b.setSpacing(6)
        for i, text in enumerate(STEPS, 1):
            lbl = QLabel(f"Step {i}: {text}", self.body)
            lbl.setObjectName("secondary")
            lbl.setWordWrap(True)
            b.addWidget(lbl)
            pm = QPixmap(str(_image_dir() / f"step{i}.png"))
            if not pm.isNull():
                b.addWidget(_Picture(pm, self.body))
        # scrolls inside a fixed-height box, so opening it never resizes or squeezes the dialog
        self.scroll = QScrollArea(self)
        self.scroll.setWidget(self.body)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFixedHeight(260)
        self.scroll.setVisible(False)
        lay.addWidget(self.scroll)

    def _toggled(self, on: bool) -> None:
        self.toggle.setText("Hide the pictures" if on else "Show me how, with pictures")
        self.scroll.setVisible(on)
