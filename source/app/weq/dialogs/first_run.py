"""First-run dialog to configure the wallpaper app installation folder."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import we_settings
from weq.widgets.howto import FolderHowTo

_TUTORIAL_PAGES = (
    (
        "Welcome to Wall Engine",
        "Wall Engine turns Steam Workshop wallpapers into editable projects, "
        "resizes them to fit your screen and can upscale them with AI. "
        "Everything runs on your own PC. This quick tour takes under a minute.",
    ),
    (
        "Add wallpapers",
        "Click Library to browse the wallpapers you downloaded from the Workshop, "
        "or drop a wallpaper folder on the box at the top. Each one goes into the "
        "queue with its exact resolution.",
    ),
    (
        "Choose how to convert",
        "Pick a preset, or use the two tabs. Adjust resolution shrinks textures to "
        "fit your screen and can upscale them with AI (never past 4K). Adjust size "
        "keeps the whole folder under a size limit. Preview shows the original and "
        "converted textures side by side.",
    ),
    (
        "Convert and find your results",
        "Press Start. Every conversion makes a new (editable) copy in your projects, "
        "so your original wallpapers are never changed. The Converted button lists "
        "your copies and can move old ones to the Recycle Bin. Open a copy in the "
        "wallpaper editor to edit it.",
    ),
)


def _log(msg: str) -> None:
    try:
        from weq.log import log  # type: ignore

        log(msg, source="Home")
    except Exception:
        pass


class FirstRunDialog(QDialog):
    """Modal first-run dialog asking the user to configure the wallpaper app folder.

    exec() returns QDialog.Accepted when saved; .chosen_path holds the chosen path.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        current_we_path: str = "",
        show_tutorial: Optional[bool] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Welcome: set your folders")
        self.chosen_path: str = ""
        self._validated_dirs: dict = {}
        if show_tutorial is None:
            show_tutorial = not bool(we_settings.get("tutorialDone"))
        self._show_tutorial = bool(show_tutorial)

        if not current_we_path:
            detected = we_settings.autodetect()
            current = we_settings.load()
            current_we_path = current.get("weDir") or detected.get("weDir") or ""

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.addStrut(452)   # width floor 500px
        root.setSpacing(12)

        self.step_lbl = QLabel("", self)
        self.step_lbl.setObjectName("caption")
        self.step_lbl.setWordWrap(True)
        root.addWidget(self.step_lbl)

        self.stack = QStackedWidget(self)
        root.addWidget(self.stack, 1)

        for page_title, page_body in _TUTORIAL_PAGES:
            page = QWidget(self.stack)
            page_lay = QVBoxLayout(page)
            page_lay.setContentsMargins(0, 0, 0, 0)
            page_lay.setSpacing(12)

            title_lbl = QLabel(page_title, page)
            title_lbl.setObjectName("title")
            title_lbl.setWordWrap(True)
            page_lay.addWidget(title_lbl)

            body_lbl = QLabel(page_body, page)
            body_lbl.setObjectName("secondary")
            body_lbl.setWordWrap(True)
            page_lay.addWidget(body_lbl)

            page_lay.addStretch(1)
            self.stack.addWidget(page)

        self.folder_page = QWidget(self.stack)
        folder_lay = QVBoxLayout(self.folder_page)
        folder_lay.setContentsMargins(0, 0, 0, 0)
        folder_lay.setSpacing(12)

        title = QLabel("Welcome: set your wallpaper app folder", self.folder_page)
        title.setObjectName("title")
        title.setWordWrap(True)
        folder_lay.addWidget(title)

        intro = QLabel(
            "The app needs to know where the wallpaper app is installed. "
            "It finds your downloaded wallpapers and your projects from that one folder.\n"
            "You can change this anytime in Settings > Locations.",
            self.folder_page,
        )
        intro.setObjectName("secondary")
        intro.setWordWrap(True)
        folder_lay.addWidget(intro)
        self.howto = FolderHowTo(self.folder_page)
        folder_lay.addWidget(self.howto)
        self.howto.toggle.clicked.connect(lambda: QTimer.singleShot(0, self._grow_for_howto))

        field_lbl = QLabel("Wallpaper app folder", self.folder_page)
        field_lbl.setObjectName("caption")
        field_lbl.setWordWrap(True)
        folder_lay.addWidget(field_lbl)

        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        self.path_edit = QLineEdit(current_we_path, self.folder_page)
        self.path_edit.setPlaceholderText("e.g. C:\\Program Files (x86)\\Steam\\steamapps\\common\\wallpaper_engine")
        self.path_edit.textChanged.connect(self._validate)
        path_row.addWidget(self.path_edit, 1)

        self.browse_btn = QPushButton("Browse...", self.folder_page)
        self.browse_btn.setProperty("variant", "secondary")
        self.browse_btn.clicked.connect(self._browse)
        path_row.addWidget(self.browse_btn)

        self.detect_btn = QPushButton("Auto-detect", self.folder_page)
        self.detect_btn.setProperty("variant", "secondary")
        self.detect_btn.clicked.connect(self._autodetect)
        path_row.addWidget(self.detect_btn)
        folder_lay.addLayout(path_row)

        self.status_lbl = QLabel("", self.folder_page)
        self.status_lbl.setObjectName("caption")
        self.status_lbl.setWordWrap(True)
        folder_lay.addWidget(self.status_lbl)
        folder_lay.addStretch(1)
        self.stack.addWidget(self.folder_page)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.quit_btn = QPushButton("Quit", self)
        self.quit_btn.setProperty("variant", "secondary")
        self.quit_btn.clicked.connect(self._on_quit)
        btn_row.addWidget(self.quit_btn)

        btn_row.addStretch(1)

        self.skip_btn = QPushButton("Skip tutorial", self)
        self.skip_btn.setProperty("variant", "tertiary")
        self.skip_btn.clicked.connect(lambda: self._go(self.stack.indexOf(self.folder_page)))
        btn_row.addWidget(self.skip_btn)

        self.back_btn = QPushButton("Back", self)
        self.back_btn.setProperty("variant", "secondary")
        self.back_btn.clicked.connect(lambda: self._go(self.stack.currentIndex() - 1))
        btn_row.addWidget(self.back_btn)

        self.next_btn = QPushButton("Next", self)
        self.next_btn.setProperty("variant", "primary")
        self.next_btn.clicked.connect(lambda: self._go(self.stack.currentIndex() + 1))
        btn_row.addWidget(self.next_btn)

        self.save_btn = QPushButton("Save && Continue", self)   # && shows a literal &
        self.save_btn.setProperty("variant", "primary")
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(self.save_btn)
        root.addLayout(btn_row)

        self._validate()
        self._go(0 if self._show_tutorial else self.stack.indexOf(self.folder_page))
        # floor = the larger of 500x420 and what the layout needs, so buttons are never squeezed below their text
        # (any theme / DPI); the default constraint keeps wrapped labels' height-for-width, so status lines are not cut
        self._fit_floor()

    def _fit_floor(self) -> None:
        m = self.layout().minimumSize()
        w = max(500, m.width())
        h = max(420, m.height(), self.heightForWidth(w))                       # tall enough for the wrapped status text
        scr = self.screen().availableGeometry().height() if self.screen() else 10_000
        self.setMinimumSize(w, min(h, scr - 60))                               # never taller than the screen

    def _grow_for_howto(self) -> None:
        """Opening the picture guide makes the window taller instead of squeezing the pictures."""
        self._fit_floor()
        self.resize(self.width(), max(self.height(), self.minimumHeight()))

    def _go(self, index: int) -> None:
        index = max(0, min(index, self.stack.count() - 1))
        self.stack.setCurrentIndex(index)
        on_folder = self.stack.currentWidget() is self.folder_page
        self.skip_btn.setVisible(not on_folder)
        self.next_btn.setVisible(not on_folder)
        self.save_btn.setVisible(on_folder)
        self.back_btn.setVisible((not on_folder) or self._show_tutorial)
        self.back_btn.setEnabled(index > 0)
        self.step_lbl.setVisible(self._show_tutorial)
        self.step_lbl.setText(f"Step {index + 1} of {self.stack.count()}")
        self.next_btn.setDefault(not on_folder)
        self.save_btn.setDefault(on_folder)

    def _browse(self) -> None:
        start = self.path_edit.text().strip() or str(we_settings.autodetect().get("weDir") or "")
        chosen = QFileDialog.getExistingDirectory(self, "Select wallpaper app folder", start)
        if chosen:
            self.path_edit.setText(chosen)

    def _autodetect(self) -> None:
        det = we_settings.autodetect().get("weDir") or ""
        if det:
            self.path_edit.setText(det)

    def _validate(self) -> None:
        raw = self.path_edit.text().strip()
        ok, warn, msg, dirs = we_settings.validate_we_dir(raw)
        self._validated_dirs = dirs
        self.save_btn.setEnabled(ok)
        self.status_lbl.setObjectName(("warn" if warn else "ok") if ok else "error")
        self.status_lbl.setText(
            # zero-width space after each backslash lets long paths wrap
            f"{msg}\nDownloaded wallpapers: {dirs['workshopDir']}\nYour projects: {dirs['projectsDir']}".replace("\\", "\\​")
            if dirs else msg)
        self.status_lbl.style().unpolish(self.status_lbl)
        self.status_lbl.style().polish(self.status_lbl)
        if hasattr(self, "stack"):
            self._fit_floor()

    def _on_save(self) -> None:
        if not self.save_btn.isEnabled():
            return
        self.chosen_path = self.path_edit.text().strip()
        try:
            we_settings.save(self._validated_dirs)
            we_settings.set("tutorialDone", True)
        except Exception:
            pass
        _log(f"Setup saved: wallpaper app at {self.chosen_path}")
        self.accept()

    def _on_quit(self) -> None:
        _log("Setup cancelled")
        self.reject()
