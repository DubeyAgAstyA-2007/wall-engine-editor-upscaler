"""Tk look-alike chrome: BackgroundLayer (grid, scanlines, scan beam), PresetTile, apply_title_bar,
plus QSS assets (checkbox/radio images, chamfered field/tab 9-slices, hover scrollbars) built from the tokens."""
from __future__ import annotations

import hashlib
import pathlib
import sys
import tempfile
import weakref

from PySide6.QtCore import QElapsedTimer, QEvent, QObject, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QScrollBar, QSizePolicy, QWidget

import we_theme
from weq import APP_ROOT, theme
from .shape_button import shape_path


# ====================================================================== QSS assets
def _cache_dir() -> pathlib.Path:
    base = pathlib.Path(tempfile.gettempdir()) / "weq_qss" if getattr(sys, "_MEIPASS", None) else APP_ROOT / "tmp" / "qss_assets"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _save(img: QImage, key: str) -> str:
    h = hashlib.md5(key.encode()).hexdigest()[:12]
    p = _cache_dir() / f"{h}.png"
    if not p.exists():
        img.save(str(p), "PNG")
    return p.as_posix()


def _img(w: int, h: int) -> QImage:
    im = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    im.fill(Qt.transparent)
    return im


def _painter(im: QImage) -> QPainter:
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing, True)
    return p


