"""models.json catalogue, model removal, background-follows-cards and wrapping presets. No network, no downloads."""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

QT_ROOT = Path(__file__).resolve().parent.parent / "app"
TMP = Path(tempfile.mkdtemp(prefix="weq_catalogue_test_"))
os.environ.update({
    "QT_QPA_PLATFORM": "offscreen", "WE_SETTINGS_PATH": str(TMP / "settings.json"), "APPDATA": str(TMP / "appdata"),
    "WE_OUT_ROOT": str(TMP / "out"), "PYTHONDONTWRITEBYTECODE": "1",
})
sys.path.insert(0, str(QT_ROOT))
sys.path.insert(0, str(QT_ROOT.parent / "core"))

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

import we_settings  # noqa: E402
import we_theme  # noqa: E402
import we_upscale  # noqa: E402
from weq import theme  # noqa: E402

app = QApplication.instance() or QApplication([])
theme.init(app)


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.saved = copy.deepcopy(we_upscale.CATALOG)
        self.saved_url = we_upscale.REMOTE_CATALOGUE_URL
        self.saved_urls = dict(we_upscale.COMMUNITY_URLS)

    def tearDown(self):
        we_upscale.CATALOG[:] = self.saved
        we_upscale.REMOTE_CATALOGUE_URL = self.saved_url
        we_upscale.COMMUNITY_URLS.clear()
        we_upscale.COMMUNITY_URLS.update(self.saved_urls)

    def test_shipped_models_json_matches_built_in(self):
        shipped = json.loads((QT_ROOT.parents[1] / "models.json").read_text(encoding="utf-8"))
        self.assertEqual(shipped["catalog"], we_upscale.catalogue_manifest()["catalog"])
        self.assertTrue(we_upscale.apply_manifest(shipped))
        self.assertEqual([c["id"] for c in we_upscale.CATALOG], [c["id"] for c in self.saved])

    def test_edited_name_and_link_are_used(self):
        m = we_upscale.catalogue_manifest()
        m["catalog"][0]["label"] = "Renamed on GitHub"
        m["urls"]["upscayl"] = "https://example.org/models/{filename}"
        self.assertTrue(we_upscale.apply_manifest(m))
        self.assertEqual(we_upscale.CATALOG[0]["label"], "Renamed on GitHub")
        self.assertEqual(we_upscale.COMMUNITY_URLS["upscayl"], "https://example.org/models/{filename}")

    def test_unsafe_entries_are_ignored(self):
        bad = we_upscale.catalogue_manifest()
        bad["catalog"] = [
            dict(self.saved[3], files=["../../evil.bin"]),
            dict(self.saved[3], files=[["x.onnx", "http://plain-http.example/x"]]),
            {"id": "missing-keys"},
        ]
        self.assertFalse(we_upscale.apply_manifest(bad))
        self.assertEqual(we_upscale.CATALOG, self.saved)
        self.assertFalse(we_upscale.apply_manifest("not a dict"))

    def test_offline_falls_back(self):
        we_upscale.REMOTE_CATALOGUE_URL = "https://127.0.0.1:9/models.json"
        cache = we_upscale.root() / "models_cache.json"
        cache.unlink(missing_ok=True)
        self.assertEqual(we_upscale.sync_remote_catalogue(timeout=1), "built-in")
        m = we_upscale.catalogue_manifest()
        m["catalog"][0]["label"] = "From cache"
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(m), encoding="utf-8")
        self.assertEqual(we_upscale.sync_remote_catalogue(timeout=1), "cache")
        self.assertEqual(we_upscale.CATALOG[0]["label"], "From cache")
        cache.unlink()


