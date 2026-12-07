"""Simple reusable PySide6 widgets owned by Gemini."""

from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QLinearGradient,
    QPainter,
    QPaintEvent,
    QPalette,
    QPen,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


def _get_tokens() -> Optional[object]:
    """Return current theme tokens from Claude's weq.theme if available."""
    try:
        from weq.theme import tokens as _tokens  # type: ignore

        return _tokens()
    except Exception:
        return None


def _token_color(attr: str, fallback: QColor) -> QColor:
    tok = _get_tokens()
    if tok is not None:
        val = getattr(tok, attr, None)
        if isinstance(val, str) and val:
            c = QColor(val)
            if c.isValid():
                return c
    return fallback


def make_button(
    text: str,
    variant: str = "secondary",
    size: str = "normal",
    parent: Optional[QWidget] = None,
) -> QPushButton:
    """Create a Claude ShapeButton if available, falling back to styled QPushButton."""
    try:
        from weq.widgets import ShapeButton  # type: ignore

        return ShapeButton(text, variant=variant, size=size, parent=parent)
    except Exception:
        btn = QPushButton(text, parent)
        btn.setProperty("variant", variant)
        if size != "normal":
            btn.setProperty("size", size)
        return btn


def attach_background(widget: QWidget) -> Optional[QWidget]:
    """Attach Claude's BackgroundLayer as the bottom child of widget if available."""
    try:
        from weq.widgets import BackgroundLayer  # type: ignore

        bg = BackgroundLayer(widget)
        bg.lower()
        bg.resize(widget.size())
        return bg
    except Exception:
        return None


def apply_window_chrome(win: QWidget) -> None:
    """Call Claude's apply_title_bar(win) if available."""
    try:
        from weq.widgets import apply_title_bar  # type: ignore

        apply_title_bar(win)
    except Exception:
        pass


class StatusDot(QWidget):
    """Small status indicator circle painted according to state."""

    VALID_STATES = ("idle", "busy", "ok", "error")

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._state = "idle"
        self._pulse_on = True
        self._timer = QTimer(self)
        self._timer.setInterval(550)
        self._timer.timeout.connect(self._on_tick)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setMinimumSize(14, 14)

    def sizeHint(self):
        fm = self.fontMetrics()
        side = max(12, min(18, fm.height()))
        return super().sizeHint().expandedTo(self.minimumSize()).boundedTo(
            self.maximumSize()
        ) if False else self._calc_hint(side)

    def _calc_hint(self, side: int):
        from PySide6.QtCore import QSize

        return QSize(side, side)

    def state(self) -> str:
        return self._state

    def set_state(self, state: str) -> None:
        if state not in self.VALID_STATES:
            state = "idle"
        self._state = state
        if state == "busy":
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._pulse_on = True
        self.update()

    def _on_tick(self) -> None:
        self._pulse_on = not self._pulse_on
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pal = self.palette()

        if self._state == "ok":
            col = _token_color("success", pal.color(QPalette.ColorRole.Link))
        elif self._state == "error":
            col = _token_color("danger", pal.color(QPalette.ColorRole.Highlight))
        elif self._state == "busy":
            base = _token_color("accent", pal.color(QPalette.ColorRole.Highlight))
            col = QColor(base)
            if not self._pulse_on:
                col.setAlphaF(0.45)
        else:
            col = _token_color("textDim", pal.color(QPalette.ColorRole.Mid))

        d = max(6.0, min(self.width(), self.height()) - 4.0)
        x = (self.width() - d) / 2.0
        y = (self.height() - d) / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(col)
        tok = _get_tokens()
        if tok is not None and getattr(tok, "style", "") == "CYBERPUNK":
            painter.drawRect(QRectF(x, y, d, d))      # no circles in Cyberpunk
        else:
            painter.drawEllipse(QRectF(x, y, d, d))


