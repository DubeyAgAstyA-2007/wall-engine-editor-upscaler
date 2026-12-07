"""QTest suite + 520/900/1250px layout/screenshot verification for jobs 5-10."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

QT_ROOT = Path(__file__).resolve().parent.parent / "app"
TMP_DIR = QT_ROOT / "tmp"
TMP_DIR.mkdir(parents=True, exist_ok=True)
SHOTS_DIR = QT_ROOT / "shots" / "screens"
SHOTS_DIR.mkdir(parents=True, exist_ok=True)

os.environ["WE_OUT_ROOT"] = str(TMP_DIR / "out")
os.environ["WE_SETTINGS_PATH"] = str(TMP_DIR / "settings.json")
os.environ["WE_NO_AUTOSCAN"] = "1"
os.environ["WE_SKIP_FIRST_RUN"] = "1"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

if str(QT_ROOT) not in sys.path:
    sys.path.insert(0, str(QT_ROOT))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

import weq.theme
import we_theme
from weq import effects
from weq.library import LibraryWindow
from weq.main_window import MainWindow
from weq.preview import PreviewWindow
from weq.settings_window import SettingsWindow

APP = QApplication.instance() or QApplication(sys.argv)
weq.theme.apply(we_theme.load_theme())


def _measure_and_capture(win: QWidget, name: str) -> None:
    for w in (520, 900, 1250):
        win.resize(w, 700)
        win.show()
        APP.processEvents()
        APP.processEvents()

        # Check no visible button text is cut off and no widget overflows right edge
        for btn in win.findChildren(QPushButton):
            if btn.isVisible() and btn.width() > 0:
                assert btn.sizeHint().width() <= btn.width() + 2, (
                    f"[{name} @ {w}px] Button '{btn.text()}' cut off: hint={btn.sizeHint().width()}, w={btn.width()}"
                )
        for child in win.findChildren(QWidget):
            if child.isVisible() and child.width() > 0 and child.window() is win:
                if child.objectName() == "BackgroundLayer":
                    continue
                right_x = child.mapTo(win, QPoint(child.width(), 0)).x()
                assert right_x <= win.width() + 2, (
                    f"[{name} @ {w}px] Widget {type(child).__name__} overflows right edge: {right_x} > {win.width()}"
                )

        win.grab().save(str(SHOTS_DIR / f"{name}_{w}.png"))


class TestScreens(unittest.TestCase):
    def test_effects(self) -> None:
        lbl = QLabel("CYBER")
        lbl.show()
        effects.rise_in([lbl])
        effects.pop_in(lbl)
        effects.count_to(lbl, 0, 100)
        effects.decode_text(lbl, "READY")
        effects.flash(lbl)
        effects.shake(lbl)
        effects.breathe(lbl, True)
        effects.breathe(lbl, False)
        APP.processEvents()
        lbl.close()

    def test_main_window(self) -> None:
        sample_wp = TMP_DIR / "sample_wp"
        sample_wp.mkdir(exist_ok=True)
        win = MainWindow()
        win.queue_model.add_paths([str(sample_wp)])
        _measure_and_capture(win, "home")

        QTest.mouseClick(win.log_toggle_btn, Qt.MouseButton.LeftButton)
        self.assertTrue(win.log_panel.isVisible())
        QTest.mouseClick(win.log_toggle_btn, Qt.MouseButton.LeftButton)
        self.assertFalse(win.log_panel.isVisible())

        QTest.mouseClick(win.clear_btn, Qt.MouseButton.LeftButton)
        self.assertEqual(win.queue_model.rowCount(), 0)
        win.close()

    def test_settings_window(self) -> None:
        win = SettingsWindow()
        for idx, tab_name in enumerate(("appearance", "animations", "locations", "upscaler", "presets")):
            win.select_tab(tab_name)
            _measure_and_capture(win, f"settings_{tab_name}")
            self.assertEqual(win.tabs.currentIndex(), idx)
        win.close()

    def test_library_window(self) -> None:
        win = LibraryWindow(auto_scan=False)
        win._on_batch(
            [
                {"wid": "101", "title": "Neon City", "type": "scene", "path": str(TMP_DIR), "subscribed": 200, "is_convertible": True},
                {"wid": "102", "title": "Rain Loop", "type": "video", "path": str(TMP_DIR), "subscribed": 100, "is_convertible": True},
            ]
        )
        win._on_scan_finished()
        _measure_and_capture(win, "library")
        QTest.mouseClick(win.select_all_btn, Qt.MouseButton.LeftButton)
        self.assertEqual(win.count_lbl.text(), "2 selected")
        QTest.mouseClick(win.select_none_btn, Qt.MouseButton.LeftButton)
        self.assertEqual(win.count_lbl.text(), "0 selected")
        win.close()

    def test_preview_window(self) -> None:
        win_scene = PreviewWindow(item={"title": "Neon City", "type": "scene"})
        _measure_and_capture(win_scene, "preview_scene")
        QTest.mouseClick(win_scene.zoom_btn, Qt.MouseButton.LeftButton)
        self.assertEqual(win_scene.zoom_btn.text(), "Zoom: 1:1")
        win_scene.close()

        win_vid = PreviewWindow(item={"title": "Rain Loop", "type": "video", "path": str(TMP_DIR)})
        _measure_and_capture(win_vid, "preview_nonscene")
        win_vid.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
