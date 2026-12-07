"""Item delegate that paints a glowing accent selection border for multi-select lists."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPen
from PySide6.QtWidgets import QApplication, QListView, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from weq import theme


class GlowItemDelegate(QStyledItemDelegate):
    """Draw a rounded neon-like accent border and outer glow for selected list items."""

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> QSize:
        # in a grid view every item fills its cell, so all boxes are the same size whatever the title length
        view = self.parent()
        grid = view.gridSize() if isinstance(view, QListView) else QSize()
        return QSize(grid.width() - 8, grid.height() - 8) if grid.isValid() else super().sizeHint(option, index)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        if option.state & QStyle.StateFlag.State_Selected:
            accent = QColor(theme.tokens().accent)
            rect = QRectF(option.rect).adjusted(3.0, 3.0, -3.0, -3.0)
            radius = 0.0 if theme.tokens().style == "CYBERPUNK" else max(0.0, min(6.0, rect.width() / 2.0, rect.height() / 2.0))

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
        else:
            opt = QStyleOptionViewItem(option)

        view = self.parent()
        win = view.window() if isinstance(view, QListView) else None
        hover_idx = getattr(win, "_hover_index", None)
        is_hovered = hover_idx is not None and hover_idx.isValid() and QModelIndex(hover_idx) == QModelIndex(index)
        movie = getattr(win, "_hover_movie", None) if is_hovered else None
        marquee_timer = getattr(win, "_marquee_timer", None) if is_hovered else None
        marquee_active = marquee_timer is not None and marquee_timer.isActive()

        if movie is None and not marquee_active:
            super().paint(painter, opt, index)
            return

        self.initStyleOption(opt, index)
        style = opt.widget.style() if opt.widget else QApplication.style()
        deco_rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemDecoration, opt, opt.widget)
        text_rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, opt.widget)

        if movie is not None:
            opt.icon = QIcon()
        if marquee_active:
            opt.text = ""
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)

        if movie is not None:
            pm = movie.currentPixmap()
            if not pm.isNull():
                dpr = pm.devicePixelRatio() or 1.0
                x = deco_rect.x() + (deco_rect.width() - pm.width() / dpr) / 2.0
                y = deco_rect.y() + (deco_rect.height() - pm.height() / dpr) / 2.0
                painter.drawPixmap(int(round(x)), int(round(y)), pm)

        if marquee_active:
            title = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
            offset = int(getattr(win, "_marquee_offset", 0))
            tw = opt.fontMetrics.horizontalAdvance(title)
            painter.save()
            painter.setClipRect(text_rect)
            painter.setFont(opt.font)
            painter.setPen(opt.palette.color(QPalette.ColorRole.Text))
            flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
            painter.drawText(QRect(text_rect.x() - offset, text_rect.y(), tw + 10, text_rect.height()), flags, title)
            painter.drawText(QRect(text_rect.x() - offset + tw + 40, text_rect.y(), tw + 10, text_rect.height()), flags, title)
            painter.restore()
