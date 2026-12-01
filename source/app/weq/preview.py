"""Preview window for Scene (side-by-side texture compare) and non-Scene wallpapers."""

from __future__ import annotations

import io
import os
import re
import shutil
import struct
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from weq.widgets.simple import (
    LogPanel,
    apply_window_chrome,
    attach_background,
    make_button,
)


_IMG_EXT = (".png", ".jpg", ".jpeg")


def _original_image(src_dir: Path, rel: Path):
    """Original texture for a converted image: loose file in the source, else the same-stem entry in scene.pkg
    (port of Tk PreviewWindow._extract_original_image)."""
    from PIL import Image
    for ext in _IMG_EXT:
        cand = src_dir / rel.with_suffix(ext)
        if cand.is_file():
            return Image.open(cand)
    pkg = src_dir / "scene.pkg"
    if not pkg.is_file():
        return None
    import we_tex
    import we_unpack
    b = pkg.read_bytes()
    _magic, p = we_unpack.read_str(b, 0)
    count = struct.unpack_from("<I", b, p)[0]
    p += 4
    entries = []
    for _ in range(count):
        name, p = we_unpack.read_str(b, p)
        off, size = struct.unpack_from("<II", b, p)
        p += 8
        entries.append((name, off, size))
    want = rel.with_suffix("").as_posix().lower()
    seq = re.match(r"(.*)_(\d{4})$", want)          # converted image-sequence frame: name_0001 comes from name.tex, frame 1
    for name, off, size in entries:   # data starts after the header, offsets are relative to it
        if Path(name).suffix.lower() not in (".tex",) + _IMG_EXT:
            continue
        stem, frame = Path(name).with_suffix("").as_posix().lower(), None
        if stem != want:
            if not (seq and stem == seq.group(1) and name.lower().endswith(".tex")):
                continue
            frame = int(seq.group(2))
        payload = b[p + off:p + off + size]
        if name.lower().endswith(".tex"):
            t = we_tex.parse(payload)
            return we_tex.decode(t, frame, 0) if frame is not None else we_tex.decode(t)
        return Image.open(io.BytesIO(payload))
    return None


def build_preview(src: str, out_root: str, **convert_kw) -> dict[str, tuple[str, str]]:
    """Convert src into out_root (a temp folder) with the chosen options, then pair the 12 largest result
    images with their originals. Returns {relative name: (original png, converted image)}. Worker thread only."""
    import we_convert
    out = Path(we_convert.convert(src, out_root=out_root, **convert_kw))
    src_dir = Path(src)
    orig_dir = Path(out_root) / "_original"
    imgs = [f for f in out.rglob("*") if f.suffix.lower() in _IMG_EXT and f.parent != out]
    imgs = sorted(imgs, key=lambda f: f.stat().st_size, reverse=True)[:12]
    pairs: dict[str, tuple[str, str]] = {}
    for f in imgs:
        rel = f.relative_to(out)
        orig_path = ""
        try:
            im = _original_image(src_dir, rel)
            if im is not None:
                dst = orig_dir / rel.with_suffix(".png")
                dst.parent.mkdir(parents=True, exist_ok=True)
                im.convert("RGBA").save(dst)
                orig_path = str(dst)
        except Exception:
            pass   # the converted side still shows; original says "not available"
        pairs[rel.as_posix()] = (orig_path, str(f))
    return pairs


class _PanLabel(QLabel):
    """Image label supporting drag-to-pan and synchronized pan offset."""

    panned = Signal(QPoint)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._dragging = False
        self._last_pos = QPoint()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def mousePressEvent(self, ev: QMouseEvent) -> None:
        if ev.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._last_pos = ev.pos()

    def mouseMoveEvent(self, ev: QMouseEvent) -> None:
        if self._dragging:
            delta = ev.pos() - self._last_pos
            self._last_pos = ev.pos()
            self.panned.emit(delta)

    def mouseReleaseEvent(self, ev: QMouseEvent) -> None:
        self._dragging = False


