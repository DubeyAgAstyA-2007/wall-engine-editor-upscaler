"""Safety checks of workers.delete_original (port of Tk _delete_original). Uses only a temp folder."""
import json
import pathlib
import tempfile
import unittest
from unittest import mock

import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))
import weq  # noqa: E402,F401  (adds the backend folder to sys.path)
import we_convert
from weq.workers import delete_original


class DeleteOriginalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.ws = self.tmp / "workshop" / "content" / "431960"
        self.src = self.ws / "123456"
        self.src.mkdir(parents=True)
        (self.src / "scene.pkg").write_bytes(b"x")
        self.out = self.tmp / "projects" / "Thing (editable)"
        self.out.mkdir(parents=True)
        (self.out / "project.json").write_text(json.dumps({"title": "Thing"}), encoding="utf-8")
        (self.out / "scene.json").write_text("{}", encoding="utf-8")
        self.logs = []
        self.patch = mock.patch.object(we_convert, "get_workshop_dir", return_value=self.ws)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()

    def test_deletes_when_output_complete(self):
        self.assertTrue(delete_original(self.src, self.out, self.logs.append))
        self.assertFalse(self.src.exists())

    def test_keeps_when_tex_left(self):
        (self.out / "a.tex").write_bytes(b"x")
        self.assertFalse(delete_original(self.src, self.out, self.logs.append))
        self.assertTrue(self.src.exists())

    def test_keeps_when_project_json_bad(self):
        (self.out / "project.json").write_text("{bad", encoding="utf-8")
        self.assertFalse(delete_original(self.src, self.out, self.logs.append))
        self.assertTrue(self.src.exists())

    def test_keeps_outside_workshop_or_non_numeric(self):
        other = self.ws / "notanid"
        other.mkdir()
        self.assertFalse(delete_original(other, self.out, self.logs.append))
        self.assertTrue(other.exists())
        outside = self.tmp / "999"
        outside.mkdir()
        self.assertFalse(delete_original(outside, self.out, self.logs.append))
        self.assertTrue(outside.exists())


if __name__ == "__main__":
    unittest.main()
