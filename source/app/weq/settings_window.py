"""Settings window with Appearance, Locations, Upscaler, and Presets tabs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import we_settings
import we_theme
import we_upscale
from weq.dialogs import ConfirmDownloadDialog, CustomModelGuideDialog
from weq.widgets.howto import FolderHowTo
from weq.widgets.simple import (
    GradientProgress,
    apply_window_chrome,
    attach_background,
    make_button,
    show_toast,
)


def _log(text: str, source: str = "Settings") -> None:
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


def _make_slider(minimum: float, maximum: float, step: float, parent: Optional[QWidget] = None):
    try:
        from weq.widgets import GradientSlider  # type: ignore

        return GradientSlider(minimum, maximum, step, parent=parent)
    except Exception:
        s = QSlider(Qt.Orientation.Horizontal, parent)
        s.setRange(int(minimum), int(maximum))
        s.setSingleStep(max(1, int(step)))
        return s


def _make_preset_tile(name: str, summary, parent: Optional[QWidget] = None):
    try:
        from weq.widgets import PresetTile  # type: ignore

        return PresetTile(name, summary, parent=parent)
    except Exception:
        btn = make_button(name, variant="secondary", size="small", parent=parent)
        btn.setToolTip(summary)
        return btn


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


def _apply_live(key: str, value: Any) -> None:
    try:
        import weq.theme  # type: ignore

        weq.theme.apply_live(key, value)
    except Exception:
        pass


def _apply_full_theme(data: dict) -> None:
    try:
        we_theme.save_theme(data)
    except Exception:
        pass
    try:
        import weq.theme  # type: ignore

        weq.theme.apply(data)
    except Exception:
        pass


class SettingsWindow(QMainWindow):
    """6-tab settings window: Appearance, Animations, Locations, Upscaler, Presets, About."""

    TAB_KEYS = ("appearance", "animations", "locations", "upscaler", "presets", "about")

    def __init__(self, main_app: Optional[Any] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.main_app = main_app
        self.setWindowTitle("Settings")
        self.setMinimumSize(540, 440)
        self.resize(780, 660)
        self._bg_layer: Optional[QWidget] = None
        self._chrome_applied = False
        self._model_filter = "all"

        self._build_ui()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._chrome_applied:
            self._chrome_applied = True
            apply_window_chrome(self)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._bg_layer is not None and self.centralWidget() is not None:
            self._bg_layer.resize(self.centralWidget().size())

    def select_tab(self, tab_name: str) -> None:
        key = tab_name.lower()
        if key in self.TAB_KEYS:
            self.tabs.setCurrentIndex(self.TAB_KEYS.index(key))

    def _build_ui(self) -> None:
        page = QWidget(self)
        page.setObjectName("page")
        self.setCentralWidget(page)
        self._bg_layer = attach_background(page)

        root = QVBoxLayout(page)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)

        self.tabs = QTabWidget(page)
        root.addWidget(self.tabs, 1)

        self.tabs.addTab(self._wrap_scroll(self._build_appearance_tab()), "Appearance")
        self.tabs.addTab(self._wrap_scroll(self._build_animations_tab()), "Animations")
        self.tabs.addTab(self._wrap_scroll(self._build_locations_tab()), "Locations")
        self.tabs.addTab(self._wrap_scroll(self._build_upscaler_tab()), "Upscaler")
        self.tabs.addTab(self._wrap_scroll(self._build_presets_tab()), "Presets")
        self.tabs.addTab(self._wrap_scroll(self._build_about_tab()), "About")

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.close_btn = make_button("Close", variant="secondary", parent=page)
        self.close_btn.clicked.connect(self.close)
        footer.addWidget(self.close_btn)
        root.addLayout(footer)

    def _wrap_scroll(self, content: QWidget) -> QScrollArea:
        sa = QScrollArea(self.tabs)
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setWidget(content)
        return sa

    # --- Tab 1: Appearance (see weq/settings_appearance.py) ---
    def _build_appearance_tab(self) -> QWidget:
        from weq.settings_appearance import AppearanceTab
        self.appearance_tab = AppearanceTab()
        return self.appearance_tab

    # --- Tab 2: Animations (see weq/settings_appearance.py) ---
    def _build_animations_tab(self) -> QWidget:
        from weq.settings_appearance import AnimationsTab
        self.animations_tab = AnimationsTab()
        return self.animations_tab

    # --- Tab 2: Locations ---
    def _build_locations_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(10)

        card = _make_card("WALLPAPER APP FOLDERS", w)
        c_lay = card.body  # type: ignore[attr-defined]
        cur = we_settings.load()

        we_lbl = QLabel("Wallpaper app folder", card)
        we_lbl.setObjectName("caption")
        c_lay.addWidget(we_lbl)

        we_row = QHBoxLayout()
        self.loc_we_edit = QLineEdit(str(cur.get("weDir") or ""), card)
        we_row.addWidget(self.loc_we_edit, 1)
        self.loc_we_browse = make_button("Browse...", variant="secondary", size="small", parent=card)
        self.loc_we_browse.clicked.connect(self._browse_we_dir)
        we_row.addWidget(self.loc_we_browse)
        self.loc_we_auto = make_button("Auto-detect", variant="secondary", size="small", parent=card)
        self.loc_we_auto.clicked.connect(self._autodetect_we_dir)
        we_row.addWidget(self.loc_we_auto)
        c_lay.addLayout(we_row)

        self.loc_howto_lbl = QLabel(
            "1. Open Steam, go to your Library.\n"
            "2. Right-click the wallpaper app, then Manage, then Browse local files.\n"
            "3. In the Explorer window that opens, click the address bar and copy the path "
            "(it ends in ...\\steamapps\\common\\wallpaper_engine).\n"
            "4. Paste it in the box above, or press Browse and pick that folder, then Save Locations.\n"
            "5. The app finds your Downloaded wallpapers (workshop\\content\\431960) and Your projects folders by itself.",
            card,
        )
        self.loc_howto_lbl.setObjectName("secondary")
        self.loc_howto_lbl.setWordWrap(True)
        c_lay.addWidget(self.loc_howto_lbl)
        c_lay.addWidget(FolderHowTo(card))

        self.loc_found_lbl = QLabel("", card)
        self.loc_found_lbl.setObjectName("caption")
        self.loc_found_lbl.setWordWrap(True)
        c_lay.addWidget(self.loc_found_lbl)
        self.loc_we_edit.editingFinished.connect(self._validate_locations)

        self.loc_status_lbl = QLabel("", card)
        self.loc_status_lbl.setObjectName("secondary")
        self.loc_status_lbl.setWordWrap(True)
        c_lay.addWidget(self.loc_status_lbl)

        save_row = QHBoxLayout()
        self.tutorial_btn = make_button("Show tutorial again", variant="tertiary", size="small", parent=card)
        self.tutorial_btn.clicked.connect(self._show_tutorial)
        save_row.addWidget(self.tutorial_btn)
        save_row.addStretch(1)
        self.loc_save_btn = make_button("Save Locations", variant="primary", parent=card)
        self.loc_save_btn.clicked.connect(self._save_locations)
        save_row.addWidget(self.loc_save_btn)
        c_lay.addLayout(save_row)

        lay.addWidget(card)
        lay.addStretch(1)
        self._validate_locations()
        return w

    def _show_tutorial(self) -> None:
        from weq.dialogs import FirstRunDialog
        dlg = FirstRunDialog(self, current_we_path=self.loc_we_edit.text().strip(), show_tutorial=True)
        if dlg.exec() == FirstRunDialog.DialogCode.Accepted:   # it saved the folder: show it here too
            self.loc_we_edit.setText(dlg.chosen_path)
            self._validate_locations()

    def _browse_we_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select wallpaper app folder", self.loc_we_edit.text().strip())
        if chosen:
            self.loc_we_edit.setText(chosen)
            self._validate_locations()

    def _autodetect_we_dir(self) -> None:
        det = we_settings.autodetect().get("weDir") or ""
        if det:
            self.loc_we_edit.setText(det)
        self._validate_locations()

    def _validate_locations(self) -> bool:
        ok, warn, msg, dirs = we_settings.validate_we_dir(self.loc_we_edit.text().strip())
        self._we_dirs = dirs
        self.loc_found_lbl.setText(
            # zero-width space after each backslash lets long paths wrap in narrow windows
            f"Downloaded wallpapers: {dirs['workshopDir']}\nYour projects: {dirs['projectsDir']}".replace("\\", "\\​")
            if dirs else "")
        self.loc_status_lbl.setObjectName(("warn" if warn else "ok") if ok else "error")
        self.loc_status_lbl.setText(msg)
        self.loc_status_lbl.style().unpolish(self.loc_status_lbl)
        self.loc_status_lbl.style().polish(self.loc_status_lbl)
        return ok

    def _save_locations(self) -> None:
        if not self._validate_locations():
            return
        we_settings.save(self._we_dirs)
        show_toast(self, "Settings saved successfully", kind="ok")
        _log(f"Wallpaper app folder set to {self._we_dirs.get('weDir', '')}")
        _log(f"Workshop folder: {self._we_dirs.get('workshopDir', '')}")
        _log(f"Projects folder: {self._we_dirs.get('projectsDir', '')}")

    # --- Tab 3: Upscaler (see weq/settings_upscaler.py) ---
    def _build_upscaler_tab(self) -> QWidget:
        from weq.settings_upscaler import UpscalerTab
        self.upscaler_tab = UpscalerTab(self.main_app)
        return self.upscaler_tab

    # --- Tab 6: About (see weq/settings_about.py) ---
    def _build_about_tab(self) -> QWidget:
        from weq.settings_about import AboutTab
        self.about_tab = AboutTab()
        return self.about_tab

    # --- Tab 4: Presets ---
    def _build_presets_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(10)

        hdr = QHBoxLayout()
        lbl = QLabel("SAVED PRESETS", w)
        lbl.setObjectName("caption")
        hdr.addWidget(lbl)
        hdr.addStretch(1)
        self.new_preset_btn = make_button("New from Home", variant="primary", size="small", parent=w)
        self.new_preset_btn.clicked.connect(self._new_preset)
        hdr.addWidget(self.new_preset_btn)
        lay.addLayout(hdr)

        self.presets_list_layout = QVBoxLayout()
        self.presets_list_layout.setSpacing(6)
        lay.addLayout(self.presets_list_layout)
        lay.addStretch(1)
        self._refresh_presets_list()
        return w

    def _refresh_presets_list(self) -> None:
        while self.presets_list_layout.count():
            item = self.presets_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        presets = we_settings.get_presets()
        if not presets:
            empty = QLabel("No saved presets yet.", self)
            empty.setObjectName("secondary")
            self.presets_list_layout.addWidget(empty)
            return

        for name, data in presets.items():
            card = _make_card(None, self)
            row = QHBoxLayout()
            res = data.get("res") or "Original (no resize)"
            if res == "Custom...":
                res = f"{data.get('w')} x {data.get('h')}"
            size = data.get("size") or "No limit"
            if size == "Custom...":
                size = f"{data.get('mb')} MB"
            summary = f"{res} · {size}"
            info = QLabel(f"{name} ({summary})", card)
            info.setObjectName("caption")
            info.setWordWrap(True)  # long names wrap instead of pushing the buttons off a narrow window
            row.addWidget(info, 1)

            apply_btn = make_button("Apply", variant="primary", size="small", parent=card)
            apply_btn.clicked.connect(lambda _=False, n=name: self._apply_user_preset(n))
            row.addWidget(apply_btn)

            ren_btn = make_button("Rename", variant="secondary", size="small", parent=card)
            ren_btn.clicked.connect(lambda _=False, n=name: self._rename_preset(n))
            row.addWidget(ren_btn)

            del_btn = make_button("Delete", variant="danger", size="small", parent=card)
            del_btn.clicked.connect(lambda _=False, n=name: self._delete_preset(n))
            row.addWidget(del_btn)

            card.body.addLayout(row)  # type: ignore[attr-defined]
            self.presets_list_layout.addWidget(card)

    def _new_preset(self) -> None:
        if self.main_app and hasattr(self.main_app, "_save_preset_quick"):
            self.main_app._save_preset_quick()
            self._refresh_presets_list()

    def _apply_user_preset(self, name: str) -> None:
        if self.main_app and hasattr(self.main_app, "_apply_preset"):
            self.main_app._apply_preset(name)
            show_toast(self, f"Applied '{name}'", kind="ok")

    def _rename_preset(self, old_name: str) -> None:
        new_name, ok = QInputDialog.getText(self, "Rename preset", "New name:", text=old_name)
        if ok and new_name.strip() != old_name:
            try:
                new = we_settings.rename_preset(old_name, new_name)
            except ValueError as e:
                show_toast(self, str(e), kind="error")
                return
            _log(f"Preset renamed: {old_name} -> {new}", source="Presets")
            self._refresh_presets_list()
            if self.main_app and hasattr(self.main_app, "_refresh_preset_chips"):
                self.main_app._refresh_preset_chips()

    def _delete_preset(self, name: str) -> None:
        we_settings.delete_presets([name])
        _log(f"Preset deleted: {name}", source="Presets")
        self._refresh_presets_list()
        if self.main_app and hasattr(self.main_app, "_refresh_preset_chips"):
            self.main_app._refresh_preset_chips()
