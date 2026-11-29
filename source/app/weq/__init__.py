"""Wallpaper Editable, Qt UI package. Backend modules (we_*.py) live one folder up and are reused unchanged."""
import pathlib
import sys

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2] / "core"   # folder holding we_convert.py, we_theme.py ...
APP_ROOT = pathlib.Path(__file__).resolve().parents[1]
for _p in (str(APP_ROOT), str(PROJECT_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
if getattr(sys, "_MEIPASS", None):
    _m = str(sys._MEIPASS)
    if _m not in sys.path:
        sys.path.insert(0, _m)
