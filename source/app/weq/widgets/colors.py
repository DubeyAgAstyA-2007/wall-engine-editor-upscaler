"""Colour editing widgets: FlowLayout (wraps to the container), ColorSwatch (a coloured square), ColorRow."""
from __future__ import annotations

import re

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QColorDialog, QHBoxLayout, QLabel, QLayout, QLineEdit, QSizePolicy, QVBoxLayout, QWidget,
)

import we_theme
from weq import theme

HEX_RE = re.compile(r"^#[0-9a-f]{6}$")


def clean_hex(raw: str) -> str | None:
    """'FF00aa' / '#ff00AA' -> '#ff00aa'; anything else -> None."""
    h = (raw or "").strip().lower()
    if h and not h.startswith("#"):
        h = "#" + h
    return h if HEX_RE.match(h) else None


class FlowLayout(QLayout):
    """Left-to-right layout that wraps to new lines; height depends on the width (no overflow at any size)."""

    def __init__(self, parent=None, spacing: int = 6):
        super().__init__(parent)
        self._items: list = []
        self._gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(QRect(0, 0, w, 0), False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do(rect, True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return s + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do(self, rect, apply: bool) -> int:
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = r.x(), r.y(), 0
        for it in self._items:
            if it.widget() is not None and it.widget().isHidden():
                continue
            sz = it.sizeHint()
            if x + sz.width() > r.right() + 1 and line_h > 0:
                x, y, line_h = r.x(), y + line_h + self._gap, 0
            if apply:
                it.setGeometry(QRect(QPoint(x, y), sz))
            x += sz.width() + self._gap
            line_h = max(line_h, sz.height())
        return y + line_h - rect.y() + m.bottom()


class ColorSwatch(QWidget):
    """A coloured square. Shows the colour only (name goes in the tooltip). Click emits clicked."""
    clicked = Signal()

    def __init__(self, hex_code: str = "#000000", tip: str = "", scale: float = 1.6, parent=None):
        super().__init__(parent)
        self._hex = hex_code
        self._checked = False
        self._scale = scale
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        if tip:
            self.setToolTip(tip)
        theme.register_painted(self)

    def hex(self) -> str:
        return self._hex

    def set_hex(self, hex_code: str, tip: str | None = None):
        self._hex = hex_code
        if tip is not None:
            self.setToolTip(tip)
        self.update()

    def set_checked(self, v: bool):
        if self._checked != bool(v):
            self._checked = bool(v)
            self.update()

    def sizeHint(self):
        s = int(self.fontMetrics().height() * self._scale) + 6
        return QSize(s, s)

    def minimumSizeHint(self):
        return self.sizeHint()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, ev):
        t = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        rad = 0 if t.style == "CYBERPUNK" else max(2, t.radiusS // 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self._hex))
        p.drawRoundedRect(r, rad, rad)
        p.setBrush(Qt.NoBrush)
        if self._checked:
            p.setPen(QPen(QColor(t.text), 2))
            p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), rad, rad)
            p.setPen(QPen(QColor(we_theme.get_on_accent(self._hex)), 2))
            cx, cy, k = r.center().x(), r.center().y(), r.width() * 0.2
            p.drawPolyline([QPointF(cx - k * 1.2, cy), QPointF(cx - k * 0.3, cy + k), QPointF(cx + k * 1.3, cy - k)])
        else:
            p.setPen(QPen(QColor(t.border), 1))
            p.drawRoundedRect(r, rad, rad)
        if self.hasFocus():
            p.setPen(QPen(QColor(t.focusRing), 1, Qt.DotLine))
            p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.end()


class SwatchGrid(QWidget):
    """Wrapping grid of ColorSwatch. set_items([(hex, tip)]) rebuilds; set_current(hex) ticks the matching one."""
    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._flow = FlowLayout(self, spacing=6)
        self._sw: list[ColorSwatch] = []

    def set_items(self, items):
        if [(s.hex(), s.toolTip()) for s in self._sw] == list(items):
            return
        for s in self._sw:
            self._flow.removeWidget(s)
            s.deleteLater()
        self._sw = []
        for hx, tip in items:
            s = ColorSwatch(hx, tip, parent=self)
            s.clicked.connect(lambda h=hx: self.picked.emit(h))
            self._flow.addWidget(s)
            self._sw.append(s)
        self.updateGeometry()

    def set_current(self, hex_code: str):
        cur = (hex_code or "").lower()
        for s in self._sw:
            s.set_checked(s.hex().lower() == cur)

    def swatches(self):
        return list(self._sw)


class ColorRow(QWidget):
    """[colour box] [hex field] [Apply] [Reset]. Wraps. Box opens the colour picker; Apply/Enter commit a typed hex."""
    picked = Signal(str)          # from the colour dialog
    applied = Signal(str)         # valid hex typed + Apply/Enter
    reset = Signal()

    def __init__(self, title: str, apply_text: str = "Apply", with_reset: bool = True, parent=None):
        super().__init__(parent)
        from weq.widgets.simple import make_button
        self._title = title
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("caption")
        self.title_label.setWordWrap(True)
        lay.addWidget(self.title_label)
        holder = QWidget(self)
        flow = FlowLayout(holder, spacing=6)
        self.box = ColorSwatch("#000000", "Click to pick a colour", scale=1.9, parent=holder)
        self.box.clicked.connect(self._pick)
        flow.addWidget(self.box)
        self.edit = QLineEdit(holder)
        self.edit.setMaxLength(7)
        self.edit.setPlaceholderText("#rrggbb")
        self.edit.setFixedWidth(self.fontMetrics().horizontalAdvance("#MMMMMMM") + 18)
        self.edit.returnPressed.connect(self._apply)
        flow.addWidget(self.edit)
        self.apply_btn = make_button(apply_text, variant="secondary", size="small", parent=holder)
        self.apply_btn.clicked.connect(self._apply)
        flow.addWidget(self.apply_btn)
        self.reset_btn = None
        if with_reset:
            self.reset_btn = make_button("Reset", variant="tertiary", size="small", parent=holder)
            self.reset_btn.clicked.connect(self.reset.emit)
            flow.addWidget(self.reset_btn)
        lay.addWidget(holder)

    def set_hex(self, hex_code: str):
        self.box.set_hex(hex_code)
        if not self.edit.hasFocus():
            self.edit.setText(hex_code)

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.box.hex()), self.window(), f"Choose {self._title}")
        if c.isValid():
            self.picked.emit(c.name())

    def _apply(self):
        hx = clean_hex(self.edit.text())
        if hx:
            self.applied.emit(hx)
        else:
            self.edit.selectAll()
            self.edit.setToolTip("Use a 6-digit hex colour, e.g. #00f0ff")
