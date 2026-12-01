"""Wheel over a GradientSlider scrolls the page until the slider is clicked; then it moves the slider."""
import os, sys, pathlib
sys.dont_write_bytecode = True
SRC = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC / "app"), str(SRC / "core")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["WE_SETTINGS_PATH"] = str(pathlib.Path(__import__("tempfile").gettempdir()) / "wheel_settings.json")
import weq  # noqa
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QScrollArea, QVBoxLayout, QWidget
app = QApplication([])
from weq.widgets import GradientSlider


def wheel(w, dy=120):
    ev = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, dy), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    w.wheelEvent(ev)   # direct call: sendEvent would let the scroll area accept it
    return ev.isAccepted()


body = QWidget(); lay = QVBoxLayout(body)
s = GradientSlider(0, 100, 1); s.setValue(50, emit=False); lay.addWidget(s)
other = QWidget(); other.setFocusPolicy(Qt.StrongFocus); lay.addWidget(other)
lay.addStretch(1)
sa = QScrollArea(); sa.setWidget(body); sa.setWidgetResizable(True); sa.show(); app.processEvents()
other.setFocus(); s.clearFocus(); app.processEvents()   # window gives the first widget focus on show
fails = []
if wheel(s) or s.value() != 50:
    fails.append("unclicked slider reacted to the wheel")
QTest.mouseClick(s, Qt.LeftButton, Qt.NoModifier, QPoint(5, s.height() // 2))   # click arms it
v = s.value()
if not s.hasFocus() or not wheel(s, 120) or s.value() != v + 1:
    fails.append(f"clicked slider did not move one step ({v} -> {s.value()})")
other.setFocus(); app.processEvents()
if wheel(s):
    fails.append("slider still reacts after losing focus")
print("PASS slider wheel only after click" if not fails else "FAIL " + "; ".join(fails))
sys.exit(1 if fails else 0)