class RemoveModelTests(unittest.TestCase):
    def test_remove_deletes_every_file_kind(self):
        mdir = we_upscale.models_dir()
        mdir.mkdir(parents=True, exist_ok=True)
        for mid in ("lama-fp32", "upscayl-lite-4x", "realesr-animevideov3"):
            cat = next(c for c in we_upscale.CATALOG if c["id"] == mid)
            names = [f[0] if isinstance(f, (list, tuple)) else f for f in cat["files"]]
            for n in names:
                (mdir / n).write_bytes(b"x")
            (mdir / f"{names[0]}.part").write_bytes(b"x")
            self.assertEqual(we_upscale.model_state(mid), "downloaded")
            we_settings.set("upscaleImageModel", mid)
            we_upscale.remove_model(mid)
            self.assertEqual(we_upscale.model_state(mid), "not_downloaded", mid)
            self.assertEqual([p.name for p in mdir.iterdir()], [], mid)
            self.assertEqual(we_settings.get("upscaleImageModel"), "")


    def test_delete_all_includes_ultrawide_fill(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QMessageBox
        from weq.settings_window import SettingsWindow
        mdir = we_upscale.models_dir()
        mdir.mkdir(parents=True, exist_ok=True)
        for n in ("lama_fp32.onnx", "upscayl-lite-4x.param", "upscayl-lite-4x.bin"):
            (mdir / n).write_bytes(b"x")
        w = SettingsWindow()
        u = w.upscaler_tab
        u.refresh_models()
        self.assertTrue(u.del_all_btn.isEnabled())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            u._delete_all_models()
        self.assertEqual([p.name for p in mdir.iterdir()], [])
        self.assertFalse(u.del_all_btn.isEnabled())
        w.close()

    def test_migrate_replaced_models(self):
        mdir = we_upscale.models_dir()
        mdir.mkdir(parents=True, exist_ok=True)
        old_bin = mdir / "ultramix-balanced-4x.bin"
        old_bin.write_bytes(b"x")
        we_settings.set("upscaleImageModel", "ultramix-balanced-4x")
        we_upscale.migrate_replaced_models()
        self.assertEqual(we_settings.get("upscaleImageModel"), "nomos8ksc-4x")
        self.assertFalse(old_bin.exists())
        ids = [c["id"] for c in we_upscale.CATALOG]
        self.assertNotIn("ultramix-balanced-4x", ids)
        self.assertIn("nomos8ksc-4x", ids)


class BackgroundTests(unittest.TestCase):
    def test_cards_follow_background_and_reset(self):
        from weq.settings_window import SettingsWindow
        d = copy.deepcopy(we_theme.DEFAULT_THEME)
        d.update(copy.deepcopy(we_theme.PRESETS["nord"]))
        theme.apply(d)
        w = SettingsWindow()
        a = w.appearance_tab
        a.bg_grid.swatches()[0].clicked.emit()
        bg = a.bg_grid.swatches()[0].hex().lower()
        t = theme.tokens()
        self.assertEqual(t.colors["background"].lower(), bg)
        for role in ("surface", "card", "surfaceVariant"):
            self.assertNotEqual(t.colors[role].lower(), "#3b4252", role)  # nord grey is gone
            self.assertLess(we_theme.contrast(t.colors[role], bg), 1.6, role)  # close to the picked background
        self.assertGreaterEqual(we_theme.contrast(t.text, t.card), 4.5)
        a.bg_row.reset_btn.click()
        roles = theme.theme_data()["roles"]
        for role in ("background", "surface", "card", "surfaceVariant"):
            self.assertNotIn(role, roles)
        w.close()


class PresetWrapTests(unittest.TestCase):
    def test_many_presets_wrap_without_overflow(self):
        p = {"res": "2560 x 1440", "w": "2560", "h": "1440", "size": "No limit", "mb": "30", "model": "", "shape": "cover", "gpu": "auto"}
        we_settings.set("defaultPresetsSeeded", True)   # keep the starter presets out of the count
        we_settings.set("presets", {n: dict(p) for n in ("1080p", "1440p", "ultrawide 1440p", "a very long preset name 4k", "phone")})
        from weq.main_window import MainWindow
        w = MainWindow()
        w.show()
        for width in (520, 850, 1270):
            w.resize(width, 800)
            for _ in range(6):
                app.processEvents()
            for c in w.findChildren(QWidget):
                if c.isVisible() and c.width() > 0 and c.window() is w:
                    self.assertLessEqual(c.mapTo(w, QPoint(c.width(), 0)).x(), w.width() + 2, (width, type(c).__name__, c.objectName()))
        self.assertEqual(len(w._preset_buttons), 6)
        w.close()


if __name__ == "__main__":
    unittest.main()
