"""Third tab (resolution + size) and the reset rule when the user switches tabs."""
import os, sys, pathlib, tempfile
sys.dont_write_bytecode = True
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "core")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["WE_SETTINGS_PATH"] = str(pathlib.Path(tempfile.mkdtemp(prefix="we_both_")) / "s.json")
os.environ["WE_NO_AUTOSCAN"] = "1"
import weq  # noqa
from PySide6.QtWidgets import QApplication
app = QApplication([])
from weq.main_window import MainWindow
w = MainWindow(); w.show(); app.processEvents()

w.mode_res_btn.click(); w.res_cb.setCurrentText("1920 x 1080"); app.processEvents()
w.mode_size_btn.click(); app.processEvents()                       # leaving res: resolution goes back to none
assert w.res_cb.currentText() == "Original (no resize)", w.res_cb.currentText()
w.size_cb.setCurrentText("Custom..."); w.mb_edit.setText("500"); app.processEvents()
w.mode_res_btn.click(); app.processEvents()                        # leaving size: size goes back to none
assert w.size_cb.currentText() == "No limit" and w.mb_edit.text() == "", (w.size_cb.currentText(), w.mb_edit.text())

w.res_cb.setCurrentText("1920 x 1080")
w.mode_both_btn.click(); app.processEvents()                       # res -> both keeps the resolution
assert w._mode == "both" and w.res_cb.currentText() == "1920 x 1080"
assert w.res_cb.isVisible() and w.size_cb.isVisible() and w.upscale_box.isVisible() and w.tex_box.isVisible()
w.size_cb.setCurrentText("Custom..."); w.mb_edit.setText("300"); app.processEvents()
res, size = w._choose_options()
assert res and size, (res, size)
w.mode_size_btn.click(); app.processEvents()                       # both -> size clears the resolution only
assert w.res_cb.currentText() == "Original (no resize)" and w.mb_edit.text() == "300"
print("OK both mode")
w.mode_size_btn.click(); app.processEvents()
assert not w.upscale_box.isVisible()                               # size has no AI upscaling
print("OK upscale box")
