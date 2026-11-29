"""QTest suite for weq.widgets.simple."""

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

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from weq.widgets.simple import (
    DropZone,
    GradientProgress,
    LogPanel,
    StatusDot,
    show_toast,
)

APP = QApplication.instance() or QApplication(sys.argv)


def _assert_buttons_fit(widget: QWidget) -> None:
    APP.processEvents()
    for btn in widget.findChildren(QPushButton):
        if btn.isVisible():
            assert btn.sizeHint().width() <= btn.width() + 2, (
                f"Button '{btn.text()}' cut off: sizeHint={btn.sizeHint().width()}, width={btn.width()}"
            )


class TestSimpleWidgets(unittest.TestCase):
    def test_status_dot(self) -> None:
        dot = StatusDot()
        dot.show()
        for st in ("idle", "busy", "ok", "error"):
            dot.set_state(st)
            self.assertEqual(dot.state(), st)
            APP.processEvents()
        dot.close()

    def test_gradient_progress(self) -> None:
        bar = GradientProgress()
        bar.resize(260, 12)
        bar.show()
        for val in (0, 42.5, 100):
            bar.set_value(val)
            self.assertEqual(bar.value(), float(val))
            APP.processEvents()
        bar.set_error(True)
        APP.processEvents()
        bar.close()

    def test_toast(self) -> None:
        parent = QWidget()
        parent.resize(400, 300)
        parent.show()
        APP.processEvents()
        toast = show_toast(parent, "Settings saved", kind="ok", ms=350)
        APP.processEvents()
        self.assertTrue(toast.isVisible())
        toast.close()
        parent.close()

    def test_drop_zone(self) -> None:
        dz = DropZone()
        dz.resize(420, 180)
        dz.show()
        APP.processEvents()
        _assert_buttons_fit(dz)

        browsed = []
        dz.browse_clicked.connect(lambda: browsed.append(True))
        QTest.mouseClick(dz.browse_btn, Qt.MouseButton.LeftButton)
        self.assertEqual(browsed, [True])

        dropped_paths = []
        dz.dropped.connect(dropped_paths.extend)
        sample_dir = _TMP_DIR / "wp_123"
        sample_dir.mkdir(exist_ok=True)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(sample_dir))])

        enter_ev = QDragEnterEvent(
            QPoint(20, 20),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        dz.dragEnterEvent(enter_ev)
        self.assertTrue(enter_ev.isAccepted())

        drop_ev = QDropEvent(
            QPointF(20, 20),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        dz.dropEvent(drop_ev)
        self.assertEqual([Path(p) for p in dropped_paths], [sample_dir])
        dz.close()

    def test_log_panel(self) -> None:
        lp = LogPanel()
        lp.resize(420, 160)
        lp.show()
        lp.append("Line 1")
        lp.append("Line 2")
        self.assertEqual(lp.lines(), ["Line 1", "Line 2"])
        lp.clear()
        self.assertEqual(lp.lines(), [])
        lp.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
