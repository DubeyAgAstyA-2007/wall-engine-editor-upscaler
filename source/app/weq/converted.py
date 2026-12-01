"""Converted window: every wallpaper this app has converted (the "(editable)" folders), with one-click delete to the Recycle Bin."""

from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes
from pathlib import Path
from typing import Optional

import os
import subprocess
import sys

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QAbstractItemView, QApplication, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QSizePolicy, QVBoxLayout, QWidget

import we_convert
import we_settings
from weq.log import log as wlog
from weq.queue_model import _folder_mb
from weq.widgets.glow_delegate import GlowItemDelegate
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


def _preview(d: Path) -> Optional[Path]:
    return next((d / n for n in ("preview.jpg", "preview.png", "preview.gif") if (d / n).is_file()), None)


def open_in_we(folder: Path) -> bool:
    """Ask the wallpaper app to open this project. False when the app folder is not set or it fails."""
    we = Path(we_settings.load().get("weDir") or "")
    exe = next((we / n for n in ("wallpaper64.exe", "wallpaper32.exe") if (we / n).is_file()), None)
    if not exe:
        return False
    try:
        subprocess.Popen([str(exe), "-control", "openWallpaper", "-file", str(folder / "project.json")],
                         creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        return True
    except OSError:
        return False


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
        self.list.setItemDelegate(GlowItemDelegate(self.list))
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
            it = QListWidgetItem()
            it.setData(Qt.ItemDataRole.UserRole, str(r["path"]))
            row = self._row_widget(r)
            it.setSizeHint(QSize(100, row.sizeHint().height() + 8))
            self.list.addItem(it)
            self.list.setItemWidget(it, row)
        self.status.setText(f"{len(rows)} converted wallpaper(s). Deleting moves them to the Recycle Bin." if rows
                            else "Nothing converted yet.")
        self._sync()

    def _row_widget(self, r: dict) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(12)
        pic = QLabel(w)
        pic.setFixedSize(128, 72)
        pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pm = QPixmap(str(_preview(r["path"]))) if _preview(r["path"]) else QPixmap()
        if pm.isNull():
            pic.setText("No preview")
            pic.setObjectName("secondary")
        else:
            pic.setPixmap(pm.scaled(pic.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        lay.addWidget(pic)
        info = QVBoxLayout()
        name = QLabel(_TAG.sub("", r["name"]), w)
        name.setWordWrap(True)
        meta = QLabel(f"{r['mb']:.0f} MB  ·  {time.strftime('%d %b %Y %H:%M', time.localtime(r['time']))}", w)
        meta.setObjectName("secondary")
        meta.setWordWrap(True)
        info.addWidget(name)
        info.addWidget(meta)
        lay.addLayout(info, 1)
        folder_btn = make_button("Open folder", variant="secondary", size="small", parent=w)
        folder_btn.clicked.connect(lambda _=False, p=r["path"]: os.startfile(str(p)))
        lay.addWidget(folder_btn)
        for b in (folder_btn,):
            b.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        ed_btn = make_button("Open editor", variant="secondary", size="small", parent=w)
        ed_btn.setToolTip("Open Wallpaper Engine and copy this wallpaper's folder path")
        ed_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        ed_btn.clicked.connect(lambda _=False, p=r["path"]: self._open_editor(p))
        lay.addWidget(ed_btn)
        we_btn = make_button("Set active", variant="primary", size="small", parent=w)
        we_btn.clicked.connect(lambda _=False, p=r["path"]: self._open_we(p))
        we_btn.setToolTip("Make this your active wallpaper in Wallpaper Engine")
        we_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        lay.addWidget(we_btn)
        return w

    def _open_editor(self, folder: Path) -> None:
        """No command opens one project in the editor: open the app, put the path on the clipboard, tell the user the clicks."""
        we = Path(we_settings.load().get("weDir") or "")
        exe = next((we / n for n in ("wallpaper64.exe", "wallpaper32.exe") if (we / n).is_file()), None)
        if not exe:
            QMessageBox.warning(self, "Wallpaper Engine", "Set the app folder in Settings > Locations first.")
            return
        QApplication.clipboard().setText(str(folder))
        subprocess.Popen([str(exe)], creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        QMessageBox.information(self, "Open in the editor", "Wallpaper Engine is opening and the wallpaper's folder path is copied.\n\n"
                                "1. Click Wallpaper Editor.\n2. Choose Open.\n3. Paste the path (Ctrl+V) and confirm.")

    def _open_we(self, folder: Path) -> None:
        if not open_in_we(folder):
            QMessageBox.warning(self, "Wallpaper Engine", "Could not start Wallpaper Engine. Check the app folder in Settings > Locations.")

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
