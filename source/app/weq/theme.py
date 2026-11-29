"""Theme engine: we_theme tokens -> one QSS string, glow effects, fast live path for sliders."""
from __future__ import annotations

import copy
import pathlib
import sys
import weakref

from PySide6.QtCore import QEvent, QObject, QTimer, Signal, Qt
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QLabel, QPushButton, QWidget

import we_theme

FAST_KEYS = {"glow", "cornerFactor"}      # change only painted widgets + glow; QSS follows when the slider rests
FRAME_MS = 16
QSS_IDLE_MS = 150
SAVE_MS = 400


class _Bus(QObject):
    theme_changed = Signal()     # after a new QSS is applied
    live_changed = Signal()      # fast path: tokens changed, painted widgets updated, QSS may follow


bus = _Bus()
theme_changed = bus.theme_changed

_theme_data = None
_tokens = None
_fonts_ready = False
_painted = weakref.WeakSet()          # custom painted widgets (ShapeButton, Card, GradientSlider)
_pending = {}
_frame_timer = None
_qss_timer = None
_save_timer = None
_filter = None
_last_qss = ""


# ---------------------------------------------------------------- fonts
def _font_dir() -> pathlib.Path:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return pathlib.Path(base) / "assets" / "fonts"
    return pathlib.Path(__file__).resolve().parents[2] / "assets" / "fonts"


def load_fonts() -> bool:
    global _fonts_ready
    if _fonts_ready:
        return True
    n = 0
    for f in sorted(_font_dir().glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(f)) >= 0:
            n += 1
    _fonts_ready = n > 0
    return _fonts_ready


def _family(name: str) -> str:
    fams = set(QFontDatabase.families())
    if name in fams:
        return name
    return "Consolas" if "Consolas" in fams else "Segoe UI"


def _font_css(spec) -> str:
    fam, size = spec[0], spec[1]
    weight = "bold" if len(spec) > 2 and spec[2] == "bold" else "normal"
    return f'font-family: "{_family(fam)}"; font-size: {size}pt; font-weight: {weight};'


# ---------------------------------------------------------------- state
def theme_data() -> dict:
    global _theme_data
    if _theme_data is None:
        _theme_data = we_theme.load_theme()
    return _theme_data


def tokens():
    global _tokens
    if _tokens is None:
        _tokens = we_theme.resolve_tokens(theme_data())
    return _tokens


def register_painted(w: QWidget) -> None:
    """Custom painted widgets call this so the fast path can repaint them."""
    _painted.add(w)


def style_titlebar(w: QWidget) -> None:
    """Kept for compatibility: use weq.widgets.apply_title_bar."""
    from weq.widgets.chrome import apply_title_bar
    apply_title_bar(w)


