"""Library browser window using ScanRunner and async thumbnail loading."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Optional

from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel, QModelIndex, QObject, QPersistentModelIndex, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QImage, QKeySequence, QMovie, QPixmap, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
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
from weq import theme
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


def _load_thumb_image(path: str) -> Optional[QImage]:
    # decode + scale in the worker thread (QImage is thread-safe) so the UI thread never stalls on big previews
    img = QImage(path) if Path(path).is_file() else QImage()
    return None if img.isNull() else img.scaled(160, 100, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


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
        hidden_only: bool = False,
    ) -> None:
        super().__init__(parent)
        self.main_app = main_app
        self.on_add = on_add
        self.hidden_only = hidden_only   # True: the "Hidden wallpapers" page (lists only what the user hid)
        self.setWindowTitle("Hidden wallpapers" if hidden_only else "Wallpaper Library")
        self.setMinimumSize(500, 440)
        self.resize(900, 680)

        self._bg_layer: Optional[QWidget] = None
        self._chrome_applied = False
        self._entries: list[dict[str, Any]] = []
        self._icons: dict[str, QIcon] = {}   # thumb path -> icon, so list rebuilds never decode again
        self._refilter = QTimer(self, singleShot=True, interval=300)   # one list rebuild per burst of scan batches
        self._refilter.timeout.connect(self._apply_filters)
        self._runner = _create_scan_runner(self)
        self._runner.batch.connect(self._on_batch)
        self._runner.finished.connect(self._on_scan_finished)

        self._hover_index: Optional[QPersistentModelIndex] = None
        self._hover_movie: Optional[QMovie] = None
        self._marquee_offset: int = 0
        self._marquee_width: int = 0
        self._marquee_timer = QTimer(self, interval=30)
        self._marquee_timer.timeout.connect(self._tick_marquee)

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

    def hideEvent(self, event) -> None:
        self._set_hover(None)
        super().hideEvent(event)

    def eventFilter(self, obj, ev):
        if hasattr(self, "list_view") and obj is self.list_view.viewport():
            et = ev.type()
            if et == QEvent.Type.MouseMove:
                self._set_hover(self.list_view.indexAt(ev.position().toPoint()))
            elif et == QEvent.Type.Leave:
                self._set_hover(None)
        return super().eventFilter(obj, ev)

    def _set_hover(self, index: Optional[QModelIndex | QPersistentModelIndex]) -> None:
        target = QModelIndex(index) if index is not None and index.isValid() else QModelIndex()
        old = QModelIndex(self._hover_index) if self._hover_index is not None and self._hover_index.isValid() else QModelIndex()
        if target == old:
            return

        if self._hover_movie is not None:
            self._hover_movie.stop()
            self._hover_movie.deleteLater()
            self._hover_movie = None
        self._marquee_timer.stop()
        self._marquee_offset = 0
        self._marquee_width = 0
        self._hover_index = None

        if old.isValid():
            self.list_view.viewport().update(self.list_view.visualRect(old))

        if not target.isValid():
            return

        self._hover_index = QPersistentModelIndex(target)
        tok = theme.tokens()

        if getattr(tok, "libHoverPreview", True):
            it = target.data(Qt.ItemDataRole.UserRole) or {}
            preview = str(it.get("preview") or "")
            if preview.lower().endswith(".gif") and Path(preview).is_file():
                movie = QMovie(preview, parent=self)
                if movie.isValid():
                    movie.jumpToFrame(0)
                    orig = movie.frameRect().size()
                    if orig.isValid() and not orig.isEmpty():
                        movie.setScaledSize(orig.scaled(160, 100, Qt.AspectRatioMode.KeepAspectRatio))
                    else:
                        movie.setScaledSize(QSize(160, 100))
                    movie.frameChanged.connect(self._on_hover_frame)
                    movie.start()
                    self._hover_movie = movie
                else:
                    movie.deleteLater()

        if getattr(tok, "libTitleScroll", True):
            title = str(target.data(Qt.ItemDataRole.DisplayRole) or "")
            vr = self.list_view.visualRect(target)
            avail = (vr.width() if vr.width() > 0 else self.list_view.gridSize().width()) - 12
            tw = self.list_view.fontMetrics().horizontalAdvance(title)
            if tw > avail:
                self._marquee_width = tw
                self._marquee_timer.start()

        self.list_view.viewport().update(self.list_view.visualRect(target))

    def _on_hover_frame(self, _frame: int) -> None:
        if self._hover_index is not None and self._hover_index.isValid():
            self.list_view.viewport().update(self.list_view.visualRect(QModelIndex(self._hover_index)))

    def _tick_marquee(self) -> None:
        if self._hover_index is None or not self._hover_index.isValid():
            self._marquee_timer.stop()
            return
        period = self._marquee_width + 40
        self._marquee_offset = (self._marquee_offset + 1) % max(1, period)
        self.list_view.viewport().update(self.list_view.visualRect(QModelIndex(self._hover_index)))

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

        if not self.hidden_only:
            self.hidden_btn = make_button("Hidden wallpapers", variant="tertiary", size="small", parent=page)
            self.hidden_btn.setToolTip("Open a page with the wallpapers you hid (right-click > Unhide there)")
            self.hidden_btn.clicked.connect(self.open_hidden)
            top2.addWidget(self.hidden_btn)
        top2.addStretch(1)
        root.addLayout(top2)

        # Selection bar
        self.status_lbl = QLabel("Ready", page)
        self.status_lbl.setObjectName("secondary")
        root.addWidget(self.status_lbl)

        sel_bar = QHBoxLayout()
        sel_bar.setSpacing(8)
        if self.hidden_only:   # hidden page: one click puts every hidden wallpaper back in the Library
            self.select_all_btn = make_button("Make all visible", variant="tertiary", size="small", parent=page)
            self.select_all_btn.clicked.connect(self.make_all_visible)
        else:
            self.select_all_btn = make_button("Select all visible", variant="tertiary", size="small", parent=page)
            self.select_all_btn.clicked.connect(self.select_all_visible)
        sel_bar.addWidget(self.select_all_btn)

        self.select_none_btn = make_button("Clear selection", variant="tertiary", size="small", parent=page)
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
        self.list_view.setMovement(QListView.Movement.Static)   # drag draws a selection box (File Explorer style), never moves boxes
        self.list_view.setDragEnabled(False)
        self.list_view.setSelectionRectVisible(True)
        self.list_view.setIconSize(QSize(160, 100))
        self.list_view.setGridSize(QSize(190, 150))
        self.list_view.setSpacing(10)
        # solid viewport: the animated background (grid drift, scan beam) no longer forces every box to repaint each frame
        self.list_view.selectionModel().selectionChanged.connect(lambda *_: self._update_counter())
        self.list_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_view.customContextMenuRequested.connect(self._show_item_menu)
        self.list_view.setMouseTracking(True)
        self.list_view.viewport().setMouseTracking(True)
        self.list_view.viewport().installEventFilter(self)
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
        self._entries = []   # new lists: the hidden page may share the old ones
        self._icons = {}     # F5 picks up changed preview images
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
        if not self.model.rowCount():
            self._apply_filters()       # first batch shows at once
        elif not self._refilter.isActive():
            self._refilter.start()

    def _on_scan_finished(self) -> None:
        self.status_lbl.setText(f"{len(self._entries)} wallpaper(s) found")
        self.log_panel.append(f"Scan finished: {len(self._entries)} item(s)")

    def _apply_filters(self) -> None:
        q = self.search_edit.text().strip().lower()
        t_filter = self.type_cb.currentText().lower()
        hidden_ids = self._hidden_ids()

        filtered = []
        for it in self._entries:
            if it.get("auto_hidden"):   # assets/widgets (assets.json) are not wallpapers: never listed
                continue
            if (it.get("wid") in hidden_ids) != self.hidden_only:
                continue
            if q and q not in str(it.get("title", "")).lower():
                continue
            if t_filter != "all" and t_filter not in str(it.get("type", "")).lower():
                continue
            filtered.append(it)

        key, newest_first = self.SORT_KEYS.get(self.sort_cb.currentText(), self.SORT_KEYS["Subscription date"])
        filtered.sort(key=key, reverse=newest_first)

        self._set_hover(None)
        self.model.clear()
        for it in filtered:
            title = str(it.get("title") or it.get("name") or Path(str(it.get("path", ""))).name)
            item = QStandardItem(title)
            item.setEditable(False)
            if not it.get("is_convertible", True):
                item.setToolTip("Not a wallpaper that can be converted")
            item.setData(it, Qt.ItemDataRole.UserRole)
            self.model.appendRow(item)
            thumb = it.get("preview") or it.get("thumb") or ""
            if thumb in self._icons:
                item.setIcon(self._icons[thumb])
            elif thumb:
                _run_in_pool(
                    _load_thumb_image,
                    str(thumb),
                    on_done=lambda data, target=item, key=thumb: self._set_item_icon(target, data, key),
                )
        self._update_counter()

    def _set_item_icon(self, item: QStandardItem, img: Optional[QImage], key: str = "") -> None:
        if img is None:
            return
        if key not in self._icons:
            self._icons[key] = QIcon(QPixmap.fromImage(img))
        try:
            item.setIcon(self._icons[key])
        except RuntimeError:   # list was rebuilt meanwhile; the new item takes the cached icon
            pass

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
        other = self.parent() if self.hidden_only else getattr(self, "_hidden_win", None)
        if isinstance(other, LibraryWindow):
            other._apply_filters()   # keep the main list and the hidden page in step

    def make_all_visible(self) -> None:
        we_settings.set("libraryHidden", [])
        _log("Unhid all wallpapers")
        self._apply_filters()
        if isinstance(self.parent(), LibraryWindow):
            self.parent()._apply_filters()

    def open_hidden(self) -> None:
        win = getattr(self, "_hidden_win", None)
        if win is None:
            win = self._hidden_win = LibraryWindow(self.main_app, self.on_add, parent=self, auto_scan=False, hidden_only=True)
            win._icons = self._icons   # share decoded thumbnails
        win._entries = self._entries   # same scan results, no second scan
        win._apply_filters()
        win.show()
        win.raise_()
        win.activateWindow()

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
