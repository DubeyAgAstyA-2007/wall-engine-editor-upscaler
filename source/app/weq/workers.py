"""Background work: run_in_pool, ConvertRunner, ScanRunner. Nothing here blocks the UI thread.

Prompts (upscaler needed, file locked, video confirm) pause only the worker thread: the runner emits a signal,
the UI shows a dialog and answers through answer_upscaler / answer_file_locked / answer_video.
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import threading
import time
import traceback

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot
from PySide6.QtGui import QImage

import we_convert
import we_settings
import we_upscale
from weq import log as wlog


# ------------------------------------------------------------------ generic pool
class _Relay(QObject):
    done = Signal(object)
    error = Signal(object)


class _Job(QRunnable):
    def __init__(self, fn, args, relay):
        super().__init__()
        self.fn, self.args, self.relay = fn, args, relay
        self.setAutoDelete(True)

    def run(self):
        try:
            res = self.fn(*self.args)
        except Exception as e:      # noqa: BLE001
            self.relay.error.emit(e)
            return
        self.relay.done.emit(res)


_live_relays = set()


def run_in_pool(fn, *args, on_done=None, on_error=None):
    """Run fn(*args) on the global QThreadPool. Call from the UI thread; callbacks run on the UI thread."""
    relay = _Relay()
    _live_relays.add(relay)

    def _finish(cb):
        def _inner(v):
            _live_relays.discard(relay)
            if cb:
                cb(v)
            relay.deleteLater()
        return _inner

    relay.done.connect(_finish(on_done))
    relay.error.connect(_finish(on_error))
    QThreadPool.globalInstance().start(_Job(fn, args, relay))


# ------------------------------------------------------------------ thumbnails (worker-thread safe)
def load_thumb(path, size: int = 48):
    """Square-cropped preview as QImage (QPixmap is not thread safe). None if unreadable."""
    try:
        import PIL.Image
        im = PIL.Image.open(path)
        im.seek(0)
        im = im.convert("RGBA")
        w, h = im.size
        m = min(w, h)
        im = im.crop(((w - m) // 2, (h - m) // 2, (w - m) // 2 + m, (h - m) // 2 + m))
        im = im.resize((size, size), PIL.Image.LANCZOS)
        return QImage(im.tobytes("raw", "RGBA"), size, size, size * 4, QImage.Format_RGBA8888).copy()
    except Exception:
        return None


def keep_awake(enable: bool):
    try:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if enable else 0x80000000)
    except Exception:
        pass


def has_onnxruntime() -> bool:
    try:
        import onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def explain_error(e) -> str:
    """One plain sentence on why a conversion failed, for the log. Unknown errors keep their own text."""
    if isinstance(e, PermissionError):
        return f"Windows refused access to a file or folder ({e.filename or 'unknown'}). Close the wallpaper app or any program using it, or pick another output folder in Settings > Locations."
    if isinstance(e, FileNotFoundError):
        return f"A file or folder is missing: {e.filename or e}. The wallpaper may have been moved, deleted or unsubscribed."
    if isinstance(e, OSError) and getattr(e, "errno", None) == 28:
        return "The disk is full. Free some space or choose another output folder."
    if isinstance(e, MemoryError):
        return "Out of memory while handling a very large texture. Close other programs or pick a smaller resolution."
    if isinstance(e, AssertionError) and "not a pkg" in str(e):
        return "scene.pkg is damaged or not a valid wallpaper package. Re-download the wallpaper in Steam."
    if isinstance(e, (KeyError, ValueError, IndexError)):
        return f"The wallpaper has data the app could not read ({type(e).__name__}: {e}). It may use a newer or unusual format; please report it."
    if isinstance(e, OSError):
        return f"System error: {e}"
    return f"{type(e).__name__}: {e}"


def build_upscaler_arg(model_hint: str = "", cancel_event=None, confirm_video=None):
    """Port of Tk _upscaler_arg. model_hint = label or id picked on the home screen (may be empty)."""
    if not we_settings.get("upscaleEnabled", False):
        return None
    installed = we_upscale.installed_models()
    if not installed or not we_upscale.devices():
        return None
    img = ""
    if model_hint:
        for m in installed:
            if model_hint in ((m.get("label") or m.get("name") or m.get("id", "")), (m.get("id") or m.get("name", ""))):
                img = m.get("id") or m.get("name", "")
                break
    if not img:
        saved = we_settings.get("upscaleImageModel", "")
        for m in installed:
            if m.get("id") == saved:
                img = m.get("id") or m.get("name", "")
                break
    if not img:
        img = installed[0].get("id") or installed[0].get("name", "")
    if not img:
        return None
    vid = img
    saved_vid = we_settings.get("upscaleVideoModel", "")
    for m in installed:
        if m.get("id") == saved_vid:
            vid = m.get("id") or m.get("name", "")
            break
    return {
        "image_model": img,
        "video_model": vid,
        "shape_mode": we_settings.get("upscaleShapeMode", "cover"),
        "cancel": cancel_event,
        "confirm_video": confirm_video,
        "puppets_beta": bool(we_settings.get("upscalePuppetsBeta", False)),
    }


# ------------------------------------------------------------------ ConvertRunner
def delete_original(src_path, output_dir, log) -> bool:
    """Port of Tk _delete_original: remove the Workshop copy only when the converted output is complete."""
    src = pathlib.Path(src_path).resolve()
    out = pathlib.Path(output_dir).resolve()
    name = src.name
    pj_file = out / "project.json"
    if not out.exists() or not pj_file.exists():
        log(f"Original kept for {name}: output missing or incomplete")
        return False
    try:
        json.loads(pj_file.read_text(encoding="utf-8-sig"))
    except Exception:
        log(f"Original kept for {name}: output project.json corrupt")
        return False
    if any(out.rglob("*.tex")):
        log(f"Original kept for {name}: leftover .tex files in output")
        return False
    if not any(f.is_file() for f in out.rglob("*")):
        return False
    ws_dir = pathlib.Path(we_convert.get_workshop_dir()).resolve()
    if src.parent != ws_dir or not name.isdigit():
        log(f"Original kept for {name}: not in the Workshop folder")
        return False
    if src == out or out in src.parents or src in out.parents or src == ws_dir:
        log(f"Original kept for {name}: unsafe path boundary")
        return False
    try:
        shutil.rmtree(src)
    except OSError as e:
        log(f"Could not delete {name}: {e}")
        return False
    log(f"Original deleted: {name}")
    return True


class ConvertRunner(QObject):
    progress = Signal(int, float, str)            # row, overall percent 0..100, status line
    item_started = Signal(int)                    # row
    item_done = Signal(int, str)                  # row, output path
    item_failed = Signal(int, str)                # row, error text
    item_skipped = Signal(int, str)               # row, reason
    item_report = Signal(int, object)             # row, report dict (has upscale_failed)
    all_done = Signal(int, int)                   # ok, failed
    need_upscaler = Signal(int, object, object)   # row, scene_wh, target_wh -> answer_upscaler()
    file_locked = Signal(int, str)                # row, path -> answer_file_locked()
    need_video_confirm = Signal(object, bool)     # info dict, is_queue -> answer_video()
    log = Signal(str)                             # status text (already written to weq.log by the runner)
    originals_deleted = Signal(list)              # Workshop ids whose originals were deleted (open their pages)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread = None
        self._cancel = threading.Event()
        self._evt = threading.Event()
        self._box = {}
        self._video_decision = None
        self.running = False

    # -- UI answers (slots, UI thread)
    @Slot(str)
    def answer_upscaler(self, choice: str):
        self._answer({"choice": choice})

    @Slot(str)
    def answer_file_locked(self, choice: str):
        self._answer({"choice": choice})

    @Slot(bool, bool)
    def answer_video(self, answer: bool, apply_all: bool = False):
        self._answer({"answer": bool(answer), "apply_all": bool(apply_all)})

    def _answer(self, box):
        self._box = box
        self._evt.set()

    def _ask(self, emit):
        """Worker thread: emit a prompt signal and wait for the UI's answer. Cancel releases the wait."""
        self._evt.clear()
        self._box = {}
        emit()
        while not self._evt.wait(0.1):
            if self._cancel.is_set():
                return {}
        return dict(self._box)

    # -- control
    def start(self, items: list, options: dict):
        """items: the queue's item dicts (row = list index); only 'pending'/'failed' ones run.
        options: out_root, size (None|(w,h)), target_mb (None|float), model (label/id, optional)."""
        if self.running:
            return
        jobs = []
        seen = set()
        for row, it in enumerate(items):
            if it.get("state") not in ("pending", "failed"):
                continue
            t = str(it.get("title", "")).strip().lower()
            if t in seen:
                self.item_skipped.emit(row, "Same title as another item: convert it separately")
                continue
            seen.add(t)
            jobs.append((row, {"path": str(it["path"]), "title": it.get("title", ""),
                               "wide_fill": it.get("wide_fill")}))
        self._cancel.clear()
        self._video_decision = None
        self.running = True
        wlog.log(f"Started converting {len(jobs)} wallpaper(s)", source="Home")
        self._thread = threading.Thread(target=self._work, args=(jobs, dict(options)), daemon=True)
        self._thread.start()

    def stop(self):
        self._cancel.set()
        self._evt.set()
        ev = getattr(self, "_active_cancel", None)
        if ev is not None:
            ev.set()

    # -- worker
    def _work(self, jobs, opt):
        keep_awake(True)
        total = len(jobs)
        ok = failed = finished = 0
        out_root = opt.get("out_root") or we_settings.get("projectsDir")
        size, target_mb = opt.get("size"), opt.get("target_mb")
        upscaler_choice = None          # remembered batch answer for UpscalerNeeded
        do_delete = bool(opt.get("delete_original"))
        deleted, kept = [], 0

        def h_log(msg):
            wlog.log(msg, source="Home")
            self.log.emit(msg)
        try:
            for idx, (row, it) in enumerate(jobs):
                if self._cancel.is_set():
                    break
                title = it["title"]
                self.item_started.emit(row)

                def p_log(msg, _t=title):
                    wlog.log(f"[{_t}] {msg}", source="Convert")
                    self.log.emit(f"[{_t}] {msg}")

                def p_prog(done, tot, msg, _i=idx, _t=title, _f=finished):
                    frac = done / max(tot, 1)
                    pct = ((_f + frac) / max(total, 1)) * 100
                    self.progress.emit(row, pct, f"Wallpaper {_i + 1} of {total}: {_t} · {msg}")

                report = {}
                shrunk = [0]
                _plog = p_log

                def p_log(msg, _plog=_plog):
                    shrunk[0] += "downscaled" in str(msg)
                    _plog(msg)
                try:
                    if upscaler_choice == "original" or opt.get("no_upscale"):   # size-limit mode never upscales
                        up = False
                    elif upscaler_choice is not None:
                        self.item_skipped.emit(row, "Needs the upscaler")
                        finished += 1
                        continue
                    else:
                        self._active_cancel = threading.Event()
                        up = build_upscaler_arg(opt.get("model", ""), self._active_cancel, self._confirm_video)
                    wf = it.get("wide_fill")
                    wf = None if wf in (None, "crop") else wf
                    p_log("Options: " + (f"{size[0]}x{size[1]} (shrinks only textures larger than needed to cover it)" if size else "original size")
                          + (f", {target_mb} MB limit" if target_mb else ", no size limit")
                          + (f", AI upscaling {up.get('image_model')}" if isinstance(up, dict) else ", AI upscaling off"))
                    kw = dict(out_root=out_root, size=size, target_mb=target_mb, log=p_log, progress=p_prog,
                              report=report, wide_fill=wf, tex_copy=bool(opt.get("tex_copy")),
                              floor=bool(opt.get("floor")))
                    try:
                        out = we_convert.convert(it["path"], upscaler=up, **kw)
                    except we_convert.FileLockedError as fle:
                        out = self._resolve_locked(row, fle, p_log)
                        if out is None:
                            self.item_failed.emit(row, "Cancelled: file was locked")
                            failed += 1
                            finished += 1
                            continue
                    except we_convert.UpscalerNeeded as une:
                        if upscaler_choice is None:
                            missing = une.args[2] if len(une.args) > 2 else getattr(une, "missing", None)
                            native = getattr(une, "native", une.args[0] if une.args else None)
                            target = getattr(une, "target", une.args[1] if len(une.args) > 1 else None)
                            ans = self._ask(lambda: self.need_upscaler.emit(row, native, target))
                            upscaler_choice = ans.get("choice", "cancel")
                        if upscaler_choice == "original":
                            out = we_convert.convert(it["path"], upscaler=False, **kw)
                        else:
                            self.item_skipped.emit(row, "Needs the upscaler")
                            for r2, _ in jobs[idx + 1:]:
                                self.item_skipped.emit(r2, "Needs the upscaler")
                            break
                    ok += 1
                    if size and not shrunk[0]:
                        p_log(f"No texture was larger than {size[0]}x{size[1]}, so nothing needed shrinking "
                              "(textures are only ever shrunk, never stretched; use AI upscaling to enlarge).")
                    self.item_report.emit(row, report)
                    self.item_done.emit(row, str(out))
                    if do_delete:
                        if delete_original(it["path"], out, h_log):
                            deleted.append(pathlib.Path(it["path"]).name)
                        else:
                            kept += 1
                except we_upscale.Cancelled:
                    self.item_skipped.emit(row, "Cancelled")
                    break
                except Exception as e:       # noqa: BLE001
                    tb = traceback.format_exc()
                    failed += 1
                    wlog.log(f"Failed {title}: {e}\n{tb}", source="Convert", level="error")
                    reason = explain_error(e)
                    self.log.emit(f"[{title}] FAILED: {reason}")
                    self.item_failed.emit(row, reason)
                finished += 1
        finally:
            keep_awake(False)
            self.running = False
            if do_delete:
                h_log(f"Originals deleted: {len(deleted)}, Originals kept: {kept}")
                h_log("Unsubscribe in Steam or the wallpaper will be downloaded again.")
            self.all_done.emit(ok, failed)
            if deleted:
                self.originals_deleted.emit(deleted)

    def _resolve_locked(self, row, fle, p_log):
        """Ask the UI what to do about locked output files. Returns output path or None (gave up)."""
        while True:
            ans = self._ask(lambda: self.file_locked.emit(row, str(fle.final)))
            choice = ans.get("choice", "cancel")
            if choice == "stop_retry":
                we_settings.we_control("stop")
                time.sleep(1.5)
                try:
                    return we_convert.publish_staged(fle.stage, fle.final, p_log)
                finally:
                    we_settings.we_control("play")
            if choice == "retry":
                try:
                    return we_convert.publish_staged(fle.stage, fle.final, p_log)
                except we_convert.FileLockedError as again:
                    fle = again
                    continue
            shutil.rmtree(fle.stage, ignore_errors=True)
            return None

    def _confirm_video(self, info):
        if self._video_decision is not None:
            return self._video_decision
        ans = self._ask(lambda: self.need_video_confirm.emit(info, True))
        answer = bool(ans.get("answer", False))
        if ans.get("apply_all"):
            self._video_decision = answer
        return answer


