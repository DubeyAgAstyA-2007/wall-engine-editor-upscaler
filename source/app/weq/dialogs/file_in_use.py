"""Dialog shown when output files are locked by the wallpaper app or another app."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

from PySide6.QtWidgets import (
    QLayout,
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


class FileInUseDialog(QDialog):
    """Modal popup when output files cannot be replaced because they are open.

    .choice is one of ("retry", "skip", "cancel") after exec().
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        path: Union[str, list[str], list[Path]] = "",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Files are in use")
        self.choice: str = "cancel"

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.addStrut(412)   # width floor 460px
        # the layout sets the minimum, so buttons are never squeezed below their text (any theme / DPI)
        root.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        root.setSpacing(10)

        hdr = QLabel("Files are in use", self)
        hdr.setObjectName("title")
        root.addWidget(hdr)

        top_msg = QLabel(
            "The wallpaper app (or another program) has these files open, so they can't be replaced yet:",
            self,
        )
        top_msg.setObjectName("secondary")
        top_msg.setWordWrap(True)
        root.addWidget(top_msg)

        if isinstance(path, (list, tuple)):
            names = [Path(p).name for p in path[:5]]
        elif path:
            names = [Path(path).name]
        else:
            names = ["(output file)"]

        files_lbl = QLabel("\n".join(f"• {n}" for n in names), self)
        files_lbl.setObjectName("caption")
        files_lbl.setWordWrap(True)
        root.addWidget(files_lbl)

        bot_msg = QLabel(
            "Your converted wallpaper is ready and waiting. Nothing has been lost.",
            self,
        )
        bot_msg.setObjectName("secondary")
        bot_msg.setWordWrap(True)
        root.addWidget(bot_msg)
        root.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self.cancel_btn = QPushButton("Cancel", self)
        self.cancel_btn.setProperty("variant", "tertiary")
        self.cancel_btn.clicked.connect(self._on_cancel)
        btn_row.addWidget(self.cancel_btn)

        self.stop_retry_btn = QPushButton("Stop wallpaper and retry", self)
        self.stop_retry_btn.setProperty("variant", "secondary")
        self.stop_retry_btn.clicked.connect(self._on_stop_retry)
        btn_row.addWidget(self.stop_retry_btn)

        self.retry_btn = QPushButton("Retry", self)
        self.retry_btn.setProperty("variant", "primary")
        self.retry_btn.setDefault(True)
        self.retry_btn.clicked.connect(self._on_retry)
        btn_row.addWidget(self.retry_btn)

        root.addLayout(btn_row)

    def _on_retry(self) -> None:
        self.choice = "retry"
        _log("Files in use: you chose Retry")
        self.accept()

    def _on_stop_retry(self) -> None:
        self.choice = "stop_retry"
        _log("Files in use: you chose Stop wallpaper and retry")
        self.accept()

    def _on_cancel(self) -> None:
        self.choice = "cancel"
        _log("Files in use: you chose Cancel")
        self.reject()
