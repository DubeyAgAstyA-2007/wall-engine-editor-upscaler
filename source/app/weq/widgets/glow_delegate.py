"""Item delegate that paints a glowing accent selection border for multi-select lists."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from weq import theme


class GlowItemDelegate(QStyledItemDelegate):
    """Draw a rounded neon-like accent border and outer glow for selected list items."""

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        if option.state & QStyle.StateFlag.State_Selected:
            accent = QColor(theme.tokens().accent)
            rect = QRectF(option.rect).adjusted(3.0, 3.0, -3.0, -3.0)
            radius = max(0.0, min(6.0, rect.width() / 2.0, rect.height() / 2.0))

            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            fill = QColor(accent)
            fill.setAlphaF(0.12)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, radius, radius)

            painter.setBrush(Qt.BrushStyle.NoBrush)
            for width, alpha in ((6.0, 0.12), (4.5, 0.24), (3.2, 0.42)):
                glow = QColor(accent)
                glow.setAlphaF(alpha)
                painter.setPen(QPen(glow, width))
                painter.drawRoundedRect(rect, radius, radius)

            painter.setPen(QPen(accent, 2.0))
            painter.drawRoundedRect(rect, radius, radius)
            painter.restore()

            opt = QStyleOptionViewItem(option)
            opt.state &= ~(QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_HasFocus)
            super().paint(painter, opt, index)
            return

        super().paint(painter, option, index)
