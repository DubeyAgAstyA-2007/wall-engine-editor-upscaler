"""Card: painted rounded (One UI) or chamfered (Cyberpunk, double border) frame with a .body layout."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QVBoxLayout

from weq import theme
from .shape_button import shape_path


class Card(QFrame):
    def __init__(self, title: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        t = theme.tokens()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(t.space4, t.space3, t.space4, t.space3)
        outer.setSpacing(t.space2)
        self.title_label = None
        if title:
            self.title_label = QLabel(t.format_label(title))
            self.title_label.setObjectName("caption")
            self.title_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
            outer.addWidget(self.title_label, 0, Qt.AlignTop)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(t.space2)
        outer.addLayout(self.body, 1)
        self._title_text = title
        theme.register_painted(self)
        theme.bus.theme_changed.connect(self._retitle)

    def _retitle(self):
        if self.title_label is not None:
            self.title_label.setText(theme.tokens().format_label(self._title_text))

    def paintEvent(self, ev):
        t = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = shape_path(rect, t)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.card))
        p.drawPath(path)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(t.accentBorder if t.style == "CYBERPUNK" else t.border), t.borderWidth))
        p.drawPath(path)
        if t.style == "CYBERPUNK":      # double border: second colour inner line
            inner = shape_path(rect.adjusted(3, 3, -3, -3), t)
            p.setPen(QPen(QColor(t.borderInner), 1))
            p.drawPath(inner)
        p.end()
