"""Options card: resolution and size limit are mutually exclusive tabs; size mode has no AI upscaling."""
import os, sys, pathlib
sys.dont_write_bytecode = True
import tempfile
SRC = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC / "app"), str(SRC / "core")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["WE_SETTINGS_PATH"] = str(pathlib.Path(tempfile.gettempdir()) / "mode_settings.json")
pathlib.Path(os.environ["WE_SETTINGS_PATH"]).unlink(missing_ok=True)   # start from defaults
os.environ["WE_NO_AUTOSCAN"] = "1"
import weq  # noqa
from PySide6.QtWidgets import QApplication
app = QApplication([])
from weq.main_window import MainWindow

w = MainWindow(); w.show(); app.processEvents()
w.res_cb.setCurrentText("2560 x 1440"); w.size_cb.setCurrentText("40 MB")
w._set_mode("res")
assert w._choose_options() == ((2560, 1440), None) and not w._tex_copy()
assert w.upscale_box.isVisible() and not w.tex_box.isVisible() and not w.size_cb.isVisible()
w._set_mode("size")
assert w._choose_options() == (None, 40) and w._tex_copy()        # tex copies counted by default
assert not w.upscale_box.isVisible() and w.tex_box.isVisible() and not w.res_cb.isVisible()
w.tex_off_rb.setChecked(True)
assert not w._tex_copy()
w.tex_details_btn.click(); assert w.tex_details_lbl.isVisible()
w._set_mode("res")
print("OK")
