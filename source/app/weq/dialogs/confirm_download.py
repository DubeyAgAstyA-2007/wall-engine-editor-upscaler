"""Confirmation dialog before downloading an AI model or FFmpeg."""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QLayout,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class ConfirmDownloadDialog(QDialog):
    """Ask user to confirm a model/tool download with its approximate size in MB.

    exec() returns QDialog.Accepted to download, QDialog.Rejected to cancel.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        name: str = "",
        size_mb: float = 0.0,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Confirm download")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.addStrut(372)   # width floor 420px
        # the layout sets the minimum, so buttons are never squeezed below their text (any theme / DPI)
        root.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        root.setSpacing(10)

        hdr = QLabel("Download required", self)
        hdr.setObjectName("title")
        root.addWidget(hdr)

        size_txt = f"{size_mb:.0f} MB" if size_mb >= 10 else f"{size_mb:.1f} MB"
        msg = QLabel(
            f"{name} needs a one-time {size_txt} download. Download now?",
            self,
        )
        msg.setObjectName("secondary")
        msg.setWordWrap(True)
        root.addWidget(msg)
        root.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self.cancel_btn = QPushButton("Cancel", self)
        self.cancel_btn.setProperty("variant", "secondary")
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.cancel_btn)

        self.download_btn = QPushButton(f"Download ({size_txt})", self)
        self.download_btn.setProperty("variant", "primary")
        self.download_btn.setDefault(True)
        self.download_btn.clicked.connect(self.accept)
        btn_row.addWidget(self.download_btn)

        root.addLayout(btn_row)
