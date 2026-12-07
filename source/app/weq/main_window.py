"""Home screen (MainWindow) for the PySide6 Wall Engine UI."""

from __future__ import annotations

import functools
import os
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QObject,
    Qt,
    Signal,
)
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListView,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

import we_settings
import we_theme
import we_upscale
from weq import effects
from weq.widgets.colors import FlowLayout
from weq.dialogs import (
    DeleteWarningDialog,
    FileInUseDialog,
    UpscaleFailuresWindow,
    UpscalerNeededDialog,
    VideoUpscaleDialog,
)
from weq.widgets.simple import (
    DropZone,
    GradientProgress,
    LogPanel,
    StatusDot,
    apply_window_chrome,
    attach_background,
    make_button,
    show_toast,
)

NO_PRESET = "None (unpack only)"
RES: dict[str, Any] = {
    "Original (no resize)": None,
    "1920 x 1080": (1920, 1080),
    "2560 x 1440": (2560, 1440),
    "3840 x 2160": (3840, 2160),
    "Custom...": "custom",
}
SIZE: dict[str, Any] = {
    "No limit": None,
    "20 MB": 20,
    "40 MB": 40,
    "100 MB": 100,
    "Custom...": "custom",
}


def _log(text: str, source: str = "Home") -> None:
    try:
        from weq.log import log as _real_log  # type: ignore

        _real_log(text, source=source)
    except Exception:
        pass


def _make_card(title: Optional[str] = None, parent: Optional[QWidget] = None) -> QFrame:
    try:
        from weq.widgets import Card  # type: ignore

        return Card(title=title, parent=parent)
    except Exception:
        frame = QFrame(parent)
        frame.setObjectName("card")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        if title:
            lbl = QLabel(title, frame)
            lbl.setObjectName("caption")
            lay.addWidget(lbl)
        body = QVBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(6)
        lay.addLayout(body)
        frame.body = body  # type: ignore[attr-defined]
        return frame