# ---------------------------------------------------------------- QSS
_QSS = """
* { color: @text@; @fontBody@ }
QWidget { background: transparent; selection-background-color: @accent@; selection-color: @onAccent@; }
QMainWindow, QDialog, QWidget#page { background: @background@; }
QToolTip { background: @tooltipBg@; color: @tooltipFg@; border: 1px solid @tooltipBorder@; padding: 4px 6px; }

QLabel#title { @fontTitle@ color: @text@; }
QLabel#caption { @fontCaption@ color: @labelAlt@; }
QLabel#secondary { color: @textSecondary@; }
QLabel#accentText { color: @accent@; }
QLabel#dropCompact { @fontButton@ color: @dropColor@; }
QLabel#dropTitle { @dropFont@ color: @dropColor@; }
QLabel#error { color: @danger@; }
QLabel#ok { color: @success@; }
QLabel#warn { color: @warning@; }

QFrame#card { background: @card@; border: @bw@px solid @border@; border-radius: @radiusM@px; }
QFrame#card QLabel, QFrame#card QCheckBox, QFrame#card QRadioButton { background: transparent; border: none; }

QPushButton { @fontButton@ background: @surfaceVariant@; color: @text@; border: @bw@px solid @accentBorder@;
  border-radius: @radiusS@px; padding: 6px 14px; min-height: @ctl@px; }
QPushButton:hover { background: @accent10@; border-color: @accent@; }
QPushButton:pressed { background: @accent20@; }
QPushButton:disabled { color: @textDisabled@; border-color: @border@; background: @surface@; }
QPushButton:focus { border-color: @focusRing@; }
QPushButton[size="small"] { padding: 2px 8px; min-height: 0px; }
QPushButton[variant="primary"] { background: @accent@; color: @onAccent@; border-color: @accent@; }
QPushButton[variant="primary"]:hover { background: @accentHover@; }
QPushButton[variant="primary"]:pressed { background: @accentPressed@; }
QPushButton[variant="primary"]:disabled { background: @surfaceVariant@; color: @textDisabled@; border-color: @border@; }
QPushButton[variant="secondary"] { background: @surfaceVariant@; color: @text@; }
QPushButton[variant="tertiary"] { background: transparent; border-color: transparent; color: @accent@; }
QPushButton[variant="tertiary"]:hover { background: @accent10@; }
QPushButton[variant="tertiary"]:disabled { color: @textDisabled@; }
QPushButton[variant="danger"] { background: @danger@; color: @onDanger@; border-color: @danger@; }
QPushButton[variant="danger"]:hover { background: @dangerHover@; }
QPushButton[variant="danger"]:disabled { background: @surfaceVariant@; color: @textDisabled@; border-color: @border@; }

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {
  background: @surface@; color: @text@; border: @bw@px solid @border@; border-radius: @radiusS@px; padding: 4px 8px; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus { border-color: @accent@; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled { color: @textDisabled@; }
QComboBox { min-height: @ctlIn@px; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: @surfaceVariant@; color: @text@; border: 1px solid @border@;
  selection-background-color: @accent20@; selection-color: @text@; outline: none; }

QCheckBox, QRadioButton { spacing: 8px; background: transparent; }
QCheckBox:disabled, QRadioButton:disabled { color: @textDisabled@; }

QListView, QListWidget, QTreeView, QTableView { background: @card@; border: @bw@px solid @border@; border-radius: @radiusS@px; outline: none; }
QListView::item:selected, QListWidget::item:selected { background: @surfaceVariant@; color: @text@; }
QHeaderView::section { background: @surfaceVariant@; color: @textSecondary@; border: none; padding: 4px 8px; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }
QScrollBar::handle:vertical, QScrollBar::handle:horizontal { background: @accent35@; border-radius: @scrollR@px; min-height: 24px; min-width: 24px; }
QScrollBar::handle:hover { background: @accent60@; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; border: none; height: 0; width: 0; }

QProgressBar { background: @surfaceVariant@; border: none; border-radius: @radiusSmall@px; max-height: 6px; text-align: center; }
QProgressBar::chunk { background: @accent@; border-radius: @radiusSmall@px; }

QTabWidget::pane { border: @bw@px solid @border@; border-radius: @radiusS@px; top: -1px; }
QTabBar::tab { background: transparent; color: @textSecondary@; padding: 6px 14px; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: @accent@; border-bottom-color: @accent@; }
QTabBar::tab:hover { color: @text@; }

QMenu { background: @surfaceVariant@; border: 1px solid @border@; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: @radiusSmall@px; }
QMenu::item:selected { background: @accent20@; }
QMenu::separator { height: 1px; background: @divider@; margin: 4px 8px; }

QGroupBox { border: @bw@px solid @border@; border-radius: @radiusS@px; margin-top: 10px; padding-top: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; color: @labelAlt@; }
QSlider::groove:horizontal { height: 4px; background: @surfaceVariant@; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @accent@; border-radius: 2px; }
QSlider::handle:horizontal { background: @accent@; width: 14px; margin: -6px 0; border-radius: @handleR@px; }
"""


def build_qss(tok=None) -> str:
    t = tok or tokens()
    load_fonts()
    on_danger = we_theme.get_on_accent(t.danger)
    vals = {
        "text": t.text, "textSecondary": t.textSecondary, "textDisabled": t.textDisabled,
        "accent": t.accent, "onAccent": t.onAccent, "accentHover": t.accentHover, "accentPressed": t.accentPressed,
        "accent10": t.accent10, "accent20": t.accent20, "accent35": t.accent35, "accent60": t.accent60,
        "background": t.background, "surface": t.surface, "surfaceVariant": t.surfaceVariant, "card": t.card,
        "border": t.border, "divider": t.divider, "accentBorder": t.accentBorder, "focusRing": t.focusRing,
        "danger": t.danger, "dangerHover": we_theme.blend("#ffffff" if t.is_dark else "#000000", t.danger, 0.18),
        "onDanger": on_danger, "success": t.success, "warning": t.warning, "labelAlt": t.labelAlt,
        "tooltipBg": t.tooltipBg, "tooltipFg": t.tooltipFg, "tooltipBorder": t.tooltipBorder,
        "bw": str(t.borderWidth), "radiusS": str(t.radiusS), "radiusM": str(t.radiusM),
        "radiusSmall": str(min(t.radiusS, 4)), "ctl": str(max(16, t.controlHeight - 16)), "ctlIn": str(max(16, t.controlHeight - 12)),
        "fontBody": _font_css(t.fontBody), "fontTitle": _font_css(t.fontTitle),
        "handleR": "0" if t.style == "CYBERPUNK" else "7", "scrollR": "0" if t.style == "CYBERPUNK" else "5",
        "dropFont": _font_css(t.fontTitle if t.style == "CYBERPUNK" else t.fontBodyBold),
        "dropColor": t.accent if t.style == "CYBERPUNK" else t.text,
        "fontCaption": _font_css(t.fontCaption), "fontButton": _font_css(t.fontButton),
    }
    out = _QSS
    for k in sorted(vals, key=len, reverse=True):
        out = out.replace(f"@{k}@", vals[k])
    from weq.widgets import chrome
    return out + chrome.chrome_qss(t)


