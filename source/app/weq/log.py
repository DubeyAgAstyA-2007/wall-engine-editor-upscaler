"""Activity log shared with the Tk app (same activity.log file, same 2 MB rotation)."""
import pathlib
import threading
import time

from PySide6.QtCore import QObject, Signal

import we_settings


class _LogBus(QObject):
    line = Signal(str)               # formatted line
    line_level = Signal(str, str)    # formatted line, level


bus = _LogBus()
_lock = threading.Lock()
_history = []
_rotated = False


def _log_path() -> pathlib.Path:
    return pathlib.Path(we_settings.get_settings_path()).parent / "activity.log"


def _rotate_once():
    global _rotated
    if _rotated:
        return
    _rotated = True
    try:
        p = _log_path()
        if p.exists() and p.stat().st_size > 2 * 1024 * 1024:
            old = p.parent / "activity.old.log"
            old.unlink(missing_ok=True)
            p.rename(old)
    except OSError:
        pass


def format_line(text: str, source: str = "Home") -> str:
    lines = str(text).splitlines() or [""]
    msg = lines[0] if len(lines) == 1 else lines[0] + "\n" + "\n".join("    " + l for l in lines[1:])
    return f"{time.strftime('%H:%M:%S')}  {source:<9} {msg}"


def log(text: str, source: str = "Home", level: str = "info") -> None:
    """Thread-safe. level: info | warn | error."""
    line = format_line(text, source)
    with _lock:
        _rotate_once()
        _history.append(line)
        if len(_history) > 5000:
            del _history[:1000]
        try:
            p = _log_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass
    bus.line.emit(line)
    bus.line_level.emit(line, level)


def history() -> list:
    with _lock:
        return list(_history)