def _indicator(kind, checked, hover, disabled, tok, px) -> QImage:
    S = 4
    n = px * S
    im = _img(n, n)
    p = _painter(im)
    bg = tok.card
    cyber = tok.style == "CYBERPUNK"
    m = 2 * S
    lo, hi = m, n - m
    if disabled:
        edge, fill, mark = tok.textDisabled, bg, tok.textDisabled
    else:
        edge = tok.accent if (hover or checked) else we_theme.blend(tok.accent, bg, 0.55)
        fill = tok.accent if checked else (we_theme.blend(tok.accent, bg, 0.14) if hover else tok.surfaceVariant)
        mark = tok.onAccent
    if hover and not disabled:
        p.setPen(QPen(QColor(we_theme.blend(tok.accentAlt, bg, 0.55)), S))
        p.setBrush(Qt.NoBrush)
        if kind == "radio" and not cyber:
            p.drawEllipse(QRectF(S / 2, S / 2, n - S, n - S))
        else:
            p.drawRect(QRectF(S / 2, S / 2, n - S, n - S))
    pen = QPen(QColor(edge), 1.6 * S)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(QColor(fill))
    if kind == "radio" and cyber:
        p.drawRect(QRectF(lo, lo, hi - lo, hi - lo))
        if checked:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(mark))
            r = n * 0.16
            p.drawRect(QRectF(n / 2 - r, n / 2 - r, 2 * r, 2 * r))
    elif kind == "radio":
        p.drawEllipse(QRectF(lo, lo, hi - lo, hi - lo))
        if checked:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(mark))
            r = n * 0.16
            p.drawEllipse(QPointF(n / 2, n / 2), r, r)
    else:
        if cyber:
            cut = (hi - lo) * 0.28
            path = QPainterPath()
            path.moveTo(lo + cut, lo)
            path.lineTo(hi, lo)
            path.lineTo(hi, hi - cut)
            path.lineTo(hi - cut, hi)
            path.lineTo(lo, hi)
            path.lineTo(lo, lo + cut)
            path.closeSubpath()
            p.drawPath(path)
        else:
            rr = n * 0.22
            p.drawRoundedRect(QRectF(lo, lo, hi - lo, hi - lo), rr, rr)
        if checked:
            p.setPen(QPen(QColor(mark), 2.2 * S, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            c = QPainterPath()
            c.moveTo(n * 0.27, n * 0.52)
            c.lineTo(n * 0.43, n * 0.68)
            c.lineTo(n * 0.75, n * 0.32)
            p.drawPath(c)
    p.end()
    return im.scaled(px, px, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def _field(edge, fill, tok, r, width=1.3) -> QImage:
    S = 4
    n = 2 * r + 6
    N = n * S - 1
    im = _img(n * S, n * S)
    p = _painter(im)
    c = r * S
    path = QPainterPath()
    path.moveTo(c, 0)
    path.lineTo(N, 0)
    path.lineTo(N, N - c)
    path.lineTo(N - c, N)
    path.lineTo(0, N)
    path.lineTo(0, c)
    path.closeSubpath()
    p.setPen(QPen(QColor(edge), width * S))
    p.setBrush(QColor(fill))
    p.drawPath(path)
    p.end()
    return im.scaled(n, n, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def _chevron(col) -> QImage:
    S, a = 4, 14
    im = _img(a * S, a * S)
    p = _painter(im)
    p.setPen(QPen(QColor(col), 1.8 * S, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath()
    path.moveTo(3.5 * S, 5 * S)
    path.lineTo(7 * S, 8.8 * S)
    path.lineTo(10.5 * S, 5 * S)
    p.drawPath(path)
    p.end()
    return im.scaled(a, a, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def _tab(fill, edge, tok, r, bar=None) -> QImage:
    S = 4
    w, h = 2 * r + 6, 2 * r + 8
    W, H, c = w * S - 1, h * S + 2 * r * S, r * S
    im = _img(w * S, h * S + 2 * r * S)
    p = _painter(im)
    path = QPainterPath()
    path.moveTo(0, H)
    path.lineTo(0, c)
    path.lineTo(c, 0)
    path.lineTo(W - c, 0)
    path.lineTo(W, c)
    path.lineTo(W, H)
    p.setPen(QPen(QColor(edge), 1.3 * S))
    p.setBrush(QColor(fill))
    p.drawPath(path)
    p.end()
    im = im.copy(0, 0, w * S, h * S)
    if bar:
        q = _painter(im)
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(bar))
        q.drawRect(QRectF(c / 2, h * S - 2 * S, w * S - c, 2 * S))
        q.end()
    return im.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def chrome_qss(tok) -> str:
    """Extra QSS (appended by theme.build_qss): scrollbars, indicators, fields, tabs, combos in the Tk look."""
    from PySide6.QtGui import QFontMetrics
    cyber = tok.style == "CYBERPUNK"
    key = f"{tok.style}{tok.mode}{tok.accent}{tok.accentAlt}{tok.card}{tok.surface}{tok.surfaceVariant}{tok.border}{tok.onAccent}{tok.textDisabled}{tok.background}"
    px = max(16, int(QFontMetrics(QApplication.font()).height() * 0.95))
    ind = {}
    for kind in ("check", "radio"):
        for name, (c, h, d) in {"off": (0, 0, 0), "off_h": (0, 1, 0), "on": (1, 0, 0), "on_h": (1, 1, 0),
                                "off_d": (0, 0, 1), "on_d": (1, 0, 1)}.items():
            ind[(kind, name)] = _save(_indicator(kind, bool(c), bool(h), bool(d), tok, px), f"i{kind}{name}{px}{key}")
    chev = {n: _save(_chevron(col), f"chev{col}") for n, col in (("n", tok.accent), ("h", tok.accentAlt), ("d", tok.textDisabled))}

    q = []
    for kind, cls in (("check", "QCheckBox"), ("radio", "QRadioButton")):
        q.append(f"""
{cls}::indicator {{ width: {px}px; height: {px}px; border: none; background: transparent; image: url({ind[(kind, 'off')]}); }}
{cls}::indicator:hover {{ image: url({ind[(kind, 'off_h')]}); }}
{cls}::indicator:checked {{ image: url({ind[(kind, 'on')]}); }}
{cls}::indicator:checked:hover {{ image: url({ind[(kind, 'on_h')]}); }}
{cls}::indicator:disabled {{ image: url({ind[(kind, 'off_d')]}); }}
{cls}::indicator:checked:disabled {{ image: url({ind[(kind, 'on_d')]}); }}""")
    q.append(f"""
QComboBox::down-arrow {{ image: url({chev['n']}); width: 14px; height: 14px; }}
QComboBox::down-arrow:hover, QComboBox::down-arrow:on {{ image: url({chev['h']}); }}
QComboBox::down-arrow:disabled {{ image: url({chev['d']}); }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: none; }}""")
    if cyber:
        r = 6
        f = {n: _save(_field(e, fl, tok, r, w), f"f{n}{e}{fl}{w}") for n, (e, fl, w) in {
            "n": (tok.border, tok.surface, 1.3), "h": (tok.accent, tok.surface, 1.3),
            "f": (tok.accentAlt, tok.surface, 1.8), "d": (tok.surfaceVariant, tok.background, 1.0)}.items()}
        sl = f"{r}"
        sel = ("QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox")
        q.append(f"""
{sel} {{ border: none; border-image: url({f['n']}) {sl} {sl} {sl} {sl} stretch stretch; border-width: {r}px; background: transparent; padding: 0px 4px; }}
{sel.replace(', ', ':hover, ')}:hover {{ border-image: url({f['h']}) {sl} {sl} {sl} {sl} stretch stretch; }}
{sel.replace(', ', ':focus, ')}:focus {{ border-image: url({f['f']}) {sl} {sl} {sl} {sl} stretch stretch; }}
{sel.replace(', ', ':disabled, ')}:disabled {{ border-image: url({f['d']}) {sl} {sl} {sl} {sl} stretch stretch; }}""")
        tr = 7
        tabs = {"n": _save(_tab(tok.surfaceVariant, tok.border, tok, tr), f"tn{key}"),
                "a": _save(_tab(tok.surface, tok.accent, tok, tr), f"ta{key}"),
                "s": _save(_tab(tok.card, tok.accent, tok, tr, tok.accent), f"ts{key}")}
        sw = f"{tr} {tr} 3 {tr}"
        bw = f"{tr}px {tr}px 3px {tr}px"
        q.append(f"""
QTabBar::tab {{ border: none; border-image: url({tabs['n']}) {sw} stretch stretch; border-width: {bw}; background: transparent;
  color: {tok.textSecondary}; padding: 0px 10px; margin: 4px 2px 0px 2px; }}
QTabBar::tab:hover {{ border-image: url({tabs['a']}) {sw} stretch stretch; color: {tok.text}; }}
QTabBar::tab:selected {{ border-image: url({tabs['s']}) {sw} stretch stretch; color: {tok.accent}; }}""")
    else:
        q.append(f"""
QTabBar::tab {{ background: {tok.surfaceVariant}; border: 1px solid {tok.border}; border-bottom: none;
  border-top-left-radius: {tok.radiusM}px; border-top-right-radius: {tok.radiusM}px; padding: 7px 16px; margin: 4px 2px 0px 2px; color: {tok.textSecondary}; }}
QTabBar::tab:hover {{ background: {tok.surface}; border-color: {tok.accent}; color: {tok.text}; }}
QTabBar::tab:selected {{ background: {tok.card}; border-color: {tok.accent}; border-bottom: 2px solid {tok.accent}; color: {tok.accent}; }}""")
    q.append(f"""
QTabWidget::pane {{ border: none; }}
QTabBar {{ qproperty-drawBase: 0; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: transparent; border-radius: {0 if cyber else 3}px; margin: 2px; min-height: 20px; }}
QScrollBar::handle:horizontal {{ background: transparent; border-radius: {0 if cyber else 3}px; margin: 2px; min-width: 20px; }}
QScrollBar[shown="true"]::handle:vertical, QScrollBar[shown="true"]::handle:horizontal {{ background: {tok.border}; }}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover,
QScrollBar::handle:vertical:pressed, QScrollBar::handle:horizontal:pressed {{ background: {tok.accent}; }}""")
    return "\n".join(q)


# ====================================================================== hover scrollbars (visible on hover / scroll)
class _ScrollFilter(QObject):
    HIDE_MS = 900

    def __init__(self):
        super().__init__()
        self._timers = weakref.WeakKeyDictionary()

    def _set(self, sb: QScrollBar, shown: bool):
        if sb.property("shown") == shown:
            return
        sb.setProperty("shown", shown)
        sb.style().unpolish(sb)
        sb.style().polish(sb)
        sb.update()

    def _flash(self, sb: QScrollBar):
        try:
            self._set(sb, True)
            t = self._timers.get(sb)
            if t is None:
                t = QTimer(sb)
                t.setSingleShot(True)
                t.timeout.connect(lambda s=sb: None if s.underMouse() or s.isSliderDown() else self._set(s, False))
                self._timers[sb] = t
            t.start(self.HIDE_MS)
        except RuntimeError:
            pass

    def eventFilter(self, obj, ev):
        if isinstance(obj, QScrollBar):
            et = ev.type()
            if et == QEvent.Show and not obj.property("_weq_hook"):
                obj.setProperty("_weq_hook", True)
                obj.valueChanged.connect(lambda _v, s=obj: self._flash(s))
            elif et == QEvent.Enter:
                self._set(obj, True)
            elif et == QEvent.Leave:
                self._flash(obj)
        return False


_scroll_filter = None


def install(app: QApplication) -> None:
    global _scroll_filter
    if _scroll_filter is None:
        _scroll_filter = _ScrollFilter()
        app.installEventFilter(_scroll_filter)


# ====================================================================== BackgroundLayer
class BackgroundLayer(QWidget):
    """Bottom child of a window's central widget: background, drifting 48px grid, scanlines, moving scan beam."""
    GRID = 48
    FRAME_MS = 16          # 60 fps; positions are time based so dropped frames don't slow the motion
    DRIFT_PX_S = 20        # grid drift speed (Tk: 1 px per 50 ms)
    BEAM_PAD = (-8, 36)    # beam paint extent around _beam_y

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)   # paintEvent covers every pixel
        self.setFocusPolicy(Qt.NoFocus)
        self._grid_pm = None
        self._scan_pm = None
        self._key = None
        self._dx = 0
        self._beam_y = -120
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(self.FRAME_MS)
        self._timer.timeout.connect(self._tick)
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        self.lower()
        theme.bus.theme_changed.connect(self._on_theme)
        theme.bus.live_changed.connect(self._on_theme)
        self._sync_timer()

    # -- follow parent size
    def eventFilter(self, obj, ev):
        if obj is self.parentWidget() and ev.type() in (QEvent.Resize, QEvent.Show):
            self.setGeometry(obj.rect())
            self.lower()
        return False

    def showEvent(self, ev):
        self._sync_timer()

    def hideEvent(self, ev):
        self._timer.stop()

    # -- state
    def _animating(self) -> bool:
        t = theme.tokens()
        return t.style == "CYBERPUNK" and t.motionLevel != "none" and self.isVisible()

    def _sync_timer(self):
        if self._animating():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def _on_theme(self):
        self._key = None
        self._sync_timer()
        self.update()

    def _tick(self):
        tok = theme.tokens()
        if tok.motionLevel != "full":
            return
        h = max(self.height(), 10)
        sec = self._clock.elapsed() / 1000.0
        dx = int(sec * self.DRIFT_PX_S) % self.GRID if getattr(tok, "gridDrift", True) else 0
        span = h + 240                        # beam travels -120 .. h+120 in 10 s, like Tk
        old_y, self._beam_y = self._beam_y, int((sec * span / 10.0) % span) - 120
        if dx != self._dx:
            self._dx = dx
            self.update()                     # grid moved: whole layer (one opaque blit)
        else:                                 # only the beam moved: repaint just its old and new strips
            a, b = self.BEAM_PAD
            self.update(QRect(0, min(old_y, self._beam_y) + a, self.width(), abs(old_y - self._beam_y) + b - a))

    # -- cached pixmaps
    def _rebuild(self, tok):
        w, h = max(self.width(), 10), max(self.height(), 10)
        key = (tok.style, getattr(tok, "scanlines", True), tok.gridColor, tok.scanlineColor, tok.background, w, h)
        if key == self._key:
            return
        self._key = key
        g = self.GRID
        self._grid_pm = self._scan_pm = None
        if tok.style == "CYBERPUNK" and getattr(tok, "scanlines", True):
            # one opaque pixmap (background + grid + scanlines): a frame is a single non-blended blit
            dpr = self.devicePixelRatioF()
            W, H = w + g, h + g
            gp = QPixmap(int(W * dpr), int(H * dpr))
            gp.setDevicePixelRatio(dpr)
            gp.fill(QColor(tok.background))
            p = QPainter(gp)
            p.setPen(QPen(QColor(tok.gridColor), 1))
            for x in range(0, W, g):
                p.drawLine(x, 0, x, H)
            for y in range(0, H, g):
                p.drawLine(0, y, W, y)
            p.setPen(QPen(QColor(tok.scanlineColor), 1))
            for y in range(0, H, 3):
                p.drawLine(0, y, W, y)
            p.end()
            self._grid_pm = gp

    def paintEvent(self, ev):
        tok = theme.tokens()
        self._rebuild(tok)
        p = QPainter(self)
        if self._grid_pm is not None:
            p.drawPixmap(-self.GRID + self._dx, -self.GRID + self._dx, self._grid_pm)
        else:
            p.fillRect(ev.rect(), QColor(tok.background))
        if tok.style == "CYBERPUNK" and tok.motionLevel == "full" and getattr(tok, "scanlines", True) and getattr(tok, "scanBeam", True):
            self._paint_beam(p, tok)
        p.end()

    def _paint_beam(self, p: QPainter, tok):
        y = self._beam_y
        bands, beam_h = 7, 28
        band_h = beam_h // bands
        base = QColor(tok.beamColor)
        for b in range(bands):
            frac = 1.0 - abs((b + 0.5) / bands - 0.5) * 2.0
            a = 0.04 * frac
            if a <= 0.004:
                continue
            c = QColor(base)
            c.setAlphaF(a)
            p.fillRect(0, y + b * band_h, self.width(), band_h, c)
        main = max(0.0, min(1.0, tok.scanBeamOpacity / 100.0)) * 0.6
        for dy, hgt, a in ((-6, 6, main * 0.15), (0, 1, main), (1, 6, main * 0.15)):
            c = QColor(base)
            c.setAlphaF(a)
            p.fillRect(0, y + dy, self.width(), hgt, c)


# ====================================================================== PresetTile
class PresetTile(QWidget):
    """Theme preset tile: double border in the preset's accent, 3 colour samples (background, main, second), the name.
    summary: (background_hex, accent_hex, accentAlt_hex) or dict with those keys; anything else -> current theme colours."""
    clicked = Signal()

    def __init__(self, name: str, summary=None, parent=None):
        super().__init__(parent)
        self._name = name
        self._sample = self._parse(summary)
        self._active = False
        self._hover = False
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        theme.register_painted(self)

    @staticmethod
    def _parse(s):
        t = theme.tokens()
        if isinstance(s, dict):
            return (s.get("background", t.background), s.get("accent", t.accent), s.get("accentAlt", t.accentAlt))
        if isinstance(s, (tuple, list)) and len(s) >= 3:
            return tuple(s[:3])
        return (t.background, t.accent, t.accentAlt)

    def set_active(self, v: bool):
        self._active = bool(v)
        self.update()

    def set_summary(self, summary):
        self._sample = self._parse(summary)
        self.update()

    def _strip_h(self):
        return self.fontMetrics().height() * 2

    def sizeHint(self):
        t = theme.tokens()
        m = t.space3
        return QSize(self.fontMetrics().height() * 8, 2 * m + self._strip_h() + t.space2 + 2 * self.fontMetrics().height() + t.space2)

    def minimumSizeHint(self):
        return QSize(self.fontMetrics().height() * 5, self.sizeHint().height())

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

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
        bgc, acc, alt = self._sample
        w, h = self.width(), self.height()
        card = t.card
        strong = self._active or self._hover
        outer = acc if strong else we_theme.blend(acc, card, 0.45)
        inner = we_theme.blend(acc, card, 0.80 if strong else 0.30)
        m = t.space3
        x0, x1, y0 = m, w - m - 1, m
        sh = self._strip_h()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        wd = 2 if self._active else 1
        if t.style == "CYBERPUNK":
            p.setPen(QPen(QColor(outer), wd))
            p.setBrush(QColor(card))
            p.drawRect(QRectF(1, 1, w - 3, h - 3))
            p.setPen(QPen(QColor(inner), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(5, 5, w - 11, h - 11))
            third = (x1 - x0) / 3.0
            p.setPen(Qt.NoPen)
            for i, col in enumerate((bgc, acc, alt)):
                p.setBrush(QColor(col))
                p.drawRect(QRectF(x0 + i * third, y0, third, sh))
            p.setPen(QPen(QColor(we_theme.blend(acc, card, 0.5)), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(x0, y0, x1 - x0, sh))
        else:
            p.setPen(QPen(QColor(outer), wd))
            p.setBrush(QColor(card))
            rr = t.radiusM
            p.drawRoundedRect(QRectF(1, 1, w - 3, h - 3), rr, rr)
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(x0, y0, x1 - x0, sh), t.radiusS, t.radiusS)
            p.setClipPath(clip)
            third = (x1 - x0) / 3.0
            p.setPen(Qt.NoPen)
            for i, col in enumerate((bgc, acc, alt)):
                p.setBrush(QColor(col))
                p.drawRect(QRectF(x0 + i * third, y0, third + 1, sh))
            p.setClipping(False)
        p.setPen(QColor(t.text))
        f = self.font()
        p.setFont(f)
        p.drawText(QRectF(8, y0 + sh + t.space2, w - 16, h - (y0 + sh + t.space2)), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                   t.format_label(self._name))
        p.end()


# ====================================================================== title bar
_titlebar_hooked = weakref.WeakSet()


def _paint_titlebar(w):
    try:
        t = theme.tokens()
        we_theme.set_window_dark_mode(int(w.winId()), t.is_dark, caption_hex=t.surface, text_hex=t.text,
                                      border_hex=(t.accent if t.style == "CYBERPUNK" else t.border))
    except Exception:
        pass


def apply_title_bar(window: QWidget) -> None:
    """Coloured Windows title bar like Tk. Call once per top-level window after show(); re-applies on theme_changed."""
    _paint_titlebar(window)
    if window not in _titlebar_hooked:
        _titlebar_hooked.add(window)
        ref = weakref.ref(window)

        def again():
            w = ref()
            if w is not None:
                _paint_titlebar(w)
        theme.bus.theme_changed.connect(again)
