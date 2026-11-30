"""The old data folder is copied once to %APPDATA%\WallEngine and never overwrites a new one."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "app"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
os.environ.pop("WE_SETTINGS_PATH", None)

import weq


class MigrationTests(unittest.TestCase):
    def test_copy_once(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["APPDATA"] = d
            old = Path(d) / "WallpaperEditable"
            old.mkdir()
            (old / "settings.json").write_text("old")
            weq._migrate_old_data_folder()
            self.assertEqual((Path(d) / "WallEngine" / "settings.json").read_text(), "old")
            (Path(d) / "WallEngine" / "settings.json").write_text("new")
            weq._migrate_old_data_folder()
            self.assertEqual((Path(d) / "WallEngine" / "settings.json").read_text(), "new")


if __name__ == "__main__":
    unittest.main(verbosity=1)
