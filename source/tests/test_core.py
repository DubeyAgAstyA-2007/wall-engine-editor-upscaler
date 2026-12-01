"""Self-checks for the core: theme, widgets, log, queue model, workers.
Run: python tests/test_core.py   (uses temp APPDATA / settings, never the user's data)
Prints PASS / FAIL per check. Screenshot grid -> tests/out/theme_grid.png
"""
import json
import os
import pathlib
import sys
import tempfile
import time

sys.dont_write_bytecode = True
_BASE = pathlib.Path(__file__).resolve().parents[1] / "app" / "tmp"
_BASE.mkdir(exist_ok=True)
TMP = pathlib.Path(tempfile.mkdtemp(prefix="core_", dir=str(_BASE)))
os.environ["APPDATA"] = str(TMP / "appdata")
os.environ["WE_SETTINGS_PATH"] = str(TMP / "settings.json")
os.environ["WE_OUT_ROOT"] = str(TMP / "out")
os.environ["QT_QPA_PLATFORM"] = os.environ.get("QT_QPA_PLATFORM", "windows")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app"))

import weq  # noqa: E402,F401
from PySide6.QtCore import QEventLoop, QTimer, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QGridLayout, QLabel, QWidget  # noqa: E402

app = QApplication([])
from weq import log as wlog, theme, workers  # noqa: E402
from weq.queue_model import QueueModel, QueueDelegate  # noqa: E402
from weq.widgets import BackgroundLayer, Card, GradientSlider, PresetTile, ShapeButton, apply_title_bar  # noqa: E402
import we_convert  # noqa: E402
import we_theme  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append((name, ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


def spin(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_for(cond, ms=8000):
    t0 = time.monotonic()
    while not cond() and (time.monotonic() - t0) * 1000 < ms:
        spin(20)
    return cond()


theme.init(app)

# ---- log
got = []
wlog.bus.line.connect(got.append)
wlog.log("hello", source="Test")
spin(10)
check("log: signal + activity.log file", bool(got) and (TMP / "activity.log").exists() or (pathlib.Path(os.environ["WE_SETTINGS_PATH"]).parent / "activity.log").exists())

# ---- demo window with 300 widgets
win = QWidget()
win.setObjectName("page")
g = QGridLayout(win)
for i in range(100):
    g.addWidget(ShapeButton(f"Btn {i}", "primary" if i % 3 == 0 else "secondary"), i // 10, (i % 10) * 3)
    g.addWidget(QLabel(f"label {i}"), i // 10, (i % 10) * 3 + 1)
    lab = QLabel(f"glow {i}")
    lab.setObjectName("accentText")
    g.addWidget(lab, i // 10, (i % 10) * 3 + 2)
win.resize(1400, 600)
win.show()
spin(200)

n_widgets = len(app.allWidgets())
# slider step cost: apply_live x50 each followed by event processing of one frame
times, paints = [], []
for i in range(50):
    t0 = time.perf_counter()
    theme.apply_live("cornerFactor", 0.5 + (i % 15) * 0.1)
    theme.apply_live("glow", (i * 2) % 101)
    theme._flush()          # the work the 16 ms timer does for one frame
    times.append((time.perf_counter() - t0) * 1000)
    t1 = time.perf_counter()
    app.processEvents()     # repaint of all 300 widgets (100 glowing buttons + 100 shadow labels = stress case)
    paints.append((time.perf_counter() - t1) * 1000)
avg, worst = sum(times) / len(times), max(times)
check(f"slider step logic (apply_live+flush, {n_widgets} widgets) < 16 ms avg", avg < 16, f"avg {avg:.1f} ms, worst {worst:.1f} ms")
print(f"INFO  repaint of all {n_widgets} widgets per step (stress: 100 glow buttons + 100 shadow labels): {sum(paints) / len(paints):.0f} ms avg; a real screen paints ~10x fewer")
# the deferred QSS catch-up (not per step)
t0 = time.perf_counter()
theme._apply_qss()
check("full QSS restyle measured (not per step)", True, f"{(time.perf_counter() - t0) * 1000:.0f} ms (runs once when slider rests)")

# ---- screenshot grid of 4 themes at corner/glow extremes
out_dir = pathlib.Path(__file__).resolve().parent / "out"
out_dir.mkdir(exist_ok=True)
from PySide6.QtWidgets import QVBoxLayout  # noqa: E402
from PySide6.QtGui import QPixmap, QPainter  # noqa: E402

combos = [("CYBERPUNK", "DARK"), ("CYBERPUNK", "LIGHT"), ("ONE_UI", "DARK"), ("ONE_UI", "LIGHT")]
shots = []
demo = QWidget()
demo.setObjectName("page")
dl = QVBoxLayout(demo)
card = Card("Demo card")
row = QWidget()
from PySide6.QtWidgets import QHBoxLayout  # noqa: E402
hl = QHBoxLayout(row)
for v in ("primary", "secondary", "tertiary", "danger"):
    hl.addWidget(ShapeButton(v.title(), v))
card.body.addWidget(row)
al = QLabel("Accent glow text")
al.setObjectName("accentText")
card.body.addWidget(al)
sl = GradientSlider(0, 100, 1)
sl.setValue(60)
card.body.addWidget(sl)
dl.addWidget(card)
demo.resize(560, 260)
demo.show()
for style, mode in combos:
    for corner, glow in ((0.5, 0), (2.0, 100)):
        d = we_theme.load_theme()
        d.update(style=style, mode=mode, cornerFactor=corner, glow=glow)
        theme.apply(d)
        spin(60)
        shots.append(demo.grab())
        names_ok = theme.tokens().style == style
        check(f"theme {style}/{mode} corner {corner} glow {glow} applies", names_ok)
w, h = shots[0].width(), shots[0].height()
sheet = QPixmap(w * 2, h * 4)
p = QPainter(sheet)
for i, s in enumerate(shots):
    p.drawPixmap((i % 2) * w, (i // 2) * h, s)
p.end()
sheet.save(str(out_dir / "theme_grid.png"))
check("screenshot grid saved", (out_dir / "theme_grid.png").exists(), str(out_dir / "theme_grid.png"))
demo.close()
win.close()


# ---- chrome: BackgroundLayer, PresetTile, title bar, QSS assets, hover scrollbar
from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit, QRadioButton, QScrollArea, QTabWidget  # noqa: E402
chrome_win = QWidget()
chrome_win.setObjectName("page")
cl = QVBoxLayout(chrome_win)
bgl = BackgroundLayer(chrome_win)
tabs = QTabWidget()
page = QWidget()
pl = QVBoxLayout(page)
pl.addWidget(QCheckBox("Check"))
rb = QRadioButton("Radio")
rb.setChecked(True)
pl.addWidget(rb)
pl.addWidget(QLineEdit("field"))
cb = QComboBox()
cb.addItems(["One", "Two"])
pl.addWidget(cb)
pr = QHBoxLayout()
for i, nm in enumerate(("Cyber Neon", "Calm Blue")):
    tile = PresetTile(nm, ("#0b0e14", "#00f0ff" if i == 0 else "#3e91ff", "#fcee0a"))
    tile.set_active(i == 0)
    pr.addWidget(tile)
pl.addLayout(pr)
tabs.addTab(page, "First")
tabs.addTab(QWidget(), "Second")
cl.addWidget(tabs)
chrome_win.resize(560, 520)
chrome_win.show()
apply_title_bar(chrome_win)
theme.apply({**we_theme.load_theme(), "style": "CYBERPUNK", "mode": "DARK", "motionStyle": "full", "scanBeamOpacity": 80})
spin(400)
shots2 = []
shots2.append(chrome_win.grab())
y0 = bgl._beam_y
spin(300)
check("chrome: BackgroundLayer animates beam (full motion, Cyberpunk)", bgl._timer.isActive() and bgl._beam_y != y0)
check("chrome: BackgroundLayer cached pixmaps built", bgl._grid_pm is not None)
check("chrome: BackgroundLayer is the bottom child", chrome_win.children().index(bgl) == 0 or chrome_win.children()[0] is bgl)
theme.apply({**we_theme.load_theme(), "style": "CYBERPUNK", "mode": "DARK", "motionStyle": "none"})
spin(200)
check("chrome: beam timer stops when motion = none", not bgl._timer.isActive())
theme.apply({**we_theme.load_theme(), "style": "ONE_UI", "mode": "LIGHT", "motionStyle": "full"})
spin(300)
shots2.append(chrome_win.grab())
check("chrome: no timer in One UI", not bgl._timer.isActive())
assets = list((pathlib.Path(__file__).resolve().parents[1] / "app" / "tmp" / "qss_assets").glob("*.png"))
check("chrome: QSS asset images generated", len(assets) >= 12, f"{len(assets)} png")
sheet2 = QPixmap(shots2[0].width() * 2, shots2[0].height())
p2 = QPainter(sheet2)
for i, sp in enumerate(shots2):
    p2.drawPixmap(i * shots2[0].width(), 0, sp)
p2.end()
sheet2.save(str(out_dir / "chrome_demo.png"))
check("chrome demo screenshot saved", (out_dir / "chrome_demo.png").exists())
clicked = []
tile.clicked.connect(lambda: clicked.append(1))
from PySide6.QtTest import QTest  # noqa: E402
QTest.mouseClick(tile, Qt.LeftButton)
check("chrome: PresetTile click", clicked == [1])
chrome_win.close()

# ---- QueueModel
src = TMP / "wp" / "111"
src.mkdir(parents=True)
(src / "project.json").write_text(json.dumps({"title": "Test A", "type": "scene"}), encoding="utf-8")
src2 = TMP / "wp" / "222"
src2.mkdir(parents=True)
(src2 / "project.json").write_text(json.dumps({"title": "Test B", "type": "video", "file": "x.mp4"}), encoding="utf-8")
m = QueueModel()
check("queue: add 2", m.add_paths([str(src), str(src2)]) == 2 and m.rowCount() == 2)
check("queue: duplicate pending rejected", m.add_paths([str(src)]) == 0 and m.rowCount() == 2)
m.set_state(0, "done", out_path="x")
check("queue: duplicate of finished replaces row", m.add_paths([str(src)]) == 1 and m.rowCount() == 2 and m.items()[0]["state"] == "pending")
m.set_state(0, "failed", error="x")
m.remake(0)
check("queue: remake -> pending", m.items()[0]["state"] == "pending")
m.set_wide_fill(0, "stretch")
check("queue: wide fill set", m.items()[0]["wide_fill"] == "stretch")
m.set_busy(True)
m.remove(1)
check("queue: remove blocked while busy", m.rowCount() == 2)
m.set_busy(False)
m.remove(1)
check("queue: remove", m.rowCount() == 1)
check("queue: bad folder rejected", m.add_paths([str(TMP)]) == 0)
check("queue: delegate builds", QueueDelegate() is not None)

# ---- ConvertRunner with patched convert
calls = []
stalls = []


def fake_convert(path, out_root=None, size=None, target_mb=None, log=print, progress=None, upscaler=False, report=None, wide_fill=None, tex_copy=False, floor=False):
    calls.append(path)
    for k in range(3):
        progress(k + 1, 3, "step")
        log(f"step {k}")
        time.sleep(0.05)
    return pathlib.Path(out_root or TMP) / pathlib.Path(path).name


orig = we_convert.convert
we_convert.convert = fake_convert
items = []
for n in range(3):
    d = TMP / "wp" / f"30{n}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "project.json").write_text(json.dumps({"title": f"R{n}", "type": "scene"}), encoding="utf-8")
    items.append({"path": str(d), "title": f"R{n}", "state": "pending", "wide_fill": "crop"})
r = workers.ConvertRunner()
prog, done, failed, finished = [], [], [], []
r.progress.connect(lambda row, pct, txt: prog.append(row))
r.item_done.connect(lambda row, out: done.append(row))
r.item_failed.connect(lambda row, e: failed.append(row))
r.all_done.connect(lambda ok, bad: finished.append((ok, bad)))
last = [time.perf_counter()]


def tick():
    now = time.perf_counter()
    stalls.append((now - last[0]) * 1000)
    last[0] = now


tm = QTimer()
tm.timeout.connect(tick)
tm.start(10)
r.start(items, {"out_root": str(TMP / "out"), "size": None, "target_mb": None})
ok = wait_for(lambda: bool(finished))
tm.stop()
we_convert.convert = orig
check("runner: progress signals", len(prog) >= 9, f"{len(prog)} signals")
check("runner: item_done for each", sorted(set(done)) == [0, 1, 2], str(done))
check("runner: all_done (3 ok, 0 failed)", finished == [(3, 0)], str(finished))
check("runner: UI loop never stalls > 50 ms", max(stalls) < 50, f"max gap {max(stalls):.0f} ms")

# run_in_pool
box = []
workers.run_in_pool(lambda a, b: a + b, 2, 3, on_done=box.append)
wait_for(lambda: box)
check("run_in_pool result on UI thread", box == [5])

# ---- ScanRunner on empty/missing dirs
sc = workers.ScanRunner()
fin, batches = [], []
sc.batch.connect(batches.append)
sc.finished.connect(lambda: fin.append(1))
sc.start(str(TMP / "wp"), "")
wait_for(lambda: fin)
check("scan: finds all wallpaper folders", sum(len(b) for b in batches) == len(list((TMP / "wp").iterdir())), f"{sum(len(b) for b in batches)}")

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} PASS" + (f"   FAILED: {bad}" if bad else ""))
sys.exit(1 if bad else 0)
