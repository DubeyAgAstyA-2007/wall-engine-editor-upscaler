"""Library browser window using ScanRunner and async thumbnail loading."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Optional

from PySide6.QtCore import QItemSelection, QItemSelectionModel, QObject, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMenu,
    QMainWindow,
    QVBoxLayout,
    QWidget,
)

import we_settings
from weq.widgets.glow_delegate import GlowItemDelegate
from weq.widgets.simple import (
    LogPanel,
    apply_window_chrome,
    attach_background,
    make_button,
)


def _log(text: str, source: str = "Library") -> None:
    try:
        from weq.log import log as _real_log  # type: ignore

        _real_log(text, source=source)
    except Exception:
        pass


def _run_in_pool(fn: Callable, *args: Any, on_done=None, on_error=None) -> None:
    try:
        from weq.workers import run_in_pool  # type: ignore

        run_in_pool(fn, *args, on_done=on_done, on_error=on_error)
    except Exception:
        try:
            res = fn(*args)
            if on_done:
                on_done(res)
        except Exception as exc:
            if on_error:
                on_error(exc)


class _FallbackScanRunner(QObject):
    batch = Signal(list)
    finished = Signal()

    def start(self, workshop_dir: str, projects_dir: str) -> None:
        self.finished.emit()


def _create_scan_runner(parent: QObject):
    try:
        from weq.workers import ScanRunner  # type: ignore

        return ScanRunner(parent)
    except Exception:
        return _FallbackScanRunner(parent)


def _load_pixmap_bytes(path: str) -> Optional[bytes]:
    p = Path(path)
    if p.is_file():
        return p.read_bytes()
    return None


class LibraryWindow(QMainWindow):
    """Browse Steam Workshop and wallpaper app project wallpapers."""

    SORTS = ("Subscription date", "Last updated", "Name", "File size")
    TYPES = ("All", "Scene", "Video", "Web", "Application")
    # same keys as Tk LIBRARY_SORTS: (key, newest first)
    SORT_KEYS = {
        "Subscription date": (lambda x: x.get("subscribed", 0) or 0, True),
        "Last updated": (lambda x: x.get("updated", 0) or 0, True),
        "Name": (lambda x: str(x.get("title", "")).casefold(), False),
        "File size": (lambda x: x.get("size_bytes", 0) or 0, True),
    }

    def __init__(
        self,
        main_app: Optional[Any] = None,
        on_add: Optional[Callable[[list[str]], None]] = None,
        parent: Optional[QWidget] = None,
        auto_scan: bool = True,
    ) -> None:
        super().__init__(parent)
        self.main_app = main_app
        self.on_add = on_add
        self.setWindowTitle("Wallpaper Library")
        self.setMinimumSize(500, 440)
        self.resize(900, 680)

        self._bg_layer: Optional[QWidget] = None
        self._chrome_applied = False
        self._entries: list[dict[str, Any]] = []
        self._runner = _create_scan_runner(self)
        self._runner.batch.connect(self._on_batch)
        self._runner.finished.connect(self._on_scan_finished)

        self._build_ui()

        QShortcut(QKeySequence(Qt.Key.Key_F5), self, self.rescan)
        QShortcut(QKeySequence("Ctrl+R"), self, self.rescan)

        if auto_scan and os.environ.get("WE_NO_AUTOSCAN") != "1":
            self.rescan()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._chrome_applied:
            self._chrome_applied = True
            apply_window_chrome(self)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._bg_layer is not None and self.centralWidget() is not None:
            self._bg_layer.resize(self.centralWidget().size())

    def _build_ui(self) -> None:
        page = QWidget(self)
        page.setObjectName("page")
        self.setCentralWidget(page)
        self._bg_layer = attach_background(page)

        root = QVBoxLayout(page)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)

        # Toolbar (2-row layout so 520px never squeezes Rescan)
        top1 = QHBoxLayout()
        top1.setSpacing(8)
        self.search_edit = QLineEdit(page)
        self.search_edit.setPlaceholderText("Search wallpapers...")
        self.search_edit.textChanged.connect(self._apply_filters)
        top1.addWidget(self.search_edit, 1)

        self.rescan_btn = make_button("Rescan", variant="secondary", size="small", parent=page)
        self.rescan_btn.setToolTip("Rescan library (F5 / Ctrl+R)")
        self.rescan_btn.clicked.connect(self.rescan)
        top1.addWidget(self.rescan_btn)
        root.addLayout(top1)

        top2 = QHBoxLayout()
        top2.setSpacing(8)
        self.type_cb = QComboBox(page)
        self.type_cb.addItems(list(self.TYPES))
        self.type_cb.currentTextChanged.connect(self._apply_filters)
        top2.addWidget(self.type_cb)

        self.sort_cb = QComboBox(page)
        self.sort_cb.addItems(list(self.SORTS))
        self.sort_cb.currentTextChanged.connect(self._apply_filters)
        top2.addWidget(self.sort_cb)

        self.show_hidden_cb = QCheckBox("Show hidden", page)
        self.show_hidden_cb.toggled.connect(self._apply_filters)
        top2.addWidget(self.show_hidden_cb)
        top2.addStretch(1)
        root.addLayout(top2)

        # Selection bar
        self.status_lbl = QLabel("Ready", page)
        self.status_lbl.setObjectName("secondary")
        root.addWidget(self.status_lbl)

        sel_bar = QHBoxLayout()
        sel_bar.setSpacing(8)
        self.select_all_btn = make_button("Select all visible", variant="tertiary", size="small", parent=page)
        self.select_all_btn.clicked.connect(self.select_all_visible)
        sel_bar.addWidget(self.select_all_btn)

        self.select_none_btn = make_button("Select none", variant="tertiary", size="small", parent=page)
        self.select_none_btn.clicked.connect(self.select_none)
        sel_bar.addWidget(self.select_none_btn)
        sel_bar.addStretch(1)
        root.addLayout(sel_bar)

        # IconMode grid
        self.model = QStandardItemModel(self)
        self.list_view = QListView(page)
        self.list_view.setItemDelegate(GlowItemDelegate(self.list_view))
        self.list_view.setModel(self.model)
        self.list_view.setViewMode(QListView.ViewMode.IconMode)
        self.list_view.setResizeMode(QListView.ResizeMode.Adjust)
        self.list_view.setWrapping(True)
        self.list_view.setSelectionMode(QListView.SelectionMode.ExtendedSelection)
        self.list_view.setIconSize(QSize(160, 100))
        self.list_view.setGridSize(QSize(190, 150))
        self.list_view.setSpacing(10)
        self.list_view.selectionModel().selectionChanged.connect(lambda *_: self._update_counter())
        self.list_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_view.customContextMenuRequested.connect(self._show_item_menu)
        root.addWidget(self.list_view, 1)

        # Collapsible log
        self.log_panel = LogPanel(page)
        self.log_panel.setVisible(False)
        root.addWidget(self.log_panel)

        # Footer
        bot = QHBoxLayout()
        bot.setSpacing(8)
        self.count_lbl = QLabel("0 selected", page)
        self.count_lbl.setObjectName("caption")
        bot.addWidget(self.count_lbl)

        bot.addStretch(1)

        self.log_btn = make_button("Show Log", variant="tertiary", size="small", parent=page)
        self.log_btn.clicked.connect(self._toggle_log)
        bot.addWidget(self.log_btn)

        self.add_btn = make_button("Add to queue", variant="primary", parent=page)
        self.add_btn.setEnabled(False)
        self.add_btn.clicked.connect(self.add_selected_to_queue)
        bot.addWidget(self.add_btn)

        self.close_btn = make_button("Close", variant="secondary", parent=page)
        self.close_btn.clicked.connect(self.close)
        bot.addWidget(self.close_btn)
        root.addLayout(bot)

    def _toggle_log(self) -> None:
        vis = not self.log_panel.isVisible()
        self.log_panel.setVisible(vis)
        self.log_btn.setText("Hide Log" if vis else "Show Log")

    def rescan(self) -> None:
        self._entries.clear()
        self.model.clear()
        s = we_settings.load()
        ws = s.get("workshopDir") or ""
        proj = s.get("projectsDir") or ""
        self.status_lbl.setText("Scanning library...")
        self.log_panel.append("Scanning wallpaper app library...")
        _log("Scanning wallpaper app library...")
        self._runner.start(ws, proj)

    def _on_batch(self, batch: list[dict[str, Any]]) -> None:
        self._entries.extend(batch)
        self._apply_filters()

    def _on_scan_finished(self) -> None:
        self.status_lbl.setText(f"{len(self._entries)} wallpaper(s) found")
        self.log_panel.append(f"Scan finished: {len(self._entries)} item(s)")

    def _apply_filters(self) -> None:
        q = self.search_edit.text().strip().lower()
        t_filter = self.type_cb.currentText().lower()
        show_hidden = self.show_hidden_cb.isChecked()
        hidden_ids = self._hidden_ids()

        filtered = []
        for it in self._entries:
            if not show_hidden and (it.get("auto_hidden") or it.get("wid") in hidden_ids):
                continue
            if q and q not in str(it.get("title", "")).lower():
                continue
            if t_filter != "all" and t_filter not in str(it.get("type", "")).lower():
                continue
            filtered.append(it)

        key, newest_first = self.SORT_KEYS.get(self.sort_cb.currentText(), self.SORT_KEYS["Subscription date"])
        filtered.sort(key=key, reverse=newest_first)

        self.model.clear()
        for it in filtered:
            title = str(it.get("title") or it.get("name") or Path(str(it.get("path", ""))).name)
            if it.get("wid") in hidden_ids:
                title = f"{title} (hidden)"
            item = QStandardItem(title)
            item.setEditable(False)
            if not it.get("is_convertible", True):
                item.setToolTip("Not a wallpaper that can be converted")
            item.setData(it, Qt.ItemDataRole.UserRole)
            self.model.appendRow(item)
            thumb = it.get("preview") or it.get("thumb") or ""
            if thumb:
                _run_in_pool(
                    _load_pixmap_bytes,
                    str(thumb),
                    on_done=lambda data, target=item: self._set_item_icon(target, data),
                )
        self._update_counter()

    def _set_item_icon(self, item: QStandardItem, data: Optional[bytes]) -> None:
        if not data:
            return
        pm = QPixmap()
        if pm.loadFromData(data):
            item.setIcon(QIcon(pm.scaled(160, 100, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)))

    @staticmethod
    def _hidden_ids() -> set:
        v = we_settings.get("libraryHidden", [])
        return set(v) if isinstance(v, list) else set()

    def _show_item_menu(self, pos) -> None:
        idx = self.list_view.indexAt(pos)
        it = idx.data(Qt.ItemDataRole.UserRole) if idx.isValid() else None
        if not it or it.get("auto_hidden"):
            return   # overlays are always hidden by default, nothing to toggle
        hidden = it.get("wid") in self._hidden_ids()
        menu = QMenu(self.list_view)
        act = menu.addAction("Unhide" if hidden else "Hide")
        if menu.exec(self.list_view.viewport().mapToGlobal(pos)) == act:
            self._toggle_hidden(it.get("wid"))

    def _toggle_hidden(self, wid: str) -> None:
        ids = self._hidden_ids()
        if wid in ids:
            ids.discard(wid)
            _log(f"Unhid {wid}")
        else:
            ids.add(wid)
            _log(f"Hid {wid}")
        we_settings.set("libraryHidden", sorted(ids))
        self._apply_filters()

    def select_all_visible(self) -> None:
        """Tk: selects only the visible wallpapers that can be converted."""
        sel = QItemSelection()
        for row in range(self.model.rowCount()):
            idx = self.model.index(row, 0)
            if (idx.data(Qt.ItemDataRole.UserRole) or {}).get("is_convertible", True):
                sel.select(idx, idx)
        self.list_view.selectionModel().select(sel, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self._update_counter()

    def select_none(self) -> None:
        self.list_view.clearSelection()
        self._update_counter()

    def _update_counter(self) -> None:
        n = len(self.list_view.selectedIndexes())
        self.count_lbl.setText(f"{n} selected")
        self.add_btn.setEnabled(n > 0)

    def add_selected_to_queue(self) -> None:
        paths = []
        for idx in self.list_view.selectedIndexes():
            it = idx.data(Qt.ItemDataRole.UserRole) or {}
            p = it.get("path")
            if p:
                paths.append(str(p))
        if not paths:
            return
        if self.on_add:
            self.on_add(paths)
        elif self.main_app and hasattr(self.main_app, "queue_model"):
            self.main_app.queue_model.add_paths(paths)
        self.log_panel.append(f"Added {len(paths)} wallpaper(s) to queue.")
        _log(f"Added {len(paths)} wallpaper(s) from Library")