class PreviewWindow(QMainWindow):
    """PreviewWindow matching Tk _build_scene_view and _build_non_scene_view."""

    def __init__(
        self,
        main_app: Optional[Any] = None,
        item: Optional[dict[str, Any]] = None,
        textures: Optional[dict[str, tuple[str, str]]] = None,
        parent: Optional[QWidget] = None,
        temp_dir: Optional[str] = None,
    ) -> None:
        super().__init__(parent)
        self.main_app = main_app
        self.item: dict[str, Any] = dict(item or {})
        self.textures: dict[str, tuple[str, str]] = dict(textures or {})
        self._zoom_1to1 = False
        self._bg_layer: Optional[QWidget] = None
        self._chrome_applied = False
        self._temp_dir = temp_dir       # removed on close
        self._headings: dict[QLabel, tuple[QLabel, str]] = {}

        title = self.item.get("title") or "Wallpaper"
        self.setWindowTitle(f"Preview: {title}")
        self.setMinimumSize(500, 440)
        self.resize(900, 680)

        self._build_ui()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._chrome_applied:
            self._chrome_applied = True
            apply_window_chrome(self)

    def closeEvent(self, event) -> None:
        if self._temp_dir:
            shutil.rmtree(self._temp_dir, ignore_errors=True)
            self._temp_dir = None
        super().closeEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._bg_layer is not None and self.centralWidget() is not None:
            self._bg_layer.resize(self.centralWidget().size())

    def _build_ui(self) -> None:
        page = QWidget(self)
        page.setObjectName("page")
        self.setCentralWidget(page)
        self._bg_layer = attach_background(page)

        self.root_layout = QVBoxLayout(page)
        self.root_layout.setContentsMargins(20, 16, 20, 16)
        self.root_layout.setSpacing(10)

        wtype = str(self.item.get("type") or "scene").lower()
        if wtype == "scene":
            self._build_scene_view(page)
        else:
            self._build_non_scene_view(page)

        self.log_panel = LogPanel(page)
        self.log_panel.setVisible(False)
        self.root_layout.addWidget(self.log_panel)

        bot = QHBoxLayout()
        bot.addStretch(1)
        self.log_btn = make_button("Show Log", variant="tertiary", size="small", parent=page)
        self.log_btn.clicked.connect(self._toggle_log)
        bot.addWidget(self.log_btn)

        self.close_btn = make_button("Close", variant="secondary", parent=page)
        self.close_btn.clicked.connect(self.close)
        bot.addWidget(self.close_btn)
        self.root_layout.addLayout(bot)

    def _build_scene_view(self, page: QWidget) -> None:
        bar = QHBoxLayout()
        bar.setSpacing(8)
        lbl = QLabel("Texture:", page)
        lbl.setObjectName("caption")
        bar.addWidget(lbl)

        self.tex_cb = QComboBox(page)
        self.tex_cb.addItems(list(self.textures.keys()) or ["(no textures)"])
        self.tex_cb.currentTextChanged.connect(self._load_texture_pair)
        bar.addWidget(self.tex_cb, 1)

        self.zoom_btn = make_button("Zoom: Fit", variant="secondary", size="small", parent=page)
        self.zoom_btn.clicked.connect(self._toggle_zoom)
        bar.addWidget(self.zoom_btn)
        self.root_layout.addLayout(bar)

        panes = QHBoxLayout()
        panes.setSpacing(10)

        orig_box, self.orig_scroll, self.orig_lbl = self._make_pane(page, "Original")
        conv_box, self.conv_scroll, self.conv_lbl = self._make_pane(page, "Converted")
        panes.addWidget(orig_box, 1)
        panes.addWidget(conv_box, 1)
        self.root_layout.addLayout(panes, 1)

        self.orig_lbl.panned.connect(self._sync_pan)
        self.conv_lbl.panned.connect(self._sync_pan)
        self._load_texture_pair(self.tex_cb.currentText())

    def _make_pane(self, parent: QWidget, heading: str) -> tuple[QFrame, QScrollArea, _PanLabel]:
        box = QFrame(parent)
        box.setObjectName("card")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 8, 8, 8)
        lbl = QLabel(heading, box)
        lbl.setObjectName("caption")
        lay.addWidget(lbl)
        sa = QScrollArea(box)
        sa.setWidgetResizable(True)
        pan = _PanLabel(sa)
        sa.setWidget(pan)
        lay.addWidget(sa, 1)
        self._headings[pan] = (lbl, heading)
        return box, sa, pan

    def _build_non_scene_view(self, page: QWidget) -> None:
        card = QFrame(page)
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)

        title = QLabel(str(self.item.get("title") or "Non-scene wallpaper"), card)
        title.setObjectName("title")
        lay.addWidget(title)

        info = QLabel(
            f"Type: {self.item.get('type', 'unknown')}\n"
            f"Output: {self.item.get('out_dir') or self.item.get('path') or '(pending)'}",
            card,
        )
        info.setObjectName("secondary")
        info.setWordWrap(True)
        lay.addWidget(info)

        self.open_folder_btn = make_button("Open folder", variant="primary", parent=card)
        self.open_folder_btn.clicked.connect(self._open_folder)
        lay.addWidget(self.open_folder_btn)
        lay.addStretch(1)
        self.root_layout.addWidget(card, 1)

    def _load_texture_pair(self, key: str) -> None:
        pair = self.textures.get(key)
        if not pair:
            self.orig_lbl.setText("No original preview")
            self.conv_lbl.setText("No converted preview")
            return
        self._set_pixmap(self.orig_lbl, pair[0])
        self._set_pixmap(self.conv_lbl, pair[1])

    def _set_pixmap(self, lbl: _PanLabel, path: str) -> None:
        head, base = self._headings.get(lbl, (None, ""))
        if head is not None:
            head.setText(base)
        if path and Path(path).is_file():
            pm = QPixmap(path)
            if not pm.isNull():
                if head is not None:
                    head.setText(f"{base}  ·  {pm.width()} x {pm.height()}, {Path(path).stat().st_size / 1048576:.2f} MB")
                if not self._zoom_1to1:
                    pm = pm.scaled(380, 380, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                lbl.setPixmap(pm)
                return
        lbl.setText("Preview not available")

    def _toggle_zoom(self) -> None:
        self._zoom_1to1 = not self._zoom_1to1
        self.zoom_btn.setText("Zoom: 1:1" if self._zoom_1to1 else "Zoom: Fit")
        self._load_texture_pair(self.tex_cb.currentText())

    def _sync_pan(self, delta: QPoint) -> None:
        for sa in (self.orig_scroll, self.conv_scroll):
            hb = sa.horizontalScrollBar()
            vb = sa.verticalScrollBar()
            hb.setValue(hb.value() - delta.x())
            vb.setValue(vb.value() - delta.y())

    def _open_folder(self) -> None:
        target = self.item.get("out_dir") or self.item.get("path") or ""
        if target and Path(target).exists() and os.name == "nt":
            os.startfile(str(target))

    def _toggle_log(self) -> None:
        vis = not self.log_panel.isVisible()
        self.log_panel.setVisible(vis)
        self.log_btn.setText("Hide Log" if vis else "Show Log")
