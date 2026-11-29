"""Non-modal window listing pictures that were not upscaled."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QLayout,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


class UpscaleFailuresWindow(QDialog):
    """Non-modal QDialog showing pictures that failed upscaling with Open folder buttons."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        failures: Optional[dict] = None,
    ) -> None:
        super().__init__(parent)
        self.setModal(False)
        self.setWindowTitle("Pictures that were not upscaled")
        self.failures: dict = dict(failures or {})
        self.open_folder_buttons: list[QPushButton] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.addStrut(520)   # width floor 560px
        # the layout sets the minimum, so buttons are never squeezed below their text (any theme / DPI)
        root.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        root.setSpacing(10)

        hdr = QLabel("Pictures that were not upscaled", self)
        hdr.setObjectName("title")
        root.addWidget(hdr)

        sub = QLabel(
            "These were left at their original size, so the wallpaper still works. "
            "Try again, or upscale a picture yourself and put it back.",
            self,
        )
        sub.setObjectName("secondary")
        sub.setWordWrap(True)
        root.addWidget(sub)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        container = QWidget(scroll)
        list_layout = QVBoxLayout(container)
        list_layout.setContentsMargins(0, 0, 8, 0)
        list_layout.setSpacing(8)

        total = 0
        if not self.failures:
            empty_lbl = QLabel("No failed upscales recorded.", container)
            empty_lbl.setObjectName("secondary")
            list_layout.addWidget(empty_lbl)
        else:
            for folder, entries in self.failures.items():
                card = QFrame(container)
                card.setObjectName("card")
                cl = QVBoxLayout(card)
                cl.setContentsMargins(12, 10, 12, 10)
                cl.setSpacing(6)

                top = QHBoxLayout()
                folder_lbl = QLabel(str(folder), card)
                folder_lbl.setObjectName("caption")
                folder_lbl.setWordWrap(True)
                top.addWidget(folder_lbl, 1)

                open_btn = QPushButton("Open folder", card)
                open_btn.setProperty("variant", "secondary")
                open_btn.setProperty("size", "small")
                open_btn.clicked.connect(lambda _=False, p=str(folder): self._open_folder(p))
                self.open_folder_buttons.append(open_btn)
                top.addWidget(open_btn)
                cl.addLayout(top)

                items = entries if isinstance(entries, (list, tuple)) else [entries]
                for entry in items:
                    total += 1
                    if isinstance(entry, dict):
                        name = entry.get("name") or entry.get("file") or str(entry)
                        reason = entry.get("error") or entry.get("reason") or ""
                        txt = f"• {name}" + (f" — {reason}" if reason else "")
                    else:
                        txt = f"• {entry}"
                    row_lbl = QLabel(txt, card)
                    row_lbl.setObjectName("secondary")
                    row_lbl.setWordWrap(True)
                    cl.addWidget(row_lbl)

                list_layout.addWidget(card)

        list_layout.addStretch(1)
        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        footer = QHBoxLayout()
        self.count_lbl = QLabel(f"{total} item(s)", self)
        self.count_lbl.setObjectName("caption")
        footer.addWidget(self.count_lbl)
        footer.addStretch(1)

        self.close_btn = QPushButton("Close", self)
        self.close_btn.setProperty("variant", "primary")
        self.close_btn.clicked.connect(self.close)
        footer.addWidget(self.close_btn)
        root.addLayout(footer)

    def _open_folder(self, folder: str) -> None:
        p = Path(folder)
        if p.exists():
            try:
                if os.name == "nt":
                    os.startfile(str(p))
                    return
            except Exception:
                pass
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
