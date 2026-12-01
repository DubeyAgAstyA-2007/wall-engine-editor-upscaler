"""Application entry point for the PySide6 Wall Engine UI."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDialog

import we_settings
import we_theme
import we_upscale
from weq.dialogs import FirstRunDialog
from weq.log import log
from weq.main_window import MainWindow
from weq.workers import run_in_pool


def _apply_initial_theme() -> None:
    try:
        import weq.theme  # type: ignore

        weq.theme.apply(we_theme.load_theme())
    except Exception:
        pass


def main(argv: Optional[list[str]] = None) -> int:
    app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    base = getattr(sys, "_MEIPASS", None)
    ico = Path(base) / "app.ico" if base else Path(__file__).resolve().parents[2] / "assets" / "app.ico"
    if ico.exists():
        app.setWindowIcon(QIcon(str(ico)))

    _apply_initial_theme()

    if os.environ.get("WE_SKIP_FIRST_RUN") != "1":
        settings = we_settings.load()
        we_dir = settings.get("weDir") or ""
        if not we_dir or not Path(we_dir).is_dir() or not settings.get("tutorialDone"):
            dlg = FirstRunDialog(current_we_path=we_dir)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return 0

    win = MainWindow()
    win.show()

    def _catalogue_ready(source: str) -> None:
        log(f"Model list: {source}", source="Upscaler")
        win._refresh_upscaler_controls()

    # model names and download links come from models.json on GitHub; fetched off the UI thread
    run_in_pool(we_upscale.sync_remote_catalogue, on_done=_catalogue_ready)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
