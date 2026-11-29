"""Settings Appearance + Upscaler tabs: behaviour (no real downloads) and no horizontal overflow in all 4 themes."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

QT_ROOT = Path(__file__).resolve().parent.parent / "app"
TMP = Path(tempfile.mkdtemp(prefix="weq_settings_test_"))
os.environ.update({
    "QT_QPA_PLATFORM": "offscreen", "WE_SETTINGS_PATH": str(TMP / "settings.json"), "APPDATA": str(TMP / "appdata"),
    "WE_OUT_ROOT": str(TMP / "out"), "PYTHONDONTWRITEBYTECODE": "1",
})
sys.path.insert(0, str(QT_ROOT))
sys.path.insert(0, str(QT_ROOT.parent / "core"))

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

import we_settings  # noqa: E402
import we_theme  # noqa: E402
import we_upscale  # noqa: E402
from weq import theme  # noqa: E402

app = QApplication.instance() or QApplication([])
theme.init(app)
from weq.settings_window import SettingsWindow  # noqa: E402


def pump(ms=0):
    end = time.time() + ms / 1000
    app.processEvents()
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def set_theme(style="CYBERPUNK", mode="DARK"):
    d = dict(we_theme.DEFAULT_THEME)
    d.update(style=style, mode=mode)
    theme.apply(d)


class AppearanceTests(unittest.TestCase):
    def setUp(self):
        set_theme()
        self.w = SettingsWindow()
        self.w.show()
        self.a = self.w.appearance_tab
        pump()

    def tearDown(self):
        self.w.close()

    def test_one_ui_presets_are_named(self):
        labels = {t._pid: t._name for t in self.a._preset_tiles}
        for pid, pdata in we_theme.PRESETS.items():
            style = "One UI" if pdata["style"] == "ONE_UI" else "Cyberpunk"
            self.assertTrue(labels[pid].lower().startswith(style.lower()), labels[pid])

    def test_swatches_are_colours_not_names(self):
        for grid in (self.a.bg_grid, self.a.acc_grid, self.a.alt_grid):
            self.assertEqual(len(grid.swatches()), 9)
        self.assertEqual(len(self.a.acc_grid.swatches()), len(we_theme.ACCENTS))

    def test_three_blocks_are_independent(self):
        before = theme.tokens().accent
        self.a.alt_grid.swatches()[3].clicked.emit()          # secondary only
        t = theme.tokens()
        self.assertEqual(t.accent, before)
        self.assertEqual(theme.theme_data()["roles"]["accentAlt"].lower(), t.accentAlt.lower())
        self.a.bg_grid.swatches()[2].clicked.emit()           # background only
        self.assertEqual(theme.tokens().colors["background"].lower(), self.a.bg_grid.swatches()[2].hex().lower())
        self.assertEqual(theme.tokens().accent, before)
        self.a.acc_grid.swatches()[4].clicked.emit()          # primary only
        self.assertEqual(theme.tokens().accent.lower(), self.a.acc_grid.swatches()[4].hex().lower())
        self.assertEqual(theme.theme_data()["roles"]["background"].lower(), self.a.bg_grid.swatches()[2].hex().lower())

    def test_hex_apply_and_reset(self):
        self.a.alt_row.edit.setText("12ab34")
        self.a.alt_row.apply_btn.click()
        self.assertEqual(theme.theme_data()["roles"]["accentAlt"], "#12ab34")
        self.a.alt_row.reset_btn.click()
        self.assertNotIn("accentAlt", theme.theme_data()["roles"])
        self.a.alt_row.edit.setText("zzz")
        self.a.alt_row.apply_btn.click()                       # invalid: ignored
        self.assertNotIn("accentAlt", theme.theme_data()["roles"])

    def test_role_table_and_reset_all(self):
        n = sum(len(r) for _, r in __import__("weq.settings_appearance", fromlist=["x"]).ROLE_GROUPS)
        self.assertEqual(len(self.a._role_widgets), n)
        self.assertTrue(set(self.a._role_widgets) <= set(we_theme.ROLE_NAMES))
        self.a._set_role("text", "#102030")
        self.assertEqual(theme.tokens().colors["text"], "#102030")
        self.a.reset_roles_btn.click()
        self.assertEqual(theme.theme_data()["roles"], {})

    def test_toggles_and_sliders_use_theme_keys(self):
        self.a.oled_cb.setChecked(True)
        self.assertTrue(theme.theme_data()["oled"])
        def settle(key, want):  # live slider values land on a timer; a busy machine needs more than one tick
            end = time.time() + 1.0
            while theme.theme_data().get(key) != want and time.time() < end:
                pump(20)
            return theme.theme_data().get(key)

        self.a._sliders["glow"][0].setValue(33, emit=True)
        self.assertEqual(settle("glow", 33), 33)
        self.a._sliders["cornerFactor"][0].setValue(1.5, emit=True)
        self.assertAlmostEqual(settle("cornerFactor", 1.5), 1.5)

    def test_style_combo_and_preset(self):
        self.a.style_cb.setCurrentIndex(self.a.style_cb.findData("ONE_UI"))
        self.assertEqual(theme.theme_data()["style"], "ONE_UI")
        self.a._apply_preset("cyberpunk_matrix")
        self.assertEqual(theme.theme_data()["presetId"], "cyberpunk_matrix")
        self.assertEqual(self.a.style_cb.currentData(), "CYBERPUNK")


class UpscalerTests(unittest.TestCase):
    def setUp(self):
        set_theme()
        we_settings.set("upscaleEnabled", False)
        self.w = SettingsWindow()
        self.w.show()
        self.w.select_tab("upscaler")
        self.u = self.w.upscaler_tab
        pump()

    def tearDown(self):
        self.w.close()

    def test_all_tk_cards_present(self):
        for attr in ("enable_cb", "puppet_cb", "dev_cb", "hw_tip_lbl", "add_custom_btn", "disk_lbl", "ff_box",
                     "status_btn", "test_btn", "review_btn", "_shape_group"):
            self.assertTrue(hasattr(self.u, attr), attr)
        self.assertEqual(list(self.u._filter_btns), ["All", "Light", "Heavy", "Downloaded"])
        self.assertEqual(self.u.cards_layout.count(), len(we_upscale.CATALOG))

    def test_filters(self):
        self.u._set_filter("Light")
        n = self.u.cards_layout.count()
        self.assertEqual(n, sum(1 for c in we_upscale.CATALOG if c["weight"] == "Light"))
        self.u._set_filter("Downloaded")
        self.assertEqual(self.u.cards_layout.count(), len(we_upscale.installed_models()) or 0)

    def test_settings_persist(self):
        self.u.puppet_cb.setChecked(True)
        self.assertTrue(we_settings.get("upscalePuppetsBeta"))
        self.u.enable_cb.setEnabled(True)
        self.u.enable_cb.setChecked(True)
        self.assertTrue(we_settings.get("upscaleEnabled"))
        list(self.u._shape_group.buttons())[1].setChecked(True)
        self.assertEqual(we_settings.get("upscaleShapeMode"), "letterbox")

    def test_download_flow_progress_done_and_cancel(self):
        calls = {}
        orig = we_upscale.install_model

        def fake(mid, on_progress=None, cancel=None):
            calls["mid"] = mid
            for i in range(1, 4):
                on_progress("Downloading", i, 4)
                if cancel is not None and cancel.is_set():
                    raise we_upscale.Cancelled("x")
                time.sleep(0.15)

        we_upscale.install_model = fake
        try:
            mid = we_upscale.CATALOG[0]["id"]
            self.u._start_model_download(mid)
            self.assertEqual(self.u.active_id, mid)
            pump(150)
            self.assertIn(mid, self.u._dl_last)
            self.u._cancel_download(mid)
            pump(800)
            self.assertIsNone(self.u.active_id)
            self.assertNotEqual(self.u._dl_state.get(mid), "error")
            self.u._start_model_download(mid)
            pump(900)
            self.assertIsNone(self.u.active_id)
            self.assertEqual(self.u._dl_state.get(mid), "done")
            self.assertEqual(calls["mid"], mid)
        finally:
            we_upscale.install_model = orig

    def test_cancel_with_late_progress_clears_indicator(self):
        orig = we_upscale.install_model

        def fake(mid, on_progress=None, cancel=None):
            on_progress("Downloading", 1, 4)
            while cancel is not None and not cancel.is_set():
                time.sleep(0.02)
            raise we_upscale.Cancelled("cancelled")

        we_upscale.install_model = fake
        try:
            mid = we_upscale.CATALOG[0]["id"]
            self.u._start_model_download(mid)
            pump(80)
            self.u._cancel_download(mid)
            # Simulate a queued progress signal arriving after Cancel before Cancelled finishes
            self.u._on_progress(mid, 0.5, "Downloading")
            pump(200)
            self.assertIsNone(self.u.active_id)
            self.assertNotIn(mid, self.u._dl_state)
            bar, st = self.u._bars[mid]
            self.assertFalse(bar.isVisible())
            self.assertEqual(st.text(), "")
        finally:
            we_upscale.install_model = orig

    def test_remove_model_and_lama_on_disk(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QMessageBox

        mdir = we_upscale.models_dir()
        mdir.mkdir(parents=True, exist_ok=True)
        (mdir / "lama_fp32.onnx").write_bytes(b"fake-onnx")
        (mdir / "realesrgan-x4plus.param").write_bytes(b"p")
        (mdir / "realesrgan-x4plus.bin").write_bytes(b"b")
        self.assertEqual(we_upscale.model_state("lama-fp32"), "downloaded")
        self.assertEqual(we_upscale.model_state("realesrgan-x4plus"), "downloaded")

        self.u.refresh_models()
        self.assertTrue(self.u.del_all_btn.isEnabled())

        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.u._remove_model("lama-fp32")
            self.u._remove_model("realesrgan-x4plus")

        self.assertEqual(we_upscale.model_state("lama-fp32"), "not_downloaded")
        self.assertEqual(we_upscale.model_state("realesrgan-x4plus"), "not_downloaded")
        self.assertFalse((mdir / "lama_fp32.onnx").exists())
        self.assertFalse((mdir / "realesrgan-x4plus.param").exists())
        self.assertFalse(self.u.del_all_btn.isEnabled())

    def test_failed_download_reports_error(self):
        orig = we_upscale.install_model

        def boom(mid, on_progress=None, cancel=None):
            raise RuntimeError("no network")

        we_upscale.install_model = boom
        try:
            mid = we_upscale.CATALOG[1]["id"]
            self.u._start_model_download(mid)
            pump(400)
            self.assertEqual(self.u._dl_state.get(mid), "error")
            self.assertIsNone(self.u.active_id)
        finally:
            we_upscale.install_model = orig

    def test_test_button_without_engine(self):
        if we_upscale.engine_ready():
            self.skipTest("engine installed")
        self.u._run_test()
        self.assertEqual(self.u.test_lbl.text(), "Engine not installed")

    def test_delete_all_models(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QMessageBox

        fake_models = [{"id": "m1", "label": "Model 1"}, {"id": "m2", "label": "Model 2"}]
        removed = []

        def fake_installed():
            return list(fake_models)

        def fake_remove(mid):
            removed.append(mid)
            fake_models[:] = [m for m in fake_models if m["id"] != mid]

        with patch.object(we_upscale, "installed_models", side_effect=fake_installed), \
             patch.object(we_upscale, "remove_model", side_effect=fake_remove), \
             patch.object(we_upscale, "disk_usage_mb", return_value=120.0):
            we_settings.set("upscaleImageModel", "m1")
            we_settings.set("upscaleVideoModel", "m2")
            self.u.refresh_models()
            self.assertTrue(self.u.del_all_btn.isEnabled())

            # Answer No -> keeps everything
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
                self.u._delete_all_models()
            self.assertEqual(removed, [])
            self.assertEqual(len(fake_models), 2)
            self.assertEqual(we_settings.get("upscaleImageModel", ""), "m1")

            # Answer Yes -> removes all and clears in-use picks
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                self.u._delete_all_models()
            self.assertEqual(removed, ["m1", "m2"])
            self.assertEqual(fake_models, [])
            self.assertEqual(we_settings.get("upscaleImageModel", ""), "")
            self.assertEqual(we_settings.get("upscaleVideoModel", ""), "")
            self.assertFalse(self.u.del_all_btn.isEnabled())


class NoOverflowTests(unittest.TestCase):
    def test_no_horizontal_overflow_all_themes(self):
        bad = []
        shots = QT_ROOT / "shots"
        shots.mkdir(parents=True, exist_ok=True)
        for style, mode in (("CYBERPUNK", "DARK"), ("CYBERPUNK", "LIGHT"), ("ONE_UI", "DARK"), ("ONE_UI", "LIGHT")):
            set_theme(style, mode)
            w = SettingsWindow()
            w.show()
            w.appearance_tab._toggle_roles()
            for tab in ("appearance", "locations", "upscaler"):
                w.select_tab(tab)
                for width in (540, 700, 1100):
                    w.resize(width, 700)
                    pump(30)
                    sa = w.tabs.currentWidget()
                    inner = sa.widget()
                    vw = sa.viewport().width()
                    self.assertFalse(sa.horizontalScrollBar().isVisible(), (style, mode, tab, width))
                    for c in inner.findChildren(QWidget):
                        if c.isVisible() and c.mapTo(inner, c.rect().topRight()).x() > vw + 1:
                            bad.append((style, mode, tab, width, type(c).__name__, c.objectName()))
                    if style == "CYBERPUNK" and mode == "DARK" and width == 540 and tab in ("locations", "upscaler"):
                        w.grab().save(str(shots / f"plan_{tab}_540.png"))
            w.close()
        self.assertEqual(bad[:5], [])


if __name__ == "__main__":
    unittest.main()
