"""Preview pairing + friendly error text. Builds a tiny fake scene.pkg; no real wallpapers, no downloads."""

from __future__ import annotations

import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "app"
os.environ.update(QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1")
sys.path.insert(0, str(ROOT))
import weq  # noqa: F401  (puts core on sys.path)
from PIL import Image

from weq.preview import _original_image
from weq.workers import explain_error


def _pkg(path: Path, entries: dict[str, bytes]) -> None:
    def s(t: str) -> bytes:
        b = t.encode()
        return struct.pack("<I", len(b)) + b
    head, off = s("PKGV0001") + struct.pack("<I", len(entries)), 0
    body = b""
    for name, data in entries.items():
        head += s(name) + struct.pack("<II", off, len(data))
        off += len(data)
        body += data
    path.write_bytes(head + body)


class PreviewTests(unittest.TestCase):
    def test_original_skips_json_with_same_stem(self):
        d = Path(tempfile.mkdtemp())
        png = d / "x.png"
        Image.new("RGB", (8, 6), "red").save(png)
        _pkg(d / "scene.pkg", {"materials/a.json": b"{}", "materials/a.png": png.read_bytes()})
        im = _original_image(d, Path("materials/a.png"))
        self.assertEqual(im.size, (8, 6))

    def test_original_missing_returns_none(self):
        d = Path(tempfile.mkdtemp())
        _pkg(d / "scene.pkg", {"materials/a.json": b"{}"})
        self.assertIsNone(_original_image(d, Path("materials/zzz.png")))

    def test_error_text_names_the_reason(self):
        self.assertIn("refused access", explain_error(PermissionError(13, "d", "f.png")))
        self.assertIn("missing", explain_error(FileNotFoundError(2, "n", "scene.pkg")))
        self.assertIn("disk is full", explain_error(OSError(28, "No space")))
        self.assertIn("boom", explain_error(RuntimeError("boom")))


if __name__ == "__main__":
    unittest.main()
