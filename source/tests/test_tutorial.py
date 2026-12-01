"""First run: a short tutorial the user can step through or skip, always ending on the folder picker."""
import os, sys, pathlib, tempfile
sys.dont_write_bytecode = True
SRC = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC / "app"), str(SRC / "core")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = pathlib.Path(tempfile.mkdtemp(prefix="we_tut_"))
os.environ["WE_SETTINGS_PATH"] = str(TMP / "settings.json")
import weq  # noqa
import we_settings
from PySide6.QtWidgets import QApplication
app = QApplication([])
from weq.dialogs import FirstRunDialog

fake_we = TMP / "steamapps" / "common" / "wallpaper_engine"
fake_we.mkdir(parents=True)
(fake_we / "wallpaper64.exe").write_bytes(b"")
(TMP / "steamapps" / "workshop" / "content" / "431960").mkdir(parents=True)

# never seen: starts on the first tutorial page
d = FirstRunDialog(current_we_path=str(fake_we)); d.show(); app.processEvents()
assert d.stack.currentIndex() == 0 and d.stack.currentWidget() is not d.folder_page
assert d.stack.count() >= 4                       # at least 3 tutorial pages + the folder page
assert not d.back_btn.isEnabled()
d.next_btn.click(); assert d.stack.currentIndex() == 1 and d.back_btn.isEnabled()
d.back_btn.click(); assert d.stack.currentIndex() == 0
for _ in range(d.stack.count()):                  # Next all the way lands on the folder page
    if d.stack.currentWidget() is d.folder_page: break
    d.next_btn.click()
assert d.stack.currentWidget() is d.folder_page and d.save_btn.isVisible()
d.close()

# skip jumps straight to the folder page
d = FirstRunDialog(current_we_path=str(fake_we)); d.show(); app.processEvents()
d.skip_btn.click()
assert d.stack.currentWidget() is d.folder_page and not d.skip_btn.isVisible()
d.save_btn.click()
assert d.result() == d.DialogCode.Accepted and we_settings.get("tutorialDone") is True

# seen before: opens on the folder page; show_tutorial forces it either way
d = FirstRunDialog(current_we_path=str(fake_we)); assert d.stack.currentWidget() is d.folder_page; d.close()
d = FirstRunDialog(current_we_path=str(fake_we), show_tutorial=True); assert d.stack.currentIndex() == 0; d.close()
print("OK dialog")

# Settings > Locations: "Show tutorial again" opens it on page 1 even after it was seen
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog
from weq.settings_window import SettingsWindow
s = SettingsWindow(); s.show(); app.processEvents()
seen = []
def _peek():
    d = QApplication.activeModalWidget()
    seen.append(isinstance(d, FirstRunDialog) and d.stack.currentIndex() == 0)
    d.reject()
QTimer.singleShot(50, _peek)
s.tutorial_btn.click()
assert seen == [True], seen
s.close()
print("OK settings button")

# Opening the picture guide grows the dialog; the pictures get their full height and nothing overlaps
d = FirstRunDialog(current_we_path=str(fake_we), show_tutorial=False); d.show(); app.processEvents()
h0 = d.height()
d.howto.toggle.click(); app.processEvents(); app.processEvents(); app.processEvents()
assert d.howto.scroll.isVisible() and d.howto.scroll.height() >= 255, d.howto.scroll.height()
assert d.height() > h0, (h0, d.height())
assert d.status_lbl.geometry().top() >= d.howto.geometry().bottom() - 2     # status text sits below the guide, not on it
assert d.save_btn.geometry().top() >= d.status_lbl.geometry().bottom() - 2 or d.save_btn.mapTo(d, d.save_btn.rect().topLeft()).y() >= d.status_lbl.mapTo(d, d.status_lbl.rect().bottomLeft()).y() - 2
d.close()
print("OK guide grows")
