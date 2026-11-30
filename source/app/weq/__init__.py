"""Wall Engine, Qt UI package. Backend modules (we_*.py) live one folder up and are reused unchanged."""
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


def _migrate_old_data_folder() -> None:
    """One time: copy settings made under the app's former data-folder name into %APPDATA%\WallEngine."""
    import os
    import shutil
    if os.environ.get("WE_SETTINGS_PATH") or not os.environ.get("APPDATA"):
        return                                   # tests and custom set-ups keep their own folder
    base = pathlib.Path(os.environ["APPDATA"])
    old, new = base / "WallpaperEditable", base / "WallEngine"
    if old.is_dir() and not new.exists():
        try:
            shutil.copytree(old, new)
        except OSError:
            shutil.rmtree(new, ignore_errors=True)   # half copy would hide the real settings


_migrate_old_data_folder()