# ---------------------------------------------------------------- glow
def _wants_glow(w: QWidget, tok) -> bool:
    if isinstance(w, QLabel) and w.objectName() == "accentText":
        return True
    if (tok.style == "CYBERPUNK" and type(w) is QPushButton and w.property("variant") == "primary"):
        return True
    return bool(w.property("glow"))


def _apply_glow(w: QWidget, tok) -> None:
    strength = tok.glowStrength
    if strength <= 0 or not _wants_glow(w, tok):
        if getattr(w, "_weq_glow", None) is not None:
            w.setGraphicsEffect(None)
            w._weq_glow = None
            w._weq_glow_sig = None
        return
    sig = (tok.accent, round(strength, 3))
    if getattr(w, "_weq_glow_sig", None) == sig and getattr(w, "_weq_glow", None) is not None:
        return
    eff = getattr(w, "_weq_glow", None)
    if eff is None:
        eff = QGraphicsDropShadowEffect(w)
        eff.setOffset(0, 0)
        w._weq_glow = eff
        w.setGraphicsEffect(eff)
    c = QColor(tok.accent)
    c.setAlphaF(min(1.0, 0.35 + 0.65 * strength))
    eff.setColor(c)
    eff.setBlurRadius(4 + 24 * strength)
    w._weq_glow_sig = sig


def apply_glows() -> None:
    app = QApplication.instance()
    if app is None:
        return
    tok = tokens()
    for w in app.allWidgets():
        if isinstance(w, (QLabel, QPushButton)):
            _apply_glow(w, tok)


class _ShowFilter(QObject):
    """Glow for widgets created after the last theme apply."""
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and isinstance(obj, (QLabel, QPushButton)):
            _apply_glow(obj, tokens())
        return False


# ---------------------------------------------------------------- apply
_glow_on = None


def _repaint_painted(relayout: bool = True) -> None:
    """relayout=False (slider path): repaint visible widgets only; sizes change only when glow flips on/off."""
    global _glow_on
    on = tokens().glowStrength > 0
    flip = (_glow_on is not None and on != _glow_on)
    _glow_on = on
    for w in list(_painted):
        try:
            if relayout or flip:
                w.updateGeometry()
            if relayout or flip or w.isVisible():
                w.update()
        except RuntimeError:
            pass


def _apply_qss() -> None:
    global _last_qss
    app = QApplication.instance()
    if app is None:
        return
    qss = build_qss()
    if qss != _last_qss:
        app.setStyleSheet(qss)
        _last_qss = qss
    apply_glows()
    _repaint_painted()
    bus.theme_changed.emit()


def init(app: QApplication | None = None) -> None:
    """Call once after QApplication exists: Fusion style, fonts, first QSS, timers."""
    global _frame_timer, _qss_timer, _save_timer, _filter
    app = app or QApplication.instance()
    app.setStyle("Fusion")
    load_fonts()
    _frame_timer = QTimer()
    _frame_timer.setSingleShot(True)
    _frame_timer.setInterval(FRAME_MS)
    _frame_timer.timeout.connect(_flush)
    _qss_timer = QTimer()
    _qss_timer.setSingleShot(True)
    _qss_timer.setInterval(QSS_IDLE_MS)
    _qss_timer.timeout.connect(_apply_qss)
    _save_timer = QTimer()
    _save_timer.setSingleShot(True)
    _save_timer.setInterval(SAVE_MS)
    _save_timer.timeout.connect(save_now)
    _filter = _ShowFilter()
    app.installEventFilter(_filter)
    from weq.widgets import chrome
    chrome.install(app)
    _apply_qss()


def apply(theme_data_new: dict) -> None:
    """Full apply: replace the theme, new QSS, emit theme_changed."""
    global _theme_data, _tokens
    _theme_data = copy.deepcopy(theme_data_new)
    _tokens = we_theme.resolve_tokens(_theme_data)
    _pending.clear()
    _apply_qss()
    _schedule_save()


def _set_key(key: str, value) -> None:
    d = theme_data()
    if key.startswith("roles."):
        d.setdefault("roles", {})[key[6:]] = value
    else:
        d[key] = value


def apply_live(key: str, value) -> None:
    """Slider path: cheap; one restyle per frame (16 ms single shot), save debounced 400 ms."""
    _pending[key] = value
    if _frame_timer is None:      # not initialised (tests without init): apply at once
        _flush()
        return
    if not _frame_timer.isActive():
        _frame_timer.start()
    _schedule_save()


def _flush() -> None:
    global _tokens
    if not _pending:
        return
    keys = set(_pending)
    for k, v in _pending.items():
        _set_key(k, v)
    _pending.clear()
    _tokens = we_theme.resolve_tokens(theme_data())
    if keys <= FAST_KEYS and _qss_timer is not None:
        apply_glows()
        _repaint_painted(relayout=False)
        bus.live_changed.emit()
        _qss_timer.start()          # QSS radius/colours catch up when the slider rests
    else:
        if _qss_timer is not None:
            _qss_timer.stop()
        _apply_qss()


def _schedule_save() -> None:
    if _save_timer is not None:
        _save_timer.start()


def save_now() -> None:
    we_theme.save_theme(theme_data())
