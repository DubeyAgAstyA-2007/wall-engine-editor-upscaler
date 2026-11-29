"""Custom AI model installation guide dialog."""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QLayout,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

GUIDE_TEXT = (
    "Wall Engine Editor & Upscaler uses the Real-ESRGAN NCNN Vulkan engine. "
    "Follow these requirements to import any custom model:\n\n"
    "• File Requirements:\n"
    "  - You must have a matching pair of two files with the exact same base name:\n"
    "      - [model_name].param  (network structure definition)\n"
    "      - [model_name].bin    (trained model weights)\n"
    "  - Example:\n"
    "      my_model.param\n"
    "      my_model.bin\n\n"
    "• Compatible Sources:\n"
    "  - OpenModelDB (openmodeldb.info) — filter by \"NCNN\" / \"Real-ESRGAN\" architecture.\n"
    "  - Upscayl Model Hub — download any official NCNN model pair.\n"
    "  - Hugging Face — search for \"realesrgan-ncnn-vulkan\" or \"ncnn models\".\n\n"
    "• Import Steps:\n"
    "  1. Keep both the .param and .bin files in the same directory.\n"
    "  2. Click \"Select Model Folder\" below and choose that folder (or select the .param file).\n"
    "  3. The app will automatically detect the pair, determine the scale factor (2x / 3x / 4x), "
    "and register it in your Upscaler models list immediately."
)


class CustomModelGuideDialog(QDialog):
    """Information dialog explaining how to import custom NCNN upscaler models.

    exec() returns QDialog.Accepted if user clicks Select Model Folder..., else QDialog.Rejected.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Import Custom AI Model")

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.addStrut(440)   # width floor 480px
        # the layout sets the minimum, so buttons are never squeezed below their text (any theme / DPI)
        root.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        root.setSpacing(12)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        body = QWidget(scroll)
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 8, 0)
        body_layout.setSpacing(8)

        title = QLabel("Custom AI Model Installation Guide", body)
        title.setObjectName("title")
        title.setWordWrap(True)
        body_layout.addWidget(title)

        guide = QLabel(GUIDE_TEXT, body)
        guide.setObjectName("caption")
        guide.setWordWrap(True)
        body_layout.addWidget(guide)
        body_layout.addStretch(1)

        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.cancel_btn = QPushButton("Cancel", self)
        self.cancel_btn.setProperty("variant", "secondary")
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.cancel_btn)

        btn_row.addStretch(1)

        self.select_btn = QPushButton("Select Model Folder...", self)
        self.select_btn.setProperty("variant", "primary")
        self.select_btn.clicked.connect(self.accept)
        btn_row.addWidget(self.select_btn)
        root.addLayout(btn_row)
