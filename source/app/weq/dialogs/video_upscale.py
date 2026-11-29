"""Confirmation modal before upscaling a video wallpaper."""

from __future__ import annotations

from typing import Any, Optional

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


def _info_get(info: Any, key: str, default: Any) -> Any:
    if isinstance(info, dict):
        return info.get(key, default)
    return getattr(info, key, default)


class VideoUpscaleDialog(QDialog):
    """Confirmation modal before upscaling a video file.

    exec() returns QDialog.Accepted to upscale video, QDialog.Rejected to skip.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        info: Any = None,
        is_queue: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Upscale this video?")
        self.apply_all: bool = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.addStrut(392)   # width floor 440px
        # the layout sets the minimum, so buttons are never squeezed below their text (any theme / DPI)
        root.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        root.setSpacing(10)

        hdr = QLabel("Upscale this video?", self)
        hdr.setObjectName("title")
        root.addWidget(hdr)

        info = info or {}
        # keys from we_upscale.upscale_video: name, from, to, seconds, est_minutes, temp_gb
        vname = _info_get(info, "name", "Video")
        vw, vh = _info_get(info, "from", (0, 0))
        target_w, target_h = _info_get(info, "to", (0, 0))
        vdur = float(_info_get(info, "seconds", 0) or 0)
        est_min = _info_get(info, "est_minutes", 1)
        est_gb = _info_get(info, "temp_gb", 1)

        body = QLabel(
            f"{vname} is {vw} x {vh} and {int(round(vdur))} seconds long. "
            f"Upscaling it to {target_w} x {target_h} will take about {est_min} minutes "
            f"and needs about {est_gb} GB of free space while it works.",
            self,
        )
        body.setObjectName("secondary")
        body.setWordWrap(True)
        root.addWidget(body)

        self.apply_all_cb = QCheckBox("Apply to other videos", self)
        self.apply_all_cb.setVisible(bool(is_queue))
        root.addWidget(self.apply_all_cb)

        root.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self.skip_btn = QPushButton("Keep original size", self)
        self.skip_btn.setProperty("variant", "secondary")
        self.skip_btn.clicked.connect(self._on_skip)
        btn_row.addWidget(self.skip_btn)

        self.upscale_btn = QPushButton("Upscale", self)
        self.upscale_btn.setProperty("variant", "primary")
        self.upscale_btn.setDefault(True)
        self.upscale_btn.clicked.connect(self._on_upscale)
        btn_row.addWidget(self.upscale_btn)

        root.addLayout(btn_row)

    def _on_upscale(self) -> None:
        self.apply_all = self.apply_all_cb.isChecked()
        _log("Video upscale: you chose Upscale")
        self.accept()

    def _on_skip(self) -> None:
        self.apply_all = self.apply_all_cb.isChecked()
        _log("Video upscale: you chose Keep original")
        self.reject()