class _FallbackQueueModel(QAbstractListModel):
    """Stand-in QueueModel used only if Claude's weq.queue_model is not yet present."""

    changed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._items: list[dict[str, Any]] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._items)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or not (0 <= index.row() < len(self._items)):
            return None
        it = self._items[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return f"{it.get('title', 'Wallpaper')} — {it.get('status', 'Queued')}"
        if role == Qt.ItemDataRole.UserRole:
            return it
        return None

    def add_paths(self, paths: list[str]) -> int:
        existing = {it.get("path") for it in self._items}
        added = 0
        for p in paths:
            norm = str(Path(p))
            if norm in existing or not Path(norm).exists():
                continue
            existing.add(norm)
            self.beginInsertRows(QModelIndex(), len(self._items), len(self._items))
            self._items.append(
                {
                    "path": norm,
                    "title": Path(norm).name,
                    "status": "Queued",
                    "wide_fill": "crop",
                }
            )
            self.endInsertRows()
            added += 1
        if added:
            self.changed.emit()
        return added

    def remove(self, row: int) -> None:
        if 0 <= row < len(self._items):
            self.beginRemoveRows(QModelIndex(), row, row)
            self._items.pop(row)
            self.endRemoveRows()
            self.changed.emit()

    def remake(self, row: int) -> None:
        if 0 <= row < len(self._items):
            self._items[row]["status"] = "Queued"
            idx = self.index(row, 0)
            self.dataChanged.emit(idx, idx)
            self.changed.emit()

    def set_wide_fill(self, row: int, mode: str) -> None:
        if 0 <= row < len(self._items) and mode in ("crop", "stretch", "ai"):
            self._items[row]["wide_fill"] = mode
            idx = self.index(row, 0)
            self.dataChanged.emit(idx, idx)
            self.changed.emit()

    def items(self) -> list[dict[str, Any]]:
        return list(self._items)


class _FallbackQueueDelegate(QStyledItemDelegate):
    remove_clicked = Signal(int)
    remake_clicked = Signal(int)


class _FallbackConvertRunner(QObject):
    progress = Signal(int, float, str)
    item_done = Signal(int, str)
    item_failed = Signal(int, str)
    all_done = Signal(int, int)
    need_upscaler = Signal(int, tuple, tuple)
    file_locked = Signal(int, str)
    log = Signal(str)

    def start(self, items: list[dict], options: dict) -> None:
        self.all_done.emit(0, 0)

    def stop(self) -> None:
        pass


def _create_queue_model(parent: QObject):
    try:
        from weq.queue_model import QueueModel  # type: ignore

        return QueueModel(parent)
    except Exception:
        return _FallbackQueueModel(parent)


def _create_queue_delegate(parent: QObject):
    try:
        from weq.queue_model import QueueDelegate  # type: ignore

        return QueueDelegate(parent)
    except Exception:
        return _FallbackQueueDelegate(parent)


def _create_convert_runner(parent: QObject):
    try:
        from weq.workers import ConvertRunner  # type: ignore

        return ConvertRunner(parent)
    except Exception:
        return _FallbackConvertRunner(parent)


class MainWindow(QMainWindow):
    """Main Wall Engine window."""

    def _retitle(self, *_a) -> None:
        try:
            from weq import theme as _th
            txt = _th.tokens().format_label("Wall Engine")
        except Exception:
            txt = "Wall Engine"
        self.title_lbl.setText(txt)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Wall Engine")
        self.setMinimumSize(520, 600)
        self.resize(860, 740)

        self._running = False
        self._active_preset = NO_PRESET
        saved_mode = we_settings.get("optsMode", "res")
        self._mode = saved_mode if saved_mode in ("res", "size", "both") else "res"
        self._failures: dict[str, list[Any]] = {}
        self._last_output_dir: str = ""
        self._settings_win: Optional[QWidget] = None
        self._library_win: Optional[QWidget] = None
        self._converted_win: Optional[QWidget] = None
        self._preview_win: Optional[QWidget] = None
        self._failures_win: Optional[UpscaleFailuresWindow] = None

        self.queue_model = _create_queue_model(self)
        self.queue_delegate = _create_queue_delegate(self)
        self.convert_runner = _create_convert_runner(self)
        if hasattr(self.queue_model, "attach_runner"):
            self.queue_model.attach_runner(self.convert_runner)

        self._bg_layer: Optional[QWidget] = None
        self._chrome_applied = False

        self._build_ui()
        self._wire_signals()
        we_settings.seed_default_presets()
        self._refresh_preset_chips()
        self._refresh_upscaler_controls()
        self._set_mode(self._mode)
        self._refresh_queue_ui()

        QShortcut(QKeySequence(Qt.Key.Key_Delete), self, self._on_delete_key)
        QShortcut(QKeySequence("Ctrl+O"), self, self.open_library_window)
        QShortcut(QKeySequence("Ctrl+,"), self, lambda: self.open_settings_window())
        QShortcut(QKeySequence("Ctrl+L"), self, self._toggle_log_panel)
        QShortcut(QKeySequence("Ctrl+P"), self, self.preview_selected)
        QShortcut(QKeySequence("Ctrl+Return"), self, self.toggle_start_cancel)

    def _build_ui(self) -> None:
        page = QWidget(self)
        page.setObjectName("page")
        self.setCentralWidget(page)
        self._bg_layer = attach_background(page)

        outer = QVBoxLayout(page)
        outer.setContentsMargins(20, 12, 20, 12)
        outer.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        self.title_lbl = QLabel("Wall Engine", page)
        self.title_lbl.setObjectName("title")
        self.title_lbl.setWordWrap(True)
        hdr.addWidget(self.title_lbl, 1)
        self._retitle()
        try:
            from weq import theme as _th
            _th.bus.theme_changed.connect(self._retitle)
        except Exception:
            pass

        self.library_btn = make_button("Library", variant="secondary", parent=page)
        self.library_btn.setToolTip("Browse your wallpaper app library. (Ctrl+O)")
        hdr.addWidget(self.library_btn)

        self.converted_btn = make_button("Converted", variant="secondary", parent=page)
        self.converted_btn.setToolTip("See every wallpaper you converted, and delete them.")
        hdr.addWidget(self.converted_btn)

        self.settings_btn = make_button("Settings", variant="secondary", parent=page)
        self.settings_btn.setToolTip("Open settings. (Ctrl+,)")
        hdr.addWidget(self.settings_btn)
        outer.addLayout(hdr)

        # Scrollable main body
        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget(scroll)
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(10)

        # 1. DropZone
        self.drop_zone = DropZone(body)
        body_lay.addWidget(self.drop_zone)

        # 2. Queue & Options grid
        self.mid_grid = QGridLayout()
        self.mid_grid.setSpacing(10)

        # Queue Card
        self.queue_card = _make_card(None, body)
        q_lay = self.queue_card.body  # type: ignore[attr-defined]
        q_hdr = QHBoxLayout()
        q_hdr.setSpacing(6)
        q_lbl = QLabel("QUEUE", self.queue_card)
        q_lbl.setObjectName("caption")
        q_hdr.addWidget(q_lbl)
        self.queue_count_lbl = QLabel("0", self.queue_card)
        self.queue_count_lbl.setObjectName("accentText")
        q_hdr.addWidget(self.queue_count_lbl)
        q_hdr.addStretch(1)

        self.clear_btn = make_button("Clear", variant="tertiary", size="small", parent=self.queue_card)
        q_hdr.addWidget(self.clear_btn)

        self.clear_done_btn = make_button("Clear finished", variant="tertiary", size="small", parent=self.queue_card)
        q_hdr.addWidget(self.clear_done_btn)
        q_lay.addLayout(q_hdr)

        self.queue_view = QListView(self.queue_card)
        self.queue_view.setModel(self.queue_model)
        self.queue_view.setItemDelegate(self.queue_delegate)
        self.queue_view.setMinimumHeight(140)
        q_lay.addWidget(self.queue_view, 1)

        # Options Card
        self.opts_card = _make_card(None, body)
        o_lay = self.opts_card.body  # type: ignore[attr-defined]

        # Preset section
        p_hdr = QHBoxLayout()
        p_lbl = QLabel("PRESET", self.opts_card)
        p_lbl.setObjectName("caption")
        p_hdr.addWidget(p_lbl)
        p_hdr.addStretch(1)
        self.save_preset_btn = make_button("Save preset", variant="tertiary", size="small", parent=self.opts_card)
        p_hdr.addWidget(self.save_preset_btn)
        o_lay.addLayout(p_hdr)

        # wraps, so many saved presets never push the page wider than the window
        preset_holder = QWidget(self.opts_card)
        self.preset_row = FlowLayout(preset_holder, spacing=6)
        self._preset_buttons: list[QPushButton] = []
        o_lay.addWidget(preset_holder)

        # Mode tabs (mutually exclusive: resolution, size limit, or both)
        o_lay.addSpacing(8)
        sep = QFrame(self.opts_card)
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setObjectName("divider")
        o_lay.addWidget(sep)
        m_lbl = QLabel("ADJUST BY (pick one)", self.opts_card)
        m_lbl.setObjectName("caption")
        o_lay.addWidget(m_lbl)
        mode_holder = QWidget(self.opts_card)
        mode_row = FlowLayout(mode_holder, spacing=6)
        self.mode_res_btn = make_button(
            "Adjust resolution",
            variant="primary" if self._mode == "res" else "secondary",
            size="small",
            parent=mode_holder,
        )
        self.mode_size_btn = make_button(
            "Adjust size",
            variant="primary" if self._mode == "size" else "secondary",
            size="small",
            parent=mode_holder,
        )
        self.mode_both_btn = make_button(
            "Resolution + size (experimental)",
            variant="primary" if self._mode == "both" else "secondary",
            size="small",
            parent=mode_holder,
        )
        mode_row.addWidget(self.mode_res_btn)
        mode_row.addWidget(self.mode_size_btn)
        mode_row.addWidget(self.mode_both_btn)
        o_lay.addWidget(mode_holder)
        self.both_warn_lbl = QLabel(
            "⚠ EXPERIMENTAL: Resolution + size is still being tested. Results can be blurrier, larger or "
            "slower than expected, and some wallpapers may not convert. Check the converted wallpaper before "
            "relying on it, or use Adjust resolution / Adjust size instead.",
            self.opts_card,
        )
        self.both_warn_lbl.setObjectName("warn")
        self.both_warn_lbl.setWordWrap(True)
        self.both_warn_lbl.setVisible(self._mode == "both")
        o_lay.addWidget(self.both_warn_lbl)

        # Resolution & Size grid
        self.rs_grid = QGridLayout()
        self.rs_grid.setSpacing(8)
        self.res_lbl = QLabel("Resolution", self.opts_card)
        self.res_lbl.setObjectName("caption")
        self.res_lbl.setToolTip("Resolution shrinks textures to just cover that screen.")
        self.rs_grid.addWidget(self.res_lbl, 0, 0)

        self.size_lbl = QLabel("Size limit (whole folder)", self.opts_card)
        self.size_lbl.setObjectName("caption")
        self.size_lbl.setToolTip("Size limit lowers quality/scale until the folder fits.")
        self.rs_grid.addWidget(self.size_lbl, 0, 1)

        self.res_cb = QComboBox(self.opts_card)
        self.res_cb.addItems(list(RES.keys()))
        self.rs_grid.addWidget(self.res_cb, 1, 0)

        self.size_cb = QComboBox(self.opts_card)
        self.size_cb.addItems(list(SIZE.keys()))
        self.rs_grid.addWidget(self.size_cb, 1, 1)

        self.custom_res_row = QWidget(self.opts_card)
        cr_lay = QHBoxLayout(self.custom_res_row)
        cr_lay.setContentsMargins(0, 0, 0, 0)
        cr_lay.setSpacing(4)
        self.w_edit = QLineEdit("2560", self.custom_res_row)
        self.x_lbl = QLabel("x", self.custom_res_row)
        self.h_edit = QLineEdit("1440", self.custom_res_row)
        cr_lay.addWidget(self.w_edit, 1)
        cr_lay.addWidget(self.x_lbl)
        cr_lay.addWidget(self.h_edit, 1)
        self.custom_res_row.setVisible(False)
        self.rs_grid.addWidget(self.custom_res_row, 2, 0)

        self.custom_size_row = QWidget(self.opts_card)
        cs_lay = QHBoxLayout(self.custom_size_row)
        cs_lay.setContentsMargins(0, 0, 0, 0)
        cs_lay.setSpacing(4)
        self.mb_edit = QLineEdit("30", self.custom_size_row)
        self.mb_lbl = QLabel("MB", self.custom_size_row)
        cs_lay.addWidget(self.mb_edit, 1)
        cs_lay.addWidget(self.mb_lbl)
        self.custom_size_row.setVisible(False)
        self.rs_grid.addWidget(self.custom_size_row, 2, 1)
        o_lay.addLayout(self.rs_grid)

        self.opts_hint_lbl = QLabel("", self.opts_card)
        self.opts_hint_lbl.setObjectName("secondary")
        self.opts_hint_lbl.setWordWrap(True)
        o_lay.addWidget(self.opts_hint_lbl)

        # Size mode .tex copy options
        self.tex_box = QWidget(self.opts_card)
        tex_lay = QVBoxLayout(self.tex_box)
        tex_lay.setContentsMargins(0, 0, 0, 0)
        tex_lay.setSpacing(4)
        self.tex_group = QButtonGroup(self.tex_box)
        self.tex_on_rb = QRadioButton("Count the editor's .tex copies (recommended)", self.tex_box)
        self.tex_off_rb = QRadioButton("Count only converted files", self.tex_box)
        self.tex_group.addButton(self.tex_on_rb)
        self.tex_group.addButton(self.tex_off_rb)
        tex_copy = bool(we_settings.get("texCopy", True))
        self.tex_on_rb.setChecked(tex_copy)
        self.tex_off_rb.setChecked(not tex_copy)
        tex_lay.addWidget(self.tex_on_rb)
        tex_lay.addWidget(self.tex_off_rb)

        tex_det_row = QHBoxLayout()
        tex_det_row.setContentsMargins(0, 0, 0, 0)
        self.tex_details_btn = make_button("Details", variant="tertiary", size="small", parent=self.tex_box)
        tex_det_row.addWidget(self.tex_details_btn)
        tex_det_row.addStretch(1)
        tex_lay.addLayout(tex_det_row)

        self.tex_details_lbl = QLabel(
            "Count the editor's .tex copies: when you apply a wallpaper, Wallpaper Engine's editor "
            "builds a .tex copy of every picture next to our PNG. This option leaves room for those "
            "copies, so the folder stays near your limit after apply (an estimate). Count only "
            "converted files: the limit matches the folder right after conversion, but the folder "
            "grows when the editor adds its .tex files.",
            self.tex_box,
        )
        self.tex_details_lbl.setObjectName("secondary")
        self.tex_details_lbl.setWordWrap(True)
        self.tex_details_lbl.setVisible(False)
        tex_lay.addWidget(self.tex_details_lbl)
        o_lay.addWidget(self.tex_box)

        # AI Upscaling section (resolution and both modes)
        self.upscale_box = QWidget(self.opts_card)
        up_box_lay = QVBoxLayout(self.upscale_box)
        up_box_lay.setContentsMargins(0, 0, 0, 0)
        up_box_lay.setSpacing(6)

        up_hdr = QLabel("AI UPSCALING", self.upscale_box)
        up_hdr.setObjectName("caption")
        up_box_lay.addWidget(up_hdr)

        self.upscale_cb = QCheckBox("Use AI upscaling", self.upscale_box)
        self.upscale_cb.setChecked(bool(we_settings.get("upscaleEnabled", False)))
        up_box_lay.addWidget(self.upscale_cb)

        up_row = QHBoxLayout()
        up_row.setSpacing(8)
        m_lbl = QLabel("Model:", self.upscale_box)
        m_lbl.setObjectName("caption")
        up_row.addWidget(m_lbl)
        self.model_cb = QComboBox(self.upscale_box)
        up_row.addWidget(self.model_cb, 1)

        g_lbl = QLabel("Run on:", self.upscale_box)
        g_lbl.setObjectName("caption")
        up_row.addWidget(g_lbl)
        self.gpu_cb = QComboBox(self.upscale_box)
        up_row.addWidget(self.gpu_cb, 1)
        up_box_lay.addLayout(up_row)

        up_status_row = QHBoxLayout()
        self.upscale_status_lbl = QLabel("", self.upscale_box)
        self.upscale_status_lbl.setObjectName("secondary")
        self.upscale_status_lbl.setWordWrap(True)
        up_status_row.addWidget(self.upscale_status_lbl, 1)
        self.get_models_btn = make_button("Get models", variant="tertiary", size="small", parent=self.upscale_box)
        up_status_row.addWidget(self.get_models_btn)
        up_box_lay.addLayout(up_status_row)
        o_lay.addWidget(self.upscale_box)

        # After conversion
        after_hdr = QLabel("AFTER CONVERSION", self.opts_card)
        after_hdr.setObjectName("caption")
        o_lay.addWidget(after_hdr)

        self.delete_orig_cb = QCheckBox("Delete original after conversion", self.opts_card)
        o_lay.addWidget(self.delete_orig_cb)

        self.mid_grid.addWidget(self.queue_card, 0, 0)
        self.mid_grid.addWidget(self.opts_card, 0, 1)
        self.mid_grid.setColumnStretch(0, 1)
        self.mid_grid.setColumnStretch(1, 1)
        body_lay.addLayout(self.mid_grid)

        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        # Log Panel (collapsible)
        self.log_panel = LogPanel(page)
        self.log_panel.setVisible(False)
        outer.addWidget(self.log_panel)

        # Footer
        self.progress_bar = GradientProgress(page)
        outer.addWidget(self.progress_bar)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.status_dot = StatusDot(page)
        footer.addWidget(self.status_dot)

        self.status_lbl = QLabel("Ready", page)
        self.status_lbl.setObjectName("secondary")
        self.status_lbl.setWordWrap(True)
        footer.addWidget(self.status_lbl, 1)

        self.log_toggle_btn = make_button("Show Log", variant="tertiary", size="small", parent=page)
        footer.addWidget(self.log_toggle_btn)

        self.preview_btn = make_button("Preview", variant="secondary", parent=page)
        self.preview_btn.setEnabled(False)
        footer.addWidget(self.preview_btn)

        self.start_btn = make_button("Start", variant="primary", parent=page)
        self.start_btn.setEnabled(False)
        footer.addWidget(self.start_btn)

        outer.addLayout(footer)

    def _wire_signals(self) -> None:
        self.library_btn.clicked.connect(self.open_library_window)
        self.settings_btn.clicked.connect(lambda: self.open_settings_window())
        self.converted_btn.clicked.connect(self.open_converted_window)
        self.drop_zone.browse_clicked.connect(self.browse)
        self.drop_zone.dropped.connect(self._on_paths_dropped)

        self.clear_btn.clicked.connect(self.clear_queue)
        self.clear_done_btn.clicked.connect(self.clear_finished)
        self.queue_model.changed.connect(self._refresh_queue_ui)
        self.queue_view.selectionModel().selectionChanged.connect(lambda *_: self._refresh_queue_ui())

        if hasattr(self.queue_delegate, "remove_clicked"):
            self.queue_delegate.remove_clicked.connect(self.queue_model.remove)
        if hasattr(self.queue_delegate, "remake_clicked"):
            self.queue_delegate.remake_clicked.connect(self.queue_model.remake)

        self.mode_res_btn.clicked.connect(lambda *_: self._on_mode_clicked("res"))
        self.mode_size_btn.clicked.connect(lambda *_: self._on_mode_clicked("size"))
        self.mode_both_btn.clicked.connect(lambda *_: self._on_mode_clicked("both"))
        self.res_cb.currentTextChanged.connect(self._on_res_changed)
        self.size_cb.currentTextChanged.connect(self._on_size_changed)
        self.w_edit.textChanged.connect(lambda *_: self._update_options_hint())
        self.h_edit.textChanged.connect(lambda *_: self._update_options_hint())
        self.mb_edit.textChanged.connect(lambda *_: self._update_options_hint())
        self.tex_on_rb.toggled.connect(self._on_tex_copy_toggled)
        self.tex_details_btn.clicked.connect(self._toggle_tex_details)

        self.save_preset_btn.clicked.connect(self._save_preset_quick)
        self.upscale_cb.toggled.connect(self._on_upscale_toggled)
        self.model_cb.currentTextChanged.connect(self._on_model_selected)
        self.gpu_cb.currentTextChanged.connect(self._on_gpu_selected)
        self.get_models_btn.clicked.connect(lambda: self.open_settings_window(tab="upscaler"))
        self.delete_orig_cb.clicked.connect(self._on_delete_orig_clicked)

        self.log_toggle_btn.clicked.connect(self._toggle_log_panel)
        self.preview_btn.clicked.connect(self.preview_selected)
        self.start_btn.clicked.connect(self.toggle_start_cancel)

        self.convert_runner.progress.connect(self._on_runner_progress)
        self.convert_runner.item_done.connect(self._on_runner_item_done)
        self.convert_runner.item_failed.connect(self._on_runner_item_failed)
        self.convert_runner.all_done.connect(self._on_runner_all_done)
        self.convert_runner.need_upscaler.connect(self._on_runner_need_upscaler)
        self.convert_runner.file_locked.connect(self._on_runner_file_locked)
        self.convert_runner.log.connect(self.log_panel.append)
        self.convert_runner.need_video_confirm.connect(self._on_runner_video_confirm)
        self.convert_runner.originals_deleted.connect(self._on_originals_deleted)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._chrome_applied:
            self._chrome_applied = True
            apply_window_chrome(self)

    def closeEvent(self, event) -> None:
        super().closeEvent(event)
        if not event.isAccepted():
            return
        for w in list(QApplication.topLevelWidgets()):
            if w is not self and w.isVisible():
                w.close()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._bg_layer is not None and self.centralWidget() is not None:
            self._bg_layer.resize(self.centralWidget().size())
        narrow = self.width() < 760
        self.mid_grid.removeWidget(self.queue_card)
        self.mid_grid.removeWidget(self.opts_card)
        if narrow:
            self.mid_grid.addWidget(self.queue_card, 0, 0)
            self.mid_grid.addWidget(self.opts_card, 1, 0)
            self.mid_grid.setColumnStretch(0, 1)
            self.mid_grid.setColumnStretch(1, 0)
        else:
            self.mid_grid.addWidget(self.queue_card, 0, 0)
            self.mid_grid.addWidget(self.opts_card, 0, 1)
            self.mid_grid.setColumnStretch(0, 1)
            self.mid_grid.setColumnStretch(1, 1)

    def _append_log(self, text: str) -> None:
        self.log_panel.append(text)
        _log(text, source="Home")

    def _toggle_log_panel(self) -> None:
        vis = not self.log_panel.isVisible()
        self.log_panel.setVisible(vis)
        self.log_toggle_btn.setText("Hide Log" if vis else "Show Log")

    def _on_mode_clicked(self, mode: str) -> None:
        if mode == "size" and self._mode in ("res", "both"):
            self.res_cb.setCurrentText("Original (no resize)")
            self.w_edit.clear()
            self.h_edit.clear()
            self.upscale_cb.setChecked(False)
        elif mode == "res" and self._mode in ("size", "both"):
            self.size_cb.setCurrentText("No limit")
            self.mb_edit.clear()
        self._set_mode(mode)
        self._refresh_upscaler_controls()

    def _set_mode(self, mode: str) -> None:
        self._mode = mode if mode in ("res", "size", "both") else "res"
        we_settings.set("optsMode", self._mode)
        show_res = self._mode in ("res", "both")
        show_size = self._mode in ("size", "both")

        self.res_lbl.setVisible(show_res)
        self.res_cb.setVisible(show_res)
        self.custom_res_row.setVisible(show_res and self.res_cb.currentText() == "Custom...")

        self.size_lbl.setVisible(show_size)
        self.size_cb.setVisible(show_size)
        self.custom_size_row.setVisible(show_size and self.size_cb.currentText() == "Custom...")

        self.rs_grid.setColumnStretch(0, 1 if show_res else 0)
        self.rs_grid.setColumnStretch(1, 1 if show_size else 0)

        self.upscale_box.setVisible(show_res)
        self.tex_box.setVisible(show_size)
        self.both_warn_lbl.setVisible(self._mode == "both")

        for btn, active in (
            (self.mode_res_btn, self._mode == "res"),
            (self.mode_size_btn, self._mode == "size"),
            (self.mode_both_btn, self._mode == "both"),
        ):
            variant = "primary" if active else "secondary"
            if hasattr(btn, "set_variant"):
                btn.set_variant(variant)
            else:
                btn.setProperty("variant", variant)
                btn.style().unpolish(btn)
                btn.style().polish(btn)

        self._update_options_hint()

    def _tex_copy(self) -> bool:
        return self._mode in ("size", "both") and self.tex_on_rb.isChecked()

    def _on_tex_copy_toggled(self, checked: bool) -> None:
        we_settings.set("texCopy", bool(checked))
        self._update_options_hint()

    def _toggle_tex_details(self) -> None:
        vis = not self.tex_details_lbl.isVisible()
        self.tex_details_lbl.setVisible(vis)
        self.tex_details_btn.setText("Hide details" if vis else "Details")

    def _on_res_changed(self, text: str) -> None:
        self.custom_res_row.setVisible(self._mode in ("res", "both") and text == "Custom...")
        self._update_options_hint()

    def _on_size_changed(self, text: str) -> None:
        self.custom_size_row.setVisible(self._mode in ("size", "both") and text == "Custom...")
        self._update_options_hint()

    def _choose_options(self) -> tuple[Optional[tuple[int, int]], Optional[float]]:
        r_val: Optional[tuple[int, int]] = None
        if self._mode in ("res", "both"):
            raw_r = RES.get(self.res_cb.currentText())
            if raw_r == "custom":
                try:
                    w = int(self.w_edit.text().strip())
                    h = int(self.h_edit.text().strip())
                except ValueError as exc:
                    raise ValueError("Invalid custom resolution") from exc
                if w <= 0 or h <= 0 or w > 16384 or h > 16384:
                    raise ValueError("Resolution out of range")
                r_val = (w, h)
            else:
                r_val = raw_r

        s_val: Optional[float] = None
        if self._mode in ("size", "both"):
            raw_s = SIZE.get(self.size_cb.currentText())
            if raw_s == "custom":
                try:
                    mb = float(self.mb_edit.text().strip())
                except ValueError as exc:
                    raise ValueError("Invalid custom size") from exc
                if not 1 <= mb <= 10000:   # also rejects nan
                    raise ValueError("Size out of range")
                s_val = mb
            else:
                s_val = raw_s

        return r_val, s_val

    def _update_options_hint(self) -> None:
        try:
            r_val, s_val = self._choose_options()
        except ValueError:
            self.opts_hint_lbl.setText("Resolution must be 1-16384 px per side and custom size 1-10000 MB")
            return
        if self._mode == "res":
            res_txt = f"{r_val[0]} x {r_val[1]}" if r_val else "Original size"
            up_txt = "AI upscaling ON" if self.upscale_cb.isChecked() else "AI upscaling OFF"
            self.opts_hint_lbl.setText(f"{res_txt} ▪ {up_txt}")
        elif self._mode == "both":
            self.opts_hint_lbl.setText(
                "Shrinks as much as needed to fit the size limit but never goes below the chosen resolution. "
                "If the limit cannot be reached it stops at that resolution and tells you. "
                "AI upscaling can first enlarge small pictures up to the chosen resolution."
            )
        else:
            size_txt = f"max {s_val} MB" if s_val else "no size limit"
            tex_txt = ".tex copies counted" if self._tex_copy() else "converted files only"
            self.opts_hint_lbl.setText(f"{size_txt} ▪ {tex_txt}")

    def _refresh_preset_chips(self) -> None:
        for btn in self._preset_buttons:
            self.preset_row.removeWidget(btn)
            btn.deleteLater()
        self._preset_buttons.clear()
        while self.preset_row.count():
            self.preset_row.takeAt(0)

        names = [NO_PRESET] + list(we_settings.get_presets().keys())
        for name in names:
            btn = make_button(
                name,
                variant="primary" if name == self._active_preset else "secondary",
                size="small",
                parent=self.preset_row.parentWidget(),
            )
            btn.clicked.connect(lambda _=False, n=name: self._apply_preset(n))
            self.preset_row.addWidget(btn)
            self._preset_buttons.append(btn)

    def _apply_preset(self, name: str) -> None:
        self._active_preset = name
        target_mode = "res"
        if name == NO_PRESET:
            self.res_cb.setCurrentText("Original (no resize)")
            self.size_cb.setCurrentText("No limit")
            self.upscale_cb.setChecked(False)
        else:
            p = we_settings.get_presets().get(name, {})
            if p:
                raw_mode = p.get("mode")
                has_res = bool(p.get("res") and p.get("res") != "Original (no resize)")
                has_size = bool(p.get("size") and p.get("size") != "No limit")
                if raw_mode in ("res", "size", "both"):
                    target_mode = raw_mode
                elif has_res and has_size:
                    target_mode = "both"
                elif has_res:
                    target_mode = "res"
                elif has_size:
                    target_mode = "size"
                else:
                    target_mode = "res"

                if target_mode in ("res", "both"):
                    if p.get("res") in RES:
                        self.res_cb.setCurrentText(p["res"])
                    self.w_edit.setText(str(p.get("w", "")))
                    self.h_edit.setText(str(p.get("h", "")))
                if target_mode in ("size", "both"):
                    if p.get("size") in SIZE:
                        self.size_cb.setCurrentText(p["size"])
                    self.mb_edit.setText(str(p.get("mb", "")))

                if p.get("model"):
                    we_settings.set("upscaleImageModel", p["model"])
                if p.get("shape"):
                    we_settings.set("upscaleShapeMode", p["shape"])
                if p.get("gpu"):
                    we_settings.set("upscaleDevice", p["gpu"])
                we_settings.set("lastPreset", name)
                self._refresh_upscaler_controls()
        self._refresh_preset_chips()
        self._set_mode(target_mode)
        _log(f"Preset applied: {name}")

    def _save_preset_quick(self) -> None:
        n = len(we_settings.get_presets()) + 1
        name, ok = QInputDialog.getText(self, "Save preset", "Preset name (1-40 chars):", text=f"Preset {n}")
        if not ok:
            return
        has_res = self._mode in ("res", "both")
        has_size = self._mode in ("size", "both")
        try:
            name = we_settings.save_preset(name, {
                "mode": self._mode,
                "res": self.res_cb.currentText() if has_res else "Original (no resize)",
                "w": self.w_edit.text().strip() if has_res else "",
                "h": self.h_edit.text().strip() if has_res else "",
                "size": self.size_cb.currentText() if has_size else "No limit",
                "mb": self.mb_edit.text().strip() if has_size else "",
                "model": we_settings.get("upscaleImageModel", ""),
                "shape": we_settings.get("upscaleShapeMode", "cover"),
                "gpu": we_settings.get("upscaleDevice", "auto"),
            })
        except ValueError as e:
            QMessageBox.warning(self, "Save preset", str(e))
            return
        _log(f"Preset saved: {name}", source="Presets")
        self._active_preset = name
        self._refresh_preset_chips()
        show_toast(self, f"Saved preset '{name}'", kind="ok")

    def _refresh_upscaler_controls(self) -> None:
        self.model_cb.blockSignals(True)
        self.model_cb.clear()
        installed = we_upscale.installed_models() if hasattr(we_upscale, "installed_models") else []
        labels = [m.get("label") or m.get("name") or m.get("id", "realesrgan-x4plus") for m in installed]
        if not labels:
            labels = ["(none installed)"]
        self.model_cb.addItems(labels)
        saved = we_settings.get("upscaleImageModel", "")
        for m in installed:
            if m.get("id") == saved:
                self.model_cb.setCurrentText(m.get("label") or m.get("name") or m.get("id", ""))
        self.model_cb.blockSignals(False)

        self.gpu_cb.blockSignals(True)
        self.gpu_cb.clear()
        choices = self._gpu_choices()
        self.gpu_cb.addItems([lbl for lbl, _ in choices])
        cur = we_settings.get("upscaleDevice", "auto")
        self.gpu_cb.setCurrentText(next((lbl for lbl, did in choices if did == cur), "Automatic"))
        self.gpu_cb.blockSignals(False)

        enabled = self.upscale_cb.isChecked()
        self.model_cb.setEnabled(enabled)
        self.gpu_cb.setEnabled(enabled)
        if installed:
            self.upscale_status_lbl.setText(f"{len(installed)} model(s) installed")
        else:
            self.upscale_status_lbl.setText("No upscaler models installed yet.")

    def _on_upscale_toggled(self, checked: bool) -> None:
        we_settings.set("upscaleEnabled", bool(checked))
        self._refresh_upscaler_controls()
        self._update_options_hint()

    @staticmethod
    def _gpu_choices() -> list:
        """[(label, device id)] like Tk _gpu_choices; 'auto' lets the engine pick."""
        return [("Automatic", "auto")] + [(name, did) for did, name in (we_upscale.devices_cached() or [])]

    def _on_model_selected(self, text: str) -> None:
        for m in we_upscale.installed_models():
            if text in (m.get("label") or m.get("name") or m.get("id", ""), m.get("id") or m.get("name", "")):
                we_settings.set("upscaleImageModel", m.get("id") or m.get("name", ""))
                _log(f"Model: {text}")
                return

    def _on_gpu_selected(self, text: str) -> None:
        did = next((d for lbl, d in self._gpu_choices() if lbl == text), "auto")
        we_settings.set("upscaleDevice", did)
        _log(f"Run on: {text}")

    def _on_delete_orig_clicked(self) -> None:
        if self.delete_orig_cb.isChecked():
            if we_settings.get("warnBeforeDelete", True):
                titles = [it.get("title", "") for it in self.queue_model.items()]
                dlg = DeleteWarningDialog(self, titles=titles)
                if dlg.exec() != DeleteWarningDialog.DialogCode.Accepted:
                    self.delete_orig_cb.setChecked(False)
                    _log("Delete original: off")
                    return
                if dlg.never_warn:
                    we_settings.set("warnBeforeDelete", False)
            _log("Delete original: on")
        else:
            _log("Delete original: off")

    def browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Wallpaper Folder")
        if chosen:
            self._on_paths_dropped([chosen])

    def _on_paths_dropped(self, paths: list[str]) -> None:
        added = self.queue_model.add_paths(paths)
        if added:
            self._append_log(f"Added {added} wallpaper(s) to queue.")
        self._refresh_queue_ui()

    def _on_delete_key(self) -> None:
        idxs = self.queue_view.selectedIndexes()
        for idx in sorted((i.row() for i in idxs), reverse=True):
            self.queue_model.remove(idx)

    def clear_queue(self) -> None:
        if hasattr(self.queue_model, "clear"):
            self.queue_model.clear()
        else:
            for row in range(self.queue_model.rowCount() - 1, -1, -1):
                self.queue_model.remove(row)
        self._append_log("Queue cleared.")

    def clear_finished(self) -> None:
        if hasattr(self.queue_model, "clear_finished"):
            self.queue_model.clear_finished()
            return
        items = self.queue_model.items()
        for row in range(len(items) - 1, -1, -1):
            st = str(items[row].get("status", "")).lower()
            if st in ("done", "finished", "ok", "failed", "error"):
                self.queue_model.remove(row)

    def _refresh_queue_ui(self) -> None:
        items = self.queue_model.items()
        n = len(items)
        self.queue_count_lbl.setText(str(n))
        self.drop_zone.set_compact(n > 0)
        self.clear_btn.setEnabled(n > 0 and not self._running)
        has_done = any(
            str(it.get("status", "")).lower() in ("done", "finished", "ok", "failed", "error")
            for it in items
        )
        self.clear_done_btn.setEnabled(has_done and not self._running)
        self.start_btn.setEnabled(n > 0 or self._running)
        has_sel = bool(self.queue_view.selectedIndexes()) or n > 0
        self.preview_btn.setEnabled(has_sel and not self._running)

    def toggle_start_cancel(self) -> None:
        if self._running:
            self.convert_runner.stop()
            self._running = False
            self.start_btn.setText("Start")
            self.status_dot.set_state("idle")
            self.status_lbl.setText("Stopped")
            self._refresh_queue_ui()
            return

        try:
            res, size_mb = self._choose_options()
        except ValueError:
            msg = "Resolution must be 1-16384 px per side and custom size 1-10000 MB"
            self._append_log(msg)
            self.status_dot.set_state("error")
            self.status_lbl.setText(msg)
            effects.shake(self.opts_card)
            return

        items = self.queue_model.items()
        if not items:
            return
        self._running = True
        self.start_btn.setText("Stop")
        self.progress_bar.set_error(False)
        self.progress_bar.set_value(0)
        self.status_dot.set_state("busy")
        self.status_lbl.setText("Starting conversion...")
        self._refresh_queue_ui()

        options = {
            "size": res,
            "target_mb": size_mb,
            "model": we_settings.get("upscaleImageModel", "") if self._mode in ("res", "both") else "",
            "out_root": os.environ.get("WE_OUT_ROOT") or None,
            "delete_original": self.delete_orig_cb.isChecked(),
            "tex_copy": self._tex_copy(),
            "no_upscale": self._mode == "size",
            "floor": self._mode == "both",
        }
        self.queue_model.set_busy(True)
        self.convert_runner.start(items, options)

    def _on_runner_progress(self, row: int, pct: float, text: str) -> None:
        self.progress_bar.set_value(pct)
        self.status_lbl.setText(text)

    def _on_runner_item_done(self, row: int, out_path: str) -> None:
        self._last_output_dir = out_path
        self._append_log(f"Finished item #{row + 1}: {out_path}")

    def _on_runner_item_failed(self, row: int, error: str) -> None:
        self._append_log(f"Failed item #{row + 1}: {error}")

    def _on_runner_all_done(self, ok: int, failed: int) -> None:
        self._running = False
        self.start_btn.setText("Start")
        self.progress_bar.set_value(100 if failed == 0 else self.progress_bar.value())
        if failed > 0:
            self.progress_bar.set_error(True)
            self.status_dot.set_state("error")
            self.status_lbl.setText(f"Done: {ok} succeeded, {failed} failed")
        else:
            self.status_dot.set_state("ok")
            self.status_lbl.setText(f"Done: {ok} converted")
        self._refresh_queue_ui()

    def _on_runner_need_upscaler(self, row: int, scene_wh, target_wh) -> None:
        dlg = UpscalerNeededDialog(self, scene_wh=tuple(scene_wh or (0, 0)), target_wh=tuple(target_wh or (0, 0)))
        dlg.exec()
        self.convert_runner.answer_upscaler(dlg.choice)
        if dlg.choice == "upscale":
            self.open_settings_window(tab="upscaler")

    def _on_runner_file_locked(self, row: int, path: str) -> None:
        dlg = FileInUseDialog(self, path=path)
        dlg.exec()
        self.convert_runner.answer_file_locked(dlg.choice)

    def _on_runner_video_confirm(self, info, is_queue: bool) -> None:
        dlg = VideoUpscaleDialog(self, info=info, is_queue=is_queue)
        ok = dlg.exec() == VideoUpscaleDialog.DialogCode.Accepted
        self.convert_runner.answer_video(ok, dlg.apply_all)

    def _on_originals_deleted(self, wids: list) -> None:
        """Tk _handle_bulk_deleted_urls: open the Workshop pages so the user can unsubscribe."""
        if len(wids) > 5:
            ans = QMessageBox.question(
                self, "Unsubscribe in Steam",
                f"Open {len(wids)} Workshop pages to unsubscribe?\n\n"
                "Unsubscribe in Steam or the wallpaper will be downloaded again.")
            if ans != QMessageBox.StandardButton.Yes:
                return
        for wid in wids:
            try:
                os.startfile(f"steam://url/CommunityFilePage/{wid}")
            except OSError:
                import webbrowser
                webbrowser.open(f"https://steamcommunity.com/sharedfiles/filedetails/?id={wid}")

    def preview_selected(self) -> None:
        try:
            self._choose_options()
        except ValueError:
            self._append_log("Resolution must be 1-16384 px per side and custom size 1-10000 MB")
            effects.shake(self.opts_card)
            return
        items = self.queue_model.items()
        if not items:
            return
        idxs = self.queue_view.selectedIndexes()
        row = idxs[0].row() if idxs else 0
        item = items[row]
        from weq.preview import PreviewWindow, build_preview  # type: ignore
        from weq.workers import build_upscaler_arg, run_in_pool  # type: ignore

        if str(item.get("type") or "scene").lower() != "scene":
            self._preview_win = PreviewWindow(self, item=item)
            self._preview_win.show()
            return
        if getattr(self, "_preview_busy", False):
            return
        res, size_mb = self._choose_options()
        tmp = tempfile.mkdtemp(prefix="we_preview_")
        self._preview_busy = True
        self.status_lbl.setText(f"Preview: converting {item.get('title', '')}...")
        self._append_log(f"Preview started: {item.get('title', '')}")
        cancel = threading.Event()
        up = (
            build_upscaler_arg(we_settings.get("upscaleImageModel", ""), cancel, lambda info: False)
            if self._mode in ("res", "both") and self.upscale_cb.isChecked()
            else None
        )

        def done(pairs):
            self._preview_busy = False
            self.status_lbl.setText("Preview ready.")
            self._preview_win = PreviewWindow(self, item=item, textures=pairs, temp_dir=tmp)
            self._preview_win.show()

        def failed(err):
            self._preview_busy = False
            shutil.rmtree(tmp, ignore_errors=True)
            self.status_lbl.setText("Preview failed.")
            from weq.workers import explain_error  # type: ignore
            self._append_log(f"Preview FAILED: {explain_error(err)}")

        preview_kw: dict[str, Any] = {
            "size": res,
            "target_mb": size_mb,
            "upscaler": up,
            "tex_copy": self._tex_copy(),
            "log": lambda m: None,
        }
        try:
            import inspect
            bp_params = inspect.signature(build_preview).parameters
            has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in bp_params.values())
            target_params = bp_params
            if has_varkw:
                import we_convert  # type: ignore
                target_params = inspect.signature(we_convert.convert).parameters
            has_target_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in target_params.values())
            if "floor" in target_params or has_target_varkw:
                preview_kw["floor"] = self._mode == "both"
            if "no_upscale" in target_params or has_target_varkw:
                preview_kw["no_upscale"] = self._mode == "size"
        except Exception:
            pass
        job = functools.partial(build_preview, str(item["path"]), tmp, **preview_kw)
        run_in_pool(job, on_done=done, on_error=failed)

    def open_library_window(self) -> None:
        try:
            from weq.library import LibraryWindow  # type: ignore

            if self._library_win is None:
                self._library_win = LibraryWindow(self, on_add=self._on_paths_dropped)
            self._bring_to_front(self._library_win)
        except Exception as exc:
            self._append_log(f"Library unavailable: {exc}")

    @staticmethod
    def _bring_to_front(win: QWidget) -> None:
        """Show a window that may already be open, hidden behind others or minimized, and put it on top."""
        win.setWindowState((win.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
        win.show()
        win.raise_()
        win.activateWindow()

    def open_converted_window(self) -> None:
        try:
            from weq.converted import ConvertedWindow

            if self._converted_win is None:
                self._converted_win = ConvertedWindow(self)
            else:
                self._converted_win.rescan()
            self._bring_to_front(self._converted_win)
        except Exception as exc:
            self._append_log(f"Converted list unavailable: {exc}")

    def open_settings_window(self, tab: str = "appearance") -> None:
        try:
            from weq.settings_window import SettingsWindow  # type: ignore

            if self._settings_win is None:
                self._settings_win = SettingsWindow(self)
            if hasattr(self._settings_win, "select_tab"):
                self._settings_win.select_tab(tab)
            self._bring_to_front(self._settings_win)
        except Exception as exc:
            self._append_log(f"Settings unavailable: {exc}")
