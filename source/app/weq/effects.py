"""Motion and ambient visual effects for PySide6 widgets."""

from __future__ import annotations

import math
import os
import random
from typing import Iterable, Optional

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QWidget


def _motion_level() -> str:
    if os.environ.get("WE_TEST_MODE") == "1":
        return "none"
    try:
        from weq.theme import tokens  # type: ignore

        tok = tokens()
        return getattr(tok, "motionLevel", "full") or "full"
    except Exception:
        return "full"


def _dur_ms(attr: str, default: int) -> int:
    try:
        from weq.theme import tokens  # type: ignore

        tok = tokens()
        return int(getattr(tok, attr, default) or default)
    except Exception:
        return default


def _ui_effects_enabled() -> bool:
    if _motion_level() == "none":
        return False
    try:
        from weq.theme import tokens  # type: ignore

        return bool(getattr(tokens(), "uiEffects", True))
    except Exception:
        return True


def rise_in(widgets: Iterable[QWidget]) -> None:
    """Stagger up to 8 widgets fading/rising in over durEmphasis."""
    if _motion_level() == "none":
        return
    stagger = _dur_ms("durStagger", 50)
    dur = _dur_ms("durEmphasis", 420)
    for i, w in enumerate(list(widgets)[:8]):
        if w is None:
            continue
        eff = QGraphicsOpacityEffect(w)
        eff.setOpacity(0.0)
        w.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", w)
        anim.setDuration(dur)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        w._rise_anim = anim  # type: ignore[attr-defined]
        QTimer.singleShot(i * stagger, anim.start)


def pop_in(win: QWidget) -> None:
    """Fade a window/dialog in over durStd."""
    if win is None:
        return
    if _motion_level() == "none":
        win.setWindowOpacity(1.0)
        return
    dur = _dur_ms("durStd", 240)
    win.setWindowOpacity(0.0)
    anim = QPropertyAnimation(win, b"windowOpacity", win)
    anim.setDuration(dur)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    win._pop_anim = anim  # type: ignore[attr-defined]
    anim.start()


def count_to(label: QLabel, start: float, end: float, fmt: str = "{:.0f}") -> None:
    """Animate numeric label text from start to end over 400ms."""
    if label is None:
        return
    if _motion_level() == "none":
        label.setText(fmt.format(end))
        return
    anim = QVariantAnimation(label)
    anim.setDuration(400)
    anim.setStartValue(float(start))
    anim.setEndValue(float(end))
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.valueChanged.connect(lambda v: label.setText(fmt.format(float(v))))
    label._count_anim = anim  # type: ignore[attr-defined]
    anim.start()


def decode_text(label: QLabel, final_text: str) -> None:
    """Decode label text from random glyphs left-to-right (full motion only)."""
    if label is None:
        return
    if _motion_level() != "full":
        label.setText(final_text)
        return
    glyphs = "#$%&@*+=<>/\\ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    n = max(1, len(final_text))
    anim = QVariantAnimation(label)
    anim.setDuration(_dur_ms("durEmphasis", 420))
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)

    def _step(val: float) -> None:
        t = float(val)
        if t >= 1.0:
            label.setText(final_text)
            return
        out = "".join(
            ch if (ch == " " or t > (i / n)) else random.choice(glyphs)
            for i, ch in enumerate(final_text)
        )
        label.setText(out)

    anim.valueChanged.connect(_step)
    label._decode_anim = anim  # type: ignore[attr-defined]
    anim.start()


def flash(widget: QWidget) -> None:
    """Briefly pulse widget opacity to draw attention."""
    if widget is None or not _ui_effects_enabled():
        return
    eff = widget.graphicsEffect()
    if not isinstance(eff, QGraphicsOpacityEffect):
        eff = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(eff)
    anim = QPropertyAnimation(eff, b"opacity", widget)
    anim.setDuration(_dur_ms("durEmphasis", 420))
    anim.setStartValue(0.35)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutQuad)
    widget._flash_anim = anim  # type: ignore[attr-defined]
    anim.start()


def shake(widget: QWidget) -> None:
    """3-cycle horizontal shake on validation failure."""
    if widget is None or not _ui_effects_enabled():
        return
    base: QPoint = widget.pos()
    anim = QVariantAnimation(widget)
    anim.setDuration(200)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)

    def _step(val: float) -> None:
        t = float(val)
        if t >= 1.0:
            widget.move(base)
            return
        dx = int(round(6.0 * math.sin(t * math.pi * 6.0)))
        widget.move(base.x() + dx, base.y())

    anim.valueChanged.connect(_step)
    anim.finished.connect(lambda: widget.move(base))
    widget._shake_anim = anim  # type: ignore[attr-defined]
    anim.start()


def breathe(widget: QWidget, active: bool = True) -> None:
    """Gentle opacity pulse on a highlighted widget (full motion only)."""
    if widget is None:
        return
    old_timer: Optional[QTimer] = getattr(widget, "_breathe_timer", None)
    if old_timer is not None:
        old_timer.stop()
        old_timer.deleteLater()
        widget._breathe_timer = None  # type: ignore[attr-defined]
    if not active or _motion_level() != "full":
        if isinstance(widget.graphicsEffect(), QGraphicsOpacityEffect):
            widget.graphicsEffect().setOpacity(1.0)
        return
    eff = widget.graphicsEffect()
    if not isinstance(eff, QGraphicsOpacityEffect):
        eff = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(eff)
    phase = {"p": 0}
    timer = QTimer(widget)
    timer.setInterval(60)

    def _tick() -> None:
        if _motion_level() != "full":
            eff.setOpacity(1.0)
            timer.stop()
            return
        t = 0.5 + 0.5 * math.sin(phase["p"] * 0.25)
        phase["p"] += 1
        eff.setOpacity(0.72 + 0.28 * t)

    timer.timeout.connect(_tick)
    widget._breathe_timer = timer  # type: ignore[attr-defined]
    timer.start()


def run_boot_line(widget: QWidget) -> None:
    """Cyberpunk boot-line reveal on a header/separator widget."""
    if widget is None or _motion_level() == "none":
        return
    flash(widget)


def tick_title_glitch(label: QLabel, base_text: str) -> None:
    """Subtle Cyberpunk title glitch effect (full motion only)."""
    if label is None or _motion_level() != "full":
        return
    decode_text(label, base_text)
