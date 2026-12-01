"""QTest suite for weq.dialogs.*."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "app"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TMP_DIR = ROOT / "tmp"
_TMP_DIR.mkdir(parents=True, exist_ok=True)
os.environ["WE_OUT_ROOT"] = str(_TMP_DIR / "out")
os.environ["WE_SETTINGS_PATH"] = str(_TMP_DIR / "settings.json")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QWidget

from weq.dialogs import (
    ConfirmDownloadDialog,
    CustomModelGuideDialog,
    DeleteWarningDialog,
    FileInUseDialog,
    FirstRunDialog,
    UpscaleFailuresWindow,
    UpscalerNeededDialog,
    VideoUpscaleDialog,
)

APP = QApplication.instance() or QApplication(sys.argv)


def _assert_buttons_fit(widget: QWidget) -> None:
    APP.processEvents()
    for btn in widget.findChildren(QPushButton):
        if btn.isVisible():
            assert btn.sizeHint().width() <= btn.width() + 2, (
                f"Button '{btn.text()}' cut off: sizeHint={btn.sizeHint().width()}, width={btn.width()}"
            )


class TestDialogs(unittest.TestCase):
    def test_first_run_dialog(self) -> None:
        not_we = _TMP_DIR / "not_we"
        not_we.mkdir(exist_ok=True)
        bad = FirstRunDialog(current_we_path=str(not_we), show_tutorial=False)   # not a wallpaper app folder
        self.assertFalse(bad.save_btn.isEnabled())
        bad.close()

        fake_we = _TMP_DIR / "steamapps" / "common" / "wallpaper_engine"
        fake_we.mkdir(parents=True, exist_ok=True)
        (fake_we / "wallpaper64.exe").write_bytes(b"")
        (_TMP_DIR / "steamapps" / "workshop" / "content" / "431960").mkdir(parents=True, exist_ok=True)

        dlg = FirstRunDialog(current_we_path=str(fake_we), show_tutorial=False)
        dlg.show()
        _assert_buttons_fit(dlg)
        QTimer.singleShot(20, lambda: QTest.mouseClick(dlg.save_btn, Qt.MouseButton.LeftButton))
        res = dlg.exec()
        self.assertEqual(res, QDialog.DialogCode.Accepted)
        self.assertEqual(dlg.chosen_path, str(fake_we))
        dlg.close()

        dlg2 = FirstRunDialog(current_we_path=str(fake_we), show_tutorial=False)
        dlg2.show()
        QTimer.singleShot(20, lambda: QTest.mouseClick(dlg2.quit_btn, Qt.MouseButton.LeftButton))
        res2 = dlg2.exec()
        self.assertEqual(res2, QDialog.DialogCode.Rejected)
        dlg2.close()

    def test_custom_model_guide_dialog(self) -> None:
        dlg = CustomModelGuideDialog()
        dlg.show()
        _assert_buttons_fit(dlg)
        QTimer.singleShot(20, lambda: QTest.mouseClick(dlg.cancel_btn, Qt.MouseButton.LeftButton))
        res = dlg.exec()
        self.assertEqual(res, QDialog.DialogCode.Rejected)
        dlg.close()

    def test_delete_warning_dialog(self) -> None:
        dlg = DeleteWarningDialog(titles=["Wallpaper A", "Wallpaper B"])
        dlg.show()
        _assert_buttons_fit(dlg)
        QTimer.singleShot(20, lambda: QTest.mouseClick(dlg.keep_btn, Qt.MouseButton.LeftButton))
        self.assertEqual(dlg.exec(), QDialog.DialogCode.Rejected)
        dlg.close()

        dlg2 = DeleteWarningDialog(titles=["Wallpaper A"])
        dlg2.show()
        QTimer.singleShot(20, lambda: QTest.mouseClick(dlg2.delete_btn, Qt.MouseButton.LeftButton))
        self.assertEqual(dlg2.exec(), QDialog.DialogCode.Accepted)
        dlg2.close()

    def test_upscaler_needed_dialog(self) -> None:
        for btn_attr, expected in (
            ("upscale_btn", "upscale"),
            ("keep_btn", "original"),
            ("cancel_btn", "cancel"),
        ):
            dlg = UpscalerNeededDialog(scene_wh=(1920, 1080), target_wh=(2560, 1440))
            dlg.show()
            _assert_buttons_fit(dlg)
            btn = getattr(dlg, btn_attr)
            QTimer.singleShot(20, lambda b=btn: QTest.mouseClick(b, Qt.MouseButton.LeftButton))
            dlg.exec()
            self.assertEqual(dlg.choice, expected)
            dlg.close()

    def test_file_in_use_dialog(self) -> None:
        for btn_attr, expected in (
            ("retry_btn", "retry"),
            ("stop_retry_btn", "stop_retry"),
            ("cancel_btn", "cancel"),
        ):
            dlg = FileInUseDialog(path="C:/tmp/scene.pkg")
            dlg.show()
            _assert_buttons_fit(dlg)
            btn = getattr(dlg, btn_attr)
            QTimer.singleShot(20, lambda b=btn: QTest.mouseClick(b, Qt.MouseButton.LeftButton))
            dlg.exec()
            self.assertEqual(dlg.choice, expected)
            dlg.close()

    def test_video_upscale_dialog(self) -> None:
        info = {"name": "CyberCity.mp4", "from": (1920, 1080), "to": (2560, 1440), "seconds": 25,
                "frames": 750, "est_minutes": 1, "temp_gb": 2}
        dlg = VideoUpscaleDialog(info=info, is_queue=True)
        dlg.show()
        _assert_buttons_fit(dlg)
        QTimer.singleShot(20, lambda: QTest.mouseClick(dlg.upscale_btn, Qt.MouseButton.LeftButton))
        self.assertEqual(dlg.exec(), QDialog.DialogCode.Accepted)
        dlg.close()

        dlg2 = VideoUpscaleDialog(info=info)
        dlg2.show()
        QTimer.singleShot(20, lambda: QTest.mouseClick(dlg2.skip_btn, Qt.MouseButton.LeftButton))
        self.assertEqual(dlg2.exec(), QDialog.DialogCode.Rejected)
        dlg2.close()

    def test_upscale_failures_window(self) -> None:
        failures = {
            str(_TMP_DIR): [
                {"name": "bg.tex", "error": "Out of memory"},
                {"name": "glow.tex", "error": "Timeout"},
            ]
        }
        win = UpscaleFailuresWindow(failures=failures)
        self.assertFalse(win.isModal())
        win.show()
        _assert_buttons_fit(win)
        self.assertEqual(len(win.open_folder_buttons), 1)
        QTest.mouseClick(win.close_btn, Qt.MouseButton.LeftButton)
        win.close()

    def test_confirm_download_dialog(self) -> None:
        dlg = ConfirmDownloadDialog(name="LaMa Inpainting", size_mb=208.0)
        dlg.show()
        _assert_buttons_fit(dlg)
        QTimer.singleShot(20, lambda: QTest.mouseClick(dlg.download_btn, Qt.MouseButton.LeftButton))
        self.assertEqual(dlg.exec(), QDialog.DialogCode.Accepted)
        dlg.close()

        dlg2 = ConfirmDownloadDialog(name="FFmpeg", size_mb=75.0)
        dlg2.show()
        QTimer.singleShot(20, lambda: QTest.mouseClick(dlg2.cancel_btn, Qt.MouseButton.LeftButton))
        self.assertEqual(dlg2.exec(), QDialog.DialogCode.Rejected)
        dlg2.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
