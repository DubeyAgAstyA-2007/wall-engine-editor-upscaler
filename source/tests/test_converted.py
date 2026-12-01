"""Each conversion gets its own folder; the Converted window lists them; raising an open window works."""
import os, sys, pathlib, json, tempfile
sys.dont_write_bytecode = True
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "app"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["WE_SETTINGS_PATH"] = str(pathlib.Path(tempfile.gettempdir()) / "conv_settings.json")
import weq  # noqa
import we_convert
from weq.converted import list_converted, to_recycle_bin
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
app = QApplication([])
from weq.main_window import MainWindow

fails = []
tmp = pathlib.Path(tempfile.mkdtemp(prefix="we_conv_test_"))
src = tmp / "src"; src.mkdir()
(src / "project.json").write_text(json.dumps({"title": "Demo Scene", "type": "scene", "file": "scene.json"}))
(src / "scene.json").write_text(json.dumps({"general": {"orthogonalprojection": {"width": 1920, "height": 1080}}, "objects": []}))
out = tmp / "out"; out.mkdir()
a = we_convert.convert(src, out, log=lambda *x: None)
b = we_convert.convert(src, out, log=lambda *x: None)
c = we_convert.convert(out / "Demo Scene (editable)", out, log=lambda *x: None)       # re-converting a result must not stack tags
names = sorted(p.name for p in out.iterdir() if "staging" not in p.name)
if names != ["Demo Scene (editable 2)", "Demo Scene (editable 3)", "Demo Scene (editable)"]:
    fails.append(f"names {names}")
if json.loads((b / "project.json").read_text())["title"] != "Demo Scene (editable 2)":
    fails.append("title tag does not match folder")
(out / "Not converted").mkdir(); (out / "Not converted" / "project.json").write_text("{}")
if len(list_converted(out)) != 3:
    fails.append("list_converted count")
if not to_recycle_bin([c]) or c.exists():
    fails.append("recycle bin delete")
if len(list_converted(out)) != 2:
    fails.append("list after delete")

win = MainWindow(); win.show(); app.processEvents()
win.open_library_window(); lib = win._library_win
lib.showMinimized(); app.processEvents()
win.open_library_window(); app.processEvents()
if lib.isMinimized():
    fails.append("open Library window stayed minimized")
win.open_converted_window()
if win._converted_win is None or not win._converted_win.isVisible():
    fails.append("converted window did not open")
from PySide6.QtCore import QThreadPool; QThreadPool.globalInstance().waitForDone(); app.processEvents()
print("PASS converted + front" if not fails else "FAIL " + "; ".join(fails))
sys.exit(1 if fails else 0)