class GradientProgress(QWidget):
    """Thin horizontal progress bar painted with a theme-aware linear gradient."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._value = 0.0
        self._error = False
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(8)
        self.setMaximumHeight(12)

    def value(self) -> float:
        return self._value

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(100.0, float(value)))
        self.update()

    def set_error(self, is_error: bool) -> None:
        self._error = bool(is_error)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pal = self.palette()

        trough = _token_color("card", pal.color(QPalette.ColorRole.Base))
        border = _token_color("border", pal.color(QPalette.ColorRole.Mid))
        rect = QRectF(0.5, 0.5, max(1.0, self.width() - 1.0), max(1.0, self.height() - 1.0))

        tok = _get_tokens()
        radius = 0.0 if (tok is not None and getattr(tok, "style", "") == "CYBERPUNK") else 3.0

        painter.setPen(QPen(border, 1.0))
        painter.setBrush(trough)
        painter.drawRoundedRect(rect, radius, radius)

        if self._value <= 0.0:
            return

        fill_w = max(2.0, (rect.width() - 2.0) * (self._value / 100.0))
        fill_rect = QRectF(rect.x() + 1.0, rect.y() + 1.0, fill_w, max(1.0, rect.height() - 2.0))

        if self._error:
            c0 = _token_color("danger", pal.color(QPalette.ColorRole.Highlight))
            c1 = c0
        else:
            hl = pal.color(QPalette.ColorRole.Highlight)
            c0 = _token_color("accent", hl)
            c1 = _token_color("accentAlt", hl)

        grad = QLinearGradient(fill_rect.left(), 0.0, fill_rect.right(), 0.0)
        grad.setColorAt(0.0, c0)
        grad.setColorAt(1.0, c1)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawRoundedRect(fill_rect, max(0.0, radius - 1.0), max(0.0, radius - 1.0))


class _ToastBanner(QLabel):
    """Frameless transient toast notification."""

    def __init__(self, parent: QWidget, text: str, kind: str, ms: int) -> None:
        super().__init__(text, parent, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setObjectName("ok" if kind == "ok" else ("error" if kind == "error" else "caption"))
        self.setMargin(10)
        self.adjustSize()

        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.setDuration(280)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._anim.finished.connect(self.close)

        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.timeout.connect(self._anim.start)
        self._hold_timer.start(max(300, int(ms)))


def show_toast(parent: Optional[QWidget], text: str, kind: str = "info", ms: int = 3000) -> _ToastBanner:
    """Show a small frameless label at the bottom-centre of parent that fades out."""
    banner = _ToastBanner(parent, text, kind, ms) if parent is not None else _ToastBanner(None, text, kind, ms)
    if parent is not None and parent.isVisible():
        top_left = parent.mapToGlobal(QPoint(0, 0))
        x = top_left.x() + max(0, (parent.width() - banner.width()) // 2)
        y = top_left.y() + max(0, parent.height() - banner.height() - 24)
        banner.move(x, y)
    banner.show()
    return banner


class DropZone(QFrame):
    """Folder drop area: HUD corner brackets, click anywhere to browse (like the Tk zone)."""

    dropped = Signal(list)
    browse_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._compact = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(6)

        self.title_label = QLabel(self)
        self.title_label.setObjectName("dropTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)

        self.sub_label = QLabel("or click to browse Steam Workshop", self)
        self.sub_label.setObjectName("caption")
        self.sub_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sub_label.setWordWrap(True)
        for w in (self.title_label, self.sub_label):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        # Tk has no button here (the whole zone is clickable); kept hidden for the API
        self.browse_btn = make_button("Browse...", variant="primary", parent=self)
        self.browse_btn.clicked.connect(self.browse_clicked.emit)
        self.browse_btn.hide()

        layout.addWidget(self.title_label)
        layout.addWidget(self.sub_label)
        self._retext()
        try:
            from weq import theme
            theme.bus.theme_changed.connect(self._retext)
        except Exception:
            pass

    def _retext(self, *_a) -> None:
        try:
            from weq import theme
            fmt = theme.tokens().format_label
        except Exception:
            fmt = str
        if self._compact:
            self.title_label.setText("▣  " + fmt("Drop more wallpapers here or click to browse"))
        else:
            self.title_label.setText("▣  " + fmt("Drop a Wallpaper Folder Here"))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.browse_clicked.emit()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        try:
            from weq import theme
            t = theme.tokens()
            if getattr(t, "style", "") != "CYBERPUNK":
                return
            col = QColor(t.accent)
        except Exception:
            return
        p = QPainter(self)
        p.setPen(QPen(col, 2))
        r = self.rect().adjusted(6, 6, -7, -7)
        n = max(10, min(22, r.height() // 4))
        for x, y, dx, dy in ((r.left(), r.top(), 1, 1), (r.right(), r.top(), -1, 1),
                             (r.left(), r.bottom(), 1, -1), (r.right(), r.bottom(), -1, -1)):
            p.drawLine(x, y, x + dx * n, y)
            p.drawLine(x, y, x, y + dy * n)
        p.end()

    def set_compact(self, compact: bool) -> None:
        self._compact = bool(compact)
        self.sub_label.setVisible(not self._compact)
        self.title_label.setObjectName("dropCompact" if self._compact else "dropTitle")
        self.title_label.style().unpolish(self.title_label)
        self.title_label.style().polish(self.title_label)
        self._retext()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if any(os.path.isdir(p) for p in paths):
                event.acceptProposedAction()
                return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasUrls():
            dirs = [
                u.toLocalFile()
                for u in event.mimeData().urls()
                if u.isLocalFile() and os.path.isdir(u.toLocalFile())
            ]
            if dirs:
                event.acceptProposedAction()
                self.dropped.emit(dirs)
                return
        event.ignore()


class LogPanel(QWidget):
    """Read-only activity log panel with smart bottom auto-scroll."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._lines: list[str] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.text_edit = QPlainTextEdit(self)
        self.text_edit.setReadOnly(True)
        self.text_edit.setMaximumBlockCount(5000)
        self.text_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        layout.addWidget(self.text_edit)

    def append(self, line: str) -> None:
        sb = self.text_edit.verticalScrollBar()
        at_bottom = sb.value() >= max(0, sb.maximum() - 4)
        self._lines.append(line)
        if len(self._lines) > 5000:
            self._lines = self._lines[-5000:]
        self.text_edit.appendPlainText(line)
        if at_bottom:
            sb.setValue(sb.maximum())

    def clear(self) -> None:
        self._lines.clear()
        self.text_edit.clear()

    def lines(self) -> list[str]:
        return list(self._lines)
