"""FolderHowTo drop-down: starts closed, opens and closes on click, step pictures exist."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "app"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

from PySide6.QtWidgets import QApplication

from weq.widgets.howto import STEPS, FolderHowTo, _image_dir

app = QApplication.instance() or QApplication([])


class HowToTests(unittest.TestCase):
    def test_pictures_exist_for_every_step(self):
        for i in range(1, len(STEPS) + 1):
            self.assertTrue((_image_dir() / f"step{i}.png").is_file(), f"step{i}.png missing")

    def test_toggle(self):
        w = FolderHowTo()
        w.show()
        self.assertFalse(w.scroll.isVisible())
        w.toggle.click()
        self.assertTrue(w.scroll.isVisible())
        w.toggle.click()
        self.assertFalse(w.scroll.isVisible())


if __name__ == "__main__":
    unittest.main(verbosity=1)