# ------------------------------------------------------------------ ScanRunner
def workshop_updated_times(ws_dir) -> dict:
    """Workshop id -> last update time from Steam's appworkshop_431960.acf ({} if missing)."""
    try:
        acf = pathlib.Path(ws_dir).parents[1] / "appworkshop_431960.acf"
        text = acf.read_text(encoding="utf-8", errors="replace")
        return {i: float(t) for i, t in re.findall(r'"(\d+)"\s*\{\s*"size"\s*"\d+"\s*"timeupdated"\s*"(\d+)"', text)}
    except Exception:
        return {}


class ScanRunner(QObject):
    batch = Signal(list)       # list of item dicts (preview = path of the preview image or None; thumb loads via load_thumb)
    finished = Signal()
    progress = Signal(int, int)

    BATCH = 10

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop = threading.Event()
        self._thread = None

    def stop(self):
        self._stop.set()

    def start(self, workshop_dir, projects_dir):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._scan, args=(workshop_dir, projects_dir), daemon=True)
        self._thread.start()

    def _scan(self, ws_dir, proj_dir):
        out = []
        try:
            updated = workshop_updated_times(ws_dir) if ws_dir else {}
            subdirs = []
            for folder, source in ((ws_dir, "workshop"), (proj_dir, "projects")):
                if not folder:
                    continue
                fp = pathlib.Path(folder)
                if fp.exists():
                    subdirs += [(p, source) for p in fp.iterdir() if p.is_dir() and (p / "project.json").exists()]
            total = len(subdirs)
            for idx, (sub, source) in enumerate(subdirs):
                if self._stop.is_set():
                    break
                try:
                    pj = json.loads((sub / "project.json").read_text(encoding="utf-8-sig"))
                except Exception:
                    continue
                title = str(pj.get("title", sub.name))
                raw_kind = str(pj.get("type", "Unknown")).strip()
                kl = raw_kind.lower()
                is_asset = (sub / "assets.json").exists() or "asset" in kl
                is_conv = kl in ("scene", "video", "web", "application") and not is_asset
                preview = None
                for cand in (pj.get("preview"), "preview.jpg", "preview.png", "preview.gif"):
                    if cand and (sub / cand).exists():
                        preview = str(sub / cand)
                        break
                size_bytes, newest = 0, 0.0
                try:
                    for f in sub.rglob("*"):
                        if f.is_file():
                            st = f.stat()
                            size_bytes += st.st_size
                            newest = max(newest, st.st_mtime)
                    size_str = f"{size_bytes / (1024 * 1024):.1f} MB"
                except Exception:
                    size_str = "0 MB"
                try:
                    subscribed = sub.stat().st_ctime
                except OSError:
                    subscribed = 0.0
                already = False
                if proj_dir and source == "workshop":
                    san = "".join(c for c in title if c not in '<>:"/\\|?*').strip() or sub.name
                    already = (pathlib.Path(proj_dir) / f"{san} (editable)").exists()
                out.append({
                    "path": str(sub), "wid": sub.name, "title": title, "type": raw_kind, "source": source,
                    "size_str": size_str, "size_bytes": size_bytes, "subscribed": subscribed,
                    "updated": updated.get(sub.name) or newest, "is_convertible": is_conv,
                    "auto_hidden": is_asset, "already_converted": already, "preview": preview,
                })
                if len(out) >= self.BATCH:
                    self.batch.emit(out)
                    out = []
                    self.progress.emit(idx + 1, total)
        except Exception as e:      # noqa: BLE001
            wlog.log(f"Library scan error: {e}", source="Library", level="error")
        finally:
            if out:
                self.batch.emit(out)
            self.finished.emit()
