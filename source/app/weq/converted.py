"""Converted window: every wallpaper this app has converted (the "(editable)" folders), with one-click delete to the Recycle Bin."""

from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QVBoxLayout, QWidget

import we_convert
from weq.log import log as wlog
from weq.queue_model import _folder_mb
from weq.widgets.simple import apply_window_chrome, attach_background, make_button
from weq.workers import run_in_pool

_TAG = re.compile(r" \(editable(?: \d+)?\)$")


def list_converted(projects_dir: Path) -> list[dict]:
    """Converted wallpaper folders in projects_dir, newest first."""
    rows = []
    try:
        for d in projects_dir.iterdir():
            if d.is_dir() and _TAG.search(d.name) and (d / "project.json").is_file():
                rows.append({"name": d.name, "path": d, "mb": _folder_mb(d), "time": d.stat().st_mtime})
    except OSError:
        pass
    return sorted(rows, key=lambda r: r["time"], reverse=True)


def to_recycle_bin(paths: list[Path]) -> bool:
    """Move folders to the Windows Recycle Bin (recoverable). True when Windows reports success."""
    class OP(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_ushort), ("aborted", wintypes.BOOL), ("mappings", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]
    op = OP(None, 3, "\0".join(str(p) for p in paths) + "\0\0", None, 0x40 | 0x10 | 0x4 | 0x400, False, None, None)   # delete, undo, no prompts
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.aborted


class ConvertedWindow(QMainWindow):
    def __init__(self, main_app: Optional[QWidget] = None) -> None:
        super().__init__(main_app)
        self.setWindowTitle("Converted wallpapers")
        self.setMinimumSize(480, 380)
        self.resize(720, 560)
        self._chrome_applied = False
        page = QWidget(self)
        page.setObjectName("page")
        self.setCentralWidget(page)
        self._bg = attach_background(page)
        root = QVBoxLayout(page)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)
        self.status = QLabel("", page)
        self.status.setObjectName("secondary")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.list = QListWidget(page)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.itemSelectionChanged.connect(self._sync)
        root.addWidget(self.list, 1)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.all_btn = make_button("Select all", variant="tertiary", size="small", parent=page)
        self.all_btn.clicked.connect(self.list.selectAll)
        bar.addWidget(self.all_btn)
        self.rescan_btn = make_button("Rescan", variant="secondary", size="small", parent=page)
        self.rescan_btn.clicked.connect(self.rescan)
        bar.addWidget(self.rescan_btn)
        bar.addStretch(1)
        self.del_btn = make_button("Delete selected", variant="danger", parent=page)
        self.del_btn.clicked.connect(self.delete_selected)
        bar.addWidget(self.del_btn)
        self.close_btn = make_button("Close", variant="secondary", parent=page)
        self.close_btn.clicked.connect(self.close)
        bar.addWidget(self.close_btn)
        root.addLayout(bar)
        self._sync()
        self.rescan()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._chrome_applied:
            self._chrome_applied = True
            apply_window_chrome(self)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.centralWidget() is not None:
            self._bg.resize(self.centralWidget().size())

    def rescan(self) -> None:
        self.status.setText("Looking for converted wallpapers...")
        run_in_pool(lambda: list_converted(we_convert.get_projects_dir()), on_done=self._fill)

    def _fill(self, rows: list[dict]) -> None:
        self.list.clear()
        for r in rows:
            it = QListWidgetItem(f"{r['name']}    ·    {r['mb']:.0f} MB    ·    {time.strftime('%d %b %Y %H:%M', time.localtime(r['time']))}")
            it.setData(Qt.ItemDataRole.UserRole, str(r["path"]))
            self.list.addItem(it)
        self.status.setText(f"{len(rows)} converted wallpaper(s). Deleting moves them to the Recycle Bin." if rows
                            else "Nothing converted yet.")
        self._sync()

    def _sync(self) -> None:
        n = len(self.list.selectedItems())
        self.del_btn.setEnabled(n > 0)
        self.del_btn.setText(f"Delete selected ({n})" if n else "Delete selected")

    def delete_selected(self) -> None:
        paths = [Path(i.data(Qt.ItemDataRole.UserRole)) for i in self.list.selectedItems()]
        if not paths:
            return
        ans = QMessageBox.question(self, "Delete converted wallpapers", f"Move {len(paths)} converted wallpaper(s) to the Recycle Bin?\n"
                                   "Your original wallpapers are not touched.")
        if ans != QMessageBox.StandardButton.Yes:
            return
        ok = to_recycle_bin(paths)
        wlog(f"Deleted {len(paths)} converted wallpaper(s)" if ok else "Could not delete some converted wallpapers (are they open?)", source="Converted")
        self.rescan()
