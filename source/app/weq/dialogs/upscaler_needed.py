"""Dialog shown when upscaling is required for a smaller wallpaper."""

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


def _log(msg: str) -> None:
    try:
        from weq.log import log  # type: ignore

        log(msg, source="Home")
    except Exception:
        pass


class UpscalerNeededDialog(QDialog):
    """Modal popup when target resolution exceeds scene resolution and upscaler isn't ready.

    .choice is one of ("upscale", "original", "cancel") after exec().
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        scene_wh: tuple[int, int] = (1920, 1080),
        target_wh: tuple[int, int] = (2560, 1440),
        missing: str = "model",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Upscaler needed")
        self.choice: str = "cancel"

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.addStrut(392)   # width floor 440px
        # the layout sets the minimum, so buttons are never squeezed below their text (any theme / DPI)
        root.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        root.setSpacing(10)

        hdr = QLabel("Upscaler needed", self)
        hdr.setObjectName("title")
        hdr.setWordWrap(True)
        root.addWidget(hdr)

        if missing == "ffmpeg":
            body_txt = "This is a video wallpaper. Upscaling video needs the FFmpeg download in Settings > Upscaler."
        elif missing == "gpu":
            body_txt = "AI upscaling needs a graphics card, and none was found on this PC."
        elif missing == "no_model":
            body_txt = "AI upscaling is on, but no model is downloaded yet."
        else:
            body_txt = (
                f"This wallpaper is {scene_wh[0]} x {scene_wh[1]}. "
                f"Making it {target_wh[0]} x {target_wh[1]} needs the AI upscaler, which is not set up yet."
            )

        body = QLabel(body_txt, self)
        body.setObjectName("secondary")
        body.setWordWrap(True)
        root.addWidget(body)
        root.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self.cancel_btn = QPushButton("Cancel", self)
        self.cancel_btn.setProperty("variant", "tertiary")
        self.cancel_btn.clicked.connect(self._on_cancel)
        btn_row.addWidget(self.cancel_btn)

        self.keep_btn = QPushButton("Keep original size", self)
        self.keep_btn.setProperty("variant", "secondary")
        self.keep_btn.clicked.connect(self._on_original)
        btn_row.addWidget(self.keep_btn)

        if missing != "gpu":
            self.upscale_btn = QPushButton("Open Upscaler settings", self)
            self.upscale_btn.setProperty("variant", "primary")
            self.upscale_btn.setDefault(True)
            self.upscale_btn.clicked.connect(self._on_upscale)
            btn_row.addWidget(self.upscale_btn)
        else:
            self.upscale_btn = None
            self.keep_btn.setProperty("variant", "primary")
            self.keep_btn.setDefault(True)

        root.addLayout(btn_row)

    def _on_upscale(self) -> None:
        self.choice = "upscale"
        _log("Upscaler needed: you chose Settings")
        self.accept()

    def _on_original(self) -> None:
        self.choice = "original"
        _log("Upscaler needed: you chose Keep original size")
        self.accept()

    def _on_cancel(self) -> None:
        self.choice = "cancel"
        _log("Upscaler needed: you chose Cancel")
        self.reject()
