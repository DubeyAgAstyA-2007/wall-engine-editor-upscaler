"""Confirmation dialog before permanently deleting original wallpapers."""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QLayout,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


def _log(msg: str) -> None:
    try:
        from weq.log import log  # type: ignore

        log(msg, source="Home")
    except Exception:
        pass


class DeleteWarningDialog(QDialog):
    """Warn user before permanently deleting original Steam Workshop folders.

    exec() returns QDialog.Accepted to delete, QDialog.Rejected to keep.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        titles: Optional[list[str]] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("⚠ Delete originals?")
        self.never_warn: bool = False

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.addStrut(400)   # width floor 440px
        # the layout sets the minimum, so buttons are never squeezed below their text (any theme / DPI)
        root.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        root.setSpacing(10)

        hdr = QLabel("⚠ Delete originals?", self)
        hdr.setObjectName("error")
        hdr.setWordWrap(True)
        root.addWidget(hdr)

        msg = QLabel(
            "The conversion can fail or produce a damaged result. "
            "The original Workshop folder will be deleted permanently (it does not go to the Recycle Bin). "
            "Keeping the original is safer. Steam will download the wallpaper again unless you unsubscribe; "
            "the Workshop page opens after deletion so you can do that.",
            self,
        )
        msg.setObjectName("caption")
        msg.setWordWrap(True)
        root.addWidget(msg)

        if titles:
            preview = "\n".join(f"• {t}" for t in titles[:6])
            if len(titles) > 6:
                preview += f"\n…and {len(titles) - 6} more"
            titles_lbl = QLabel(preview, self)
            titles_lbl.setObjectName("secondary")
            titles_lbl.setWordWrap(True)
            root.addWidget(titles_lbl)

        self.never_warn_cb = QCheckBox("Never warn me again", self)
        root.addWidget(self.never_warn_cb)

        root.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self.delete_btn = QPushButton("Delete anyway", self)
        self.delete_btn.setProperty("variant", "danger")
        self.delete_btn.clicked.connect(self._on_delete)
        btn_row.addWidget(self.delete_btn)

        self.keep_btn = QPushButton("Keep original", self)
        self.keep_btn.setProperty("variant", "primary")
        self.keep_btn.setDefault(True)
        self.keep_btn.clicked.connect(self._on_keep)
        btn_row.addWidget(self.keep_btn)

        root.addLayout(btn_row)

    def _on_keep(self) -> None:
        self.never_warn = self.never_warn_cb.isChecked()
        _log("Delete original: you chose Keep")
        self.reject()

    def _on_delete(self) -> None:
        self.never_warn = self.never_warn_cb.isChecked()
        _log("Delete original: you chose Delete")
        self.accept()
