"""Application entry point for the PySide6 Wall Engine UI."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

import shiboken6
from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

import we_settings
import we_theme
import we_upscale
from weq import updater
from weq.dialogs import FirstRunDialog
from weq.log import log
from weq.main_window import MainWindow
from weq.settings_about import download_and_install
from weq.version import APP_VERSION
from weq.workers import run_in_pool


def _apply_initial_theme() -> None:
    try:
        import weq.theme  # type: ignore

        weq.theme.apply(we_theme.load_theme())
    except Exception:
        pass


def main(argv: Optional[list[str]] = None) -> int:
    app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    here = Path(getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent.parent)   # frozen: entry script sits one level off
    ico = next((c for c in (here / "app.ico", here.parent / "assets" / "app.ico") if c.exists()), None)
    if ico:
        app.setWindowIcon(QIcon(str(ico)))
    try:  # own taskbar group, so Windows shows our icon instead of python.exe's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("WallEngine.EditorUpscaler")
    except Exception:
        pass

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

    skip_updates = os.environ.get("WE_NO_UPDATE_CHECK") == "1"

    def _download_next_pending(queue: list[str]) -> None:
        if not queue or not shiboken6.isValid(win):
            return
        mid = queue[0]
        rest = queue[1:]

        def _one() -> str:
            we_upscale.download_model(mid)
            updater.clear_pending_models([mid])
            return mid

        def _ok(_mid: str) -> None:
            log(f"Downloaded installer-picked model: {mid}", source="Upscaler")
            if shiboken6.isValid(win):
                win._refresh_upscaler_controls()
            _download_next_pending(rest)

        def _err(exc: Exception) -> None:
            log(f"Pending model download failed ({mid}): {exc}", source="Upscaler", level="warn")
            _download_next_pending(rest)

        run_in_pool(_one, on_done=_ok, on_error=_err)

    def _catalogue_ready(source: str) -> None:
        log(f"Model list: {source}", source="Upscaler")
        win._refresh_upscaler_controls()
        if not skip_updates:
            _download_next_pending(updater.pending_models())

    def _on_update_checked(rel) -> None:
        if not rel or not updater.is_newer(rel.get("version", ""), APP_VERSION):
            return
        if not shiboken6.isValid(win):
            return
        ver = rel["version"]
        box = QMessageBox(
            QMessageBox.Icon.Question,
            "Update available",
            f"Wall Engine {ver} is available. Update now?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            win,
        )
        box.setModal(False)
        win._update_prompt = box

        def _on_prompt_done(res: int) -> None:
            win._update_prompt = None
            if res == int(QMessageBox.StandardButton.Yes):
                download_and_install(
                    win,
                    rel,
                    on_status=lambda text, _k="": win.status_lbl.setText(text)
                    if shiboken6.isValid(win) and hasattr(win, "status_lbl")
                    else None,
                )

        box.finished.connect(_on_prompt_done)
        box.show()

    def _start_update_check() -> None:
        if not shiboken6.isValid(win) or not we_settings.get("autoUpdate", True):
            return
        run_in_pool(updater.latest_release, on_done=_on_update_checked)

    if not skip_updates:
        QTimer.singleShot(3000, _start_update_check)

    # model names and download links come from models.json on GitHub; fetched off the UI thread
    we_upscale.migrate_replaced_models()
    run_in_pool(we_upscale.sync_remote_catalogue, on_done=_catalogue_ready)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
