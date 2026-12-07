"""ShapeButton: QPushButton painted with a QPainterPath (rounded in One UI, chamfered in Cyberpunk) + glow."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPushButton

import we_theme
from weq import theme


def shape_path(rect: QRectF, tok, radius: float | None = None, extra: float = 0.0) -> QPainterPath:
    """Cyberpunk: all four corners cut by tok.cornerCut (octagon, like Tk). One UI: rounded (default radiusM)."""
    p = QPainterPath()
    if tok.cornerCut:
        c = min(float(tok.cornerCut) + extra, rect.height() / 2, rect.width() / 2)
        l, t, r, b = rect.left(), rect.top(), rect.right(), rect.bottom()
        p.moveTo(l + c, t)
        p.lineTo(r - c, t)
        p.lineTo(r, t + c)
        p.lineTo(r, b - c)
        p.lineTo(r - c, b)
        p.lineTo(l + c, b)
        p.lineTo(l, b - c)
        p.lineTo(l, t + c)
        p.closeSubpath()
    else:
        rad = (tok.radiusM if radius is None else radius) + extra
        rad = min(float(rad), rect.height() / 2, rect.width() / 2)
        p.addRoundedRect(rect, rad, rad)
    return p


def _a(color: str, alpha: float) -> QColor:
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


class ShapeButton(QPushButton):
    GLOW_MARGIN = 5

    def __init__(self, text="", variant="secondary", size="normal", parent=None):
        super().__init__(text, parent)
        self.setProperty("variant", variant)
        self.setProperty("size", size)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFocusPolicy(Qt.StrongFocus)
        theme.register_painted(self)

    def set_variant(self, variant: str):
        self.setProperty("variant", variant)
        self.update()

    def _glow_strength(self, tok, hover: bool) -> float:
        # every enabled Cyberpunk button's border glows, scaled by the Glow slider; brighter on hover/focus/primary
        if tok.style != "CYBERPUNK" or tok.glowStrength <= 0 or not self.isEnabled():
            return 0.0
        lit = hover or self.hasFocus() or self.property("variant") == "primary"
        return tok.glowStrength * (1.0 if lit else 0.85)

    def _margin(self) -> int:
        t = theme.tokens()
        return min(t.glowLayers, t.space1) if (t.style == "CYBERPUNK" and t.glowStrength > 0) else 1

    def _label(self) -> str:
        return theme.tokens().format_label(self.text()) if self.text() else ""

    def sizeHint(self) -> QSize:
        # Same formula as Tk ShapeButton._measure_size; the glow is drawn inside the widget box.
        fm = self.fontMetrics()
        t = theme.tokens()
        variant = self.property("variant")
        if variant == "tertiary" or self.property("size") == "small":
            padx, pady = t.space4, t.space1
        else:
            c = t.cornerCut if t.style == "CYBERPUNK" else t.radiusM
            padx = max(t.space5, (c + 6) * 2 + 4)
            pady = t.space3 if variant in ("primary", "danger") else t.space2
        w = fm.horizontalAdvance(self._label()) + padx
        h = fm.height() + pady
        if not self.text():
            w = h
        return QSize(w, h)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def _colors(self, tok):
        """(fill, border, text, glow_colour) ported from the Tk ShapeButton variants."""
        v = self.property("variant") or "secondary"
        cyber = tok.style == "CYBERPUNK"
        dis = not self.isEnabled()
        hov = self.underMouse() and not dis
        down = self.isDown() and not dis
        bl = we_theme.blend
        t = 1.0 if hov else 0.0
        if dis:
            return tok.card, tok.border, tok.textDisabled, None
        if v == "primary":
            if down:
                fill, fg, bd = tok.accentPressed, tok.onAccent, tok.accent
            elif cyber:
                fill = bl(tok.accent, tok.surface, t)
                fg = tok.onAccent if hov else tok.accent
                bd = bl(tok.accentAlt, tok.accent, t)
            else:
                fill, fg, bd = bl(tok.accentHover, tok.accent, t), tok.onAccent, (tok.accent if hov or self.hasFocus() else None)
            glow = tok.accent
        elif v == "danger":
            fill = bl(tok.background, tok.danger, 0.3) if down else bl(bl(tok.text, tok.danger, 0.15), tok.danger, t)
            fg, bd, glow = we_theme.get_on_accent(fill), tok.danger, tok.danger   # readable on the red fill in light and dark
        elif v == "tertiary":
            fill = bl(tok.surfaceVariant, tok.background, t) if hov else None
            fg = tok.text if hov else tok.textSecondary
            bd = (tok.accentAlt if cyber else tok.accent) if (hov or self.hasFocus()) else tok.border
            glow = tok.accent
        else:
            if down:
                fill, fg, bd = tok.surfaceVariant, (tok.accent if cyber else tok.text), tok.accent
            else:
                fill = bl(tok.surfaceVariant, tok.card, t)
                fg = tok.accent if cyber else tok.text
                bd = bl(tok.accentAlt if cyber else tok.accent, tok.border, t)
            glow = tok.accent
        if fill and (down or hov):
            fill = bl(tok.text, fill, 0.24 if down else 0.14)
        return fill, bd, fg, glow

    def paintEvent(self, ev):
        tok = theme.tokens()
        fill, border, fg, glow_col = self._colors(tok)
        hov = self.underMouse() and self.isEnabled()
        gs = self._glow_strength(tok, hov)
        glow_c = glow_col or border   # neon accent, not the dim resting border
        m = self._margin()
        rect = QRectF(self.rect()).adjusted(m, m, -m, -m)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        path = shape_path(rect, tok)
        if gs and glow_c:   # outer halo in the margin
            for layer in range(m, 0, -1):
                p.setPen(QPen(_a(glow_c, (1.0 - layer / (m + 1)) * 0.95 * gs), 1))
                p.setBrush(Qt.NoBrush)
                p.drawPath(shape_path(rect.adjusted(-layer, -layer, layer, layer), tok, extra=layer))
        if fill:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(fill))
            p.drawPath(path)
        if gs and glow_c:   # inner glow: the border light bleeds inward, so the edge itself looks lit
            p.save()
            p.setClipPath(path)
            p.setBrush(Qt.NoBrush)
            for width, alpha in ((10.0, 0.10), (6.0, 0.18), (3.0, 0.32)):
                p.setPen(QPen(_a(glow_c, alpha * gs), width))
                p.drawPath(path)
            p.restore()
        if border:
            p.setPen(QPen(QColor(border), 1.5 if (hov or self.hasFocus()) else tok.borderWidth))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        if self.hasFocus() and self.isEnabled():
            p.setPen(QPen(QColor(tok.focusRing), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawPath(shape_path(rect.adjusted(-2, -2, 2, 2), tok, extra=2))
        p.setPen(QColor(fg))
        p.setFont(self.font())
        p.drawText(rect, Qt.AlignCenter, self._label())
        p.end()
