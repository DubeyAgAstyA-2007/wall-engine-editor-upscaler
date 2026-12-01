"""GradientSlider: accent-gradient track, emits valueChangedLive while dragging and released on mouse up."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from weq import theme


def _cut_square(c: QPointF, r: float) -> QPainterPath:
    """Square handle with two cut corners (Cyberpunk has no circles)."""
    s, k = r * 0.95, r * 0.45
    x0, y0, x1, y1 = c.x() - s, c.y() - s, c.x() + s, c.y() + s
    path = QPainterPath(QPointF(x0 + k, y0))
    for pt in ((x1, y0), (x1, y1 - k), (x1 - k, y1), (x0, y1), (x0, y0 + k)):
        path.lineTo(*pt)
    path.closeSubpath()
    return path


class GradientSlider(QWidget):
    valueChangedLive = Signal(float)
    released = Signal(float)

    def __init__(self, minimum: float, maximum: float, step: float = 1.0, parent=None):
        super().__init__(parent)
        self._min, self._max, self._step = float(minimum), float(maximum), float(step) or 1.0
        self._value = self._min
        self._drag = False
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        theme.register_painted(self)

    def value(self) -> float:
        return self._value

    def setValue(self, v: float, emit: bool = False):
        v = self._snap(v)
        if v != self._value:
            self._value = v
            self.update()
            if emit:
                self.valueChangedLive.emit(v)

    def _snap(self, v: float) -> float:
        v = max(self._min, min(self._max, float(v)))
        n = round((v - self._min) / self._step)
        return round(max(self._min, min(self._max, self._min + n * self._step)), 6)

    def _handle_r(self) -> float:
        return self.fontMetrics().height() * 0.45

    def sizeHint(self) -> QSize:
        return QSize(self.fontMetrics().height() * 10, int(self._handle_r() * 2 + 8))

    def minimumSizeHint(self) -> QSize:
        return QSize(self.fontMetrics().height() * 4, int(self._handle_r() * 2 + 8))

    def _track(self) -> QRectF:
        r = self._handle_r()
        h = max(4.0, r * 0.45)
        return QRectF(r + 2, self.height() / 2 - h / 2, max(1.0, self.width() - 2 * (r + 2)), h)

    def _x_of(self, v: float) -> float:
        tr = self._track()
        span = (self._max - self._min) or 1.0
        return tr.left() + tr.width() * (v - self._min) / span

    def _value_at(self, x: float) -> float:
        tr = self._track()
        return self._snap(self._min + (self._max - self._min) * (x - tr.left()) / tr.width())

    def paintEvent(self, ev):
        t = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        tr = self._track()
        rad = tr.height() / 2 if not t.cornerCut else 1.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.surfaceVariant))
        p.drawRoundedRect(tr, rad, rad)
        hx = self._x_of(self._value)
        if hx > tr.left():
            g = QLinearGradient(tr.left(), 0, tr.right(), 0)
            g.setColorAt(0, QColor(t.accent))
            g.setColorAt(1, QColor(t.accentAlt))
            p.setBrush(g)
            p.drawRoundedRect(QRectF(tr.left(), tr.top(), hx - tr.left(), tr.height()), rad, rad)
        r = self._handle_r() * (1.1 if self._drag else 1.0)
        c = QPointF(hx, self.height() / 2)
        cyber = t.style == "CYBERPUNK"

        def shape(rr: float):
            if cyber:
                p.drawPath(_cut_square(c, rr))
            else:
                p.drawEllipse(c, rr, rr)

        if t.glowStrength > 0 and (self._drag or self.underMouse()):
            gc = QColor(t.accent)
            for i in range(3, 0, -1):
                gc.setAlphaF(0.08 * t.glowStrength * (4 - i))
                p.setBrush(gc)
                shape(r + i * 2)
        p.setBrush(QColor(t.accent))
        p.setPen(QPen(QColor(t.background), 2))
        shape(r)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(t.focusRing), 1, Qt.DotLine))
            shape(r + 3)
        p.end()

    def _move_to(self, x: float):
        v = self._value_at(x)
        if v != self._value:
            self._value = v
            self.update()
            self.valueChangedLive.emit(v)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.isEnabled():
            self._drag = True
            self.setFocus()
            self._move_to(ev.position().x())

    def mouseMoveEvent(self, ev):
        if self._drag:
            self._move_to(ev.position().x())

    def mouseReleaseEvent(self, ev):
        if self._drag and ev.button() == Qt.LeftButton:
            self._drag = False
            self.update()
            self.released.emit(self._value)

    def wheelEvent(self, ev):
        if not self.hasFocus():     # not clicked yet: let the page scroll instead
            ev.ignore()
            return
        self._nudge(self._step if ev.angleDelta().y() > 0 else -self._step)
        ev.accept()

    def keyPressEvent(self, ev):
        k = ev.key()
        big = max(self._step, (self._max - self._min) / 10)
        deltas = {Qt.Key_Left: -self._step, Qt.Key_Down: -self._step, Qt.Key_Right: self._step, Qt.Key_Up: self._step,
                  Qt.Key_PageDown: -big, Qt.Key_PageUp: big}
        if k in deltas:
            self._nudge(deltas[k])
        elif k == Qt.Key_Home:
            self._nudge(self._min - self._value)
        elif k == Qt.Key_End:
            self._nudge(self._max - self._value)
        else:
            super().keyPressEvent(ev)

    def _nudge(self, delta: float):
        v = self._snap(self._value + delta)
        if v != self._value:
            self._value = v
            self.update()
            self.valueChangedLive.emit(v)
            self.released.emit(v)
