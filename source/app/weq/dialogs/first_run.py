"""First-run dialog to configure the wallpaper app installation folder."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QLayout,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import we_settings
from weq.widgets.howto import FolderHowTo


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
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Welcome: set your folders")
        self.chosen_path: str = ""
        self._validated_dirs: dict = {}

        if not current_we_path:
            detected = we_settings.autodetect()
            current = we_settings.load()
            current_we_path = current.get("weDir") or detected.get("weDir") or ""

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.addStrut(452)   # width floor 500px
        # the layout sets the minimum, so buttons are never squeezed below their text (any theme / DPI)
        root.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        root.setSpacing(12)

        title = QLabel("Welcome: set your wallpaper app folder", self)
        title.setObjectName("title")
        title.setWordWrap(True)
        root.addWidget(title)

        intro = QLabel(
            "The app needs to know where the wallpaper app is installed. "
            "It finds your downloaded wallpapers and your projects from that one folder.\n"
            "You can change this anytime in Settings > Locations.",
            self,
        )
        intro.setObjectName("secondary")
        intro.setWordWrap(True)
        root.addWidget(intro)
        root.addWidget(FolderHowTo(self))

        field_lbl = QLabel("Wallpaper app folder", self)
        field_lbl.setObjectName("caption")
        root.addWidget(field_lbl)

        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        self.path_edit = QLineEdit(current_we_path, self)
        self.path_edit.setPlaceholderText("e.g. C:\\Program Files (x86)\\Steam\\steamapps\\common\\wallpaper_engine")
        self.path_edit.textChanged.connect(self._validate)
        path_row.addWidget(self.path_edit, 1)

        self.browse_btn = QPushButton("Browse...", self)
        self.browse_btn.setProperty("variant", "secondary")
        self.browse_btn.clicked.connect(self._browse)
        path_row.addWidget(self.browse_btn)

        self.detect_btn = QPushButton("Auto-detect", self)
        self.detect_btn.setProperty("variant", "secondary")
        self.detect_btn.clicked.connect(self._autodetect)
        path_row.addWidget(self.detect_btn)
        root.addLayout(path_row)

        self.status_lbl = QLabel("", self)
        self.status_lbl.setObjectName("caption")
        self.status_lbl.setWordWrap(True)
        root.addWidget(self.status_lbl)

        root.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.quit_btn = QPushButton("Quit", self)
        self.quit_btn.setProperty("variant", "secondary")
        self.quit_btn.clicked.connect(self._on_quit)
        btn_row.addWidget(self.quit_btn)

        btn_row.addStretch(1)

        self.save_btn = QPushButton("Save & Continue", self)
        self.save_btn.setProperty("variant", "primary")
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(self.save_btn)
        root.addLayout(btn_row)

        self._validate()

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

    def _on_save(self) -> None:
        if not self.save_btn.isEnabled():
            return
        self.chosen_path = self.path_edit.text().strip()
        try:
            we_settings.save(self._validated_dirs)
        except Exception:
            pass
        _log(f"Setup saved: wallpaper app at {self.chosen_path}")
        self.accept()

    def _on_quit(self) -> None:
        _log("Setup cancelled")
        self.reject()
