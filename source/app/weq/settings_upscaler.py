"""Settings > Upscaler tab, same features as the Tk app (we_gui._build_upscaler_tab and helpers).

Cards: AI upscaling (on/off, animated characters beta, Run on), Models (hardware tip, filters, model cards with
Download / Cancel / Select / Remove / Rename, Add custom model, disk usage), Video support (FFmpeg), Output shape,
Status (details, unfixed pictures + Review, Test upscaler).
Downloads and tests run on worker threads and report back through Qt signals, so the window never freezes.
"""
from __future__ import annotations

import json
import os
import pathlib
import threading
import time
from typing import Optional

import shiboken6
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
    QRadioButton, QVBoxLayout, QWidget,
)

import we_settings
import we_upscale
from weq import theme
from weq.dialogs import CustomModelGuideDialog
from weq.widgets import Card
from weq.widgets.colors import FlowLayout
from weq.widgets.simple import GradientProgress, make_button, show_toast
from weq.workers import run_in_pool

FILTERS = ("All", "Light", "Heavy", "Downloaded")


def _log(text: str, level: str = "info") -> None:
    try:
        from weq.log import log
        log(text, source="Upscaler", level=level)
    except Exception:
        pass


def _failures_path() -> pathlib.Path:
    return we_settings.get_settings_path().parent / "upscale_failed.json"


def load_upscale_failures() -> dict:
    """Same rules as the Tk app: only folders and files that still exist."""
    p = _failures_path()
    try:
        data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    out = {}
    for folder, entries in data.items():
        fp = pathlib.Path(folder)
        if not fp.is_dir():
            continue
        ok = [e for e in entries if isinstance(e, dict) and e.get("file") and (fp / e["file"]).exists()]
        if ok:
            out[folder] = ok
    return out


def _kind(label: QLabel, kind: str) -> None:
    """Colour a label like Tk style_chip: ok / warn / error / secondary / caption."""
    if label.objectName() != kind:
        label.setObjectName(kind)
        label.style().unpolish(label)
        label.style().polish(label)


class _Bus(QObject):
    progress = Signal(str, float, str)     # id, fraction (-1 = unknown), text
    done = Signal(str)
    error = Signal(str, str)
    cancelled = Signal(str)
    devices = Signal()
    added = Signal(list, str, str)         # names, error, folder
    tested = Signal(bool, str)


class _RenameEdit(QLineEdit):
    cancelled = Signal()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.cancelled.emit()
        else:
            super().keyPressEvent(e)


class UpscalerTab(QWidget):
    def __init__(self, main_app=None, parent=None):
        super().__init__(parent)
        self.main_app = main_app
        self._filter = "All"
        self._dl_state: dict = {}
        self._dl_last: dict = {}
        self._bars: dict = {}            # id -> (GradientProgress, status label)
        self.active_id: Optional[str] = None
        self.active_cancel: Optional[threading.Event] = None
        self._building = True
        self.bus = _Bus(self)
        self.bus.progress.connect(self._on_progress)
        self.bus.done.connect(self._on_done)
        self.bus.error.connect(self._on_error)
        self.bus.cancelled.connect(self._on_cancelled)
        self.bus.devices.connect(self.refresh_all)
        self.bus.added.connect(self._on_custom_added)
        self.bus.tested.connect(self._on_tested)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(10)
        self._build_main(lay)
        self._build_models(lay)
        self._build_video(lay)
        self._build_shape(lay)
        self._build_status(lay)
        lay.addStretch(1)
        self._building = False
        self.refresh_all()
        if we_upscale.devices_cached() is None:
            we_upscale.preload_devices(on_done=lambda _r: self.bus.devices.emit())

    def showEvent(self, e):
        super().showEvent(e)
        self._sync_device_combo()        # Home may have changed it
        self.enable_cb.blockSignals(True)
        self.enable_cb.setChecked(bool(we_settings.get("upscaleEnabled", False)))
        self.enable_cb.blockSignals(False)

    def _card(self, title: str, lay) -> Card:
        c = Card(title, self)
        lay.addWidget(c)
        return c

    @staticmethod
    def _note(text: str, parent, kind: str = "secondary") -> QLabel:
        lb = QLabel(text, parent)
        lb.setObjectName(kind)
        lb.setWordWrap(True)
        return lb

    def _changed(self) -> None:
        """Tell Home that settings or models changed."""
        app = self.main_app
        if app is not None and hasattr(app, "_refresh_upscaler_controls"):
            try:
                app._refresh_upscaler_controls()
            except Exception:
                pass

    # ------------------------------------------------------------ card 1: AI upscaling
    def _build_main(self, lay) -> None:
        c = self._card("AI UPSCALING", lay)
        self.enable_cb = QCheckBox("AI upscaling", c)
        self.enable_cb.setChecked(bool(we_settings.get("upscaleEnabled", False)))
        self.enable_cb.toggled.connect(self._on_enable_toggled)
        c.body.addWidget(self.enable_cb)
        c.body.addWidget(self._note("Sharpens wallpapers when you pick a bigger resolution.", c))

        self.puppet_cb = QCheckBox("Also upscale animated characters (beta)", c)
        self.puppet_cb.setChecked(bool(we_settings.get("upscalePuppetsBeta", False)))
        self.puppet_cb.toggled.connect(self._on_puppet_toggled)
        c.body.addWidget(self.puppet_cb)
        c.body.addWidget(self._note(
            "Characters that bend and move (puppet warp) are skipped by default. Turn this on to sharpen them too. "
            "Beta: check the result in the wallpaper app before deleting the original.", c))

        holder = QWidget(c)
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(QLabel("Run on:", holder))
        self.dev_cb = QComboBox(holder)
        self.dev_cb.currentIndexChanged.connect(self._on_device_changed)
        self.dev_cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.dev_cb.setMinimumContentsLength(12)
        row.addWidget(self.dev_cb, 1)
        c.body.addWidget(holder)

    def _on_enable_toggled(self, v: bool) -> None:
        if self._building:
            return
        we_settings.set("upscaleEnabled", bool(v))
        _log(f"AI upscaling: {'on' if v else 'off'}")
        self._changed()
        self.refresh_models()

    def _on_puppet_toggled(self, v: bool) -> None:
        if self._building:
            return
        we_settings.set("upscalePuppetsBeta", bool(v))
        _log(f"Upscale animated characters (beta): {'on' if v else 'off'}")

    def _device_choices(self) -> list:
        return [("Automatic", "auto")] + [(name, did) for did, name in (we_upscale.devices_cached() or [])]

    def _sync_device_combo(self) -> None:
        choices = self._device_choices()
        cur = we_settings.get("upscaleDevice", "auto")
        self.dev_cb.blockSignals(True)
        self.dev_cb.clear()
        for lbl, did in choices:
            self.dev_cb.addItem(lbl, did)
        i = self.dev_cb.findData(cur)
        self.dev_cb.setCurrentIndex(i if i >= 0 else 0)
        self.dev_cb.blockSignals(False)

    def _on_device_changed(self, _i: int) -> None:
        if self._building:
            return
        did = self.dev_cb.currentData()
        if did is not None:
            we_settings.set("upscaleDevice", did)
            _log(f"Run on: {self.dev_cb.currentText()}")
            self._changed()

    # ------------------------------------------------------------ card 2: models
    def _build_models(self, lay) -> None:
        c = self._card("MODELS", lay)
        self.hw_tip_lbl = self._note("Checking graphics cards...", c)
        c.body.addWidget(self.hw_tip_lbl)

        holder = QWidget(c)
        fl = FlowLayout(holder, spacing=6)
        self._filter_btns = {}
        for name in FILTERS:
            b = make_button(name, variant="primary" if name == self._filter else "tertiary", size="small", parent=holder)
            b.clicked.connect(lambda _=False, n=name: self._set_filter(n))
            self._filter_btns[name] = b
            fl.addWidget(b)
        self.refresh_btn = make_button("Refresh list", variant="secondary", size="small", parent=holder)
        self.refresh_btn.clicked.connect(self._refresh_catalogue)
        fl.addWidget(self.refresh_btn)
        c.body.addWidget(holder)
        self.refresh_status_lbl = self._note("", c)
        self.refresh_status_lbl.setVisible(False)
        c.body.addWidget(self.refresh_status_lbl)

        self.no_model_hint = self._note("Download a model below to start.", c, "warn")
        c.body.addWidget(self.no_model_hint)

        self.cards_layout = QVBoxLayout()
        self.cards_layout.setSpacing(6)
        c.body.addLayout(self.cards_layout)

        self.add_custom_btn = make_button("Add custom model...", variant="secondary", size="small", parent=c)
        self.add_custom_btn.clicked.connect(self._add_custom_model)
        self.del_all_btn = make_button("Delete all models", variant="tertiary", size="small", parent=c)
        self.del_all_btn.clicked.connect(self._delete_all_models)
        actions_holder = QWidget(c)
        actions_fl = FlowLayout(actions_holder, spacing=6)
        actions_fl.addWidget(self.add_custom_btn)
        actions_fl.addWidget(self.del_all_btn)
        c.body.addWidget(actions_holder)
        self.disk_lbl = self._note("Using Calculating... · Real-ESRGAN / BSD 3-Clause", c)
        c.body.addWidget(self.disk_lbl)

    def _set_filter(self, name: str) -> None:
        self._filter = name
        for n, b in self._filter_btns.items():
            b.set_variant("primary" if n == name else "tertiary")
        self.refresh_models()

    def _refresh_catalogue(self) -> None:
        self.refresh_btn.setEnabled(False)
        self.refresh_status_lbl.setText("Checking GitHub for model list...")
        _kind(self.refresh_status_lbl, "secondary")
        self.refresh_status_lbl.setVisible(True)
        run_in_pool(
            we_upscale.sync_remote_catalogue,
            on_done=self._on_catalogue_refreshed,
            on_error=self._on_catalogue_error,
        )

    def _on_catalogue_refreshed(self, source: str) -> None:
        if not shiboken6.isValid(self):
            return
        self.refresh_btn.setEnabled(True)
        if source == "remote":
            self.refresh_status_lbl.setText("Model list updated from GitHub")
            _kind(self.refresh_status_lbl, "ok")
        else:
            self.refresh_status_lbl.setText("Using saved list (offline)")
            _kind(self.refresh_status_lbl, "secondary")
        self.refresh_status_lbl.setVisible(True)
        self._changed()
        self.refresh_models()

    def _on_catalogue_error(self, _err) -> None:
        if not shiboken6.isValid(self):
            return
        self.refresh_btn.setEnabled(True)
        self.refresh_status_lbl.setText("Using saved list (offline)")
        _kind(self.refresh_status_lbl, "warn")
        self.refresh_status_lbl.setVisible(True)
        self.refresh_models()

    def _catalog_items(self) -> list:
        items = [{"id": c["id"], "label": c["label"], "use": c["use"], "weight": c["weight"], "mb": c["mb"],
                  "custom": False} for c in we_upscale.CATALOG]
        for c in we_settings.get("upscaleCustomModels", []) or []:
            name = c.get("name", "")
            items.append({"id": f"custom:{name}", "label": c.get("label", name), "use": "Custom user-supplied model",
                          "weight": "Custom", "mb": "-", "custom": True})
        return items

    def _no_gpu(self) -> bool:
        raw = we_upscale.devices_cached()
        return raw is not None and not raw and not (we_upscale.gpu_names_cached() or [])

    def refresh_models(self) -> None:
        while self.cards_layout.count():
            it = self.cards_layout.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self._bars = {}
        img, vid = we_settings.get("upscaleImageModel", ""), we_settings.get("upscaleVideoModel", "")
        en = bool(we_settings.get("upscaleEnabled", False))
        installed = we_upscale.installed_models() or []
        self.no_model_hint.setVisible(en and not installed)
        if hasattr(self, "del_all_btn"):
            self.del_all_btn.setEnabled(bool(self._downloaded_ids()) and self.active_id is None)
        no_gpu = self._no_gpu()
        for it in self._catalog_items():
            mid = it["id"]
            state = we_upscale.model_state(mid)
            if (self._filter == "Light" and it["weight"] != "Light") or (self._filter == "Heavy" and it["weight"] != "Heavy") \
                    or (self._filter == "Downloaded" and state != "downloaded"):
                continue
            self.cards_layout.addWidget(self._model_card(it, state, mid in (img, vid), no_gpu))
        self.refresh_status()

    def _model_card(self, it: dict, state: str, selected: bool, no_gpu: bool) -> QWidget:
        mid = it["id"]
        card = Card(None, self)
        h = QHBoxLayout()
        h.setSpacing(10)
        left = QVBoxLayout()
        left.setSpacing(2)
        title = QLabel(it["label"], card)
        f = title.font()
        f.setBold(True)
        title.setFont(f)
        title.setWordWrap(True)
        left.addWidget(title)

        badges = QWidget(card)
        fl = FlowLayout(badges, spacing=8)
        b1 = QLabel(f"[{it['weight']} · {it['mb']} MB]", badges)
        b1.setObjectName("secondary")
        fl.addWidget(b1)
        if it["custom"]:
            b2 = QLabel("Your model", badges)
            b2.setObjectName("accentText")
            fl.addWidget(b2)
            ren = make_button("Rename", variant="tertiary", size="small", parent=badges)
            ren.clicked.connect(lambda _=False, m=mid, t=title, ll=left: self._rename_custom(m, t, ll))
            fl.addWidget(ren)
        if selected:
            b3 = QLabel("In use", badges)
            b3.setObjectName("accentText")
            fl.addWidget(b3)
        left.addWidget(badges)
        left.addWidget(self._note(it["use"], card))
        st = QLabel("", card)
        st.setObjectName("secondary")
        st.setWordWrap(True)
        left.addWidget(st)
        bar = GradientProgress(card)
        bar.setVisible(False)
        left.addWidget(bar)
        self._bars[mid] = (bar, st)
        h.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(6)
        if state == "downloaded":
            sel = make_button("Selected" if selected else "Select", variant="primary" if selected else "secondary",
                              size="small", parent=card)
            sel.clicked.connect(lambda _=False, m=mid, b=sel: self._select_menu(m))
            right.addWidget(sel)
            rm = make_button("Remove", variant="tertiary", size="small", parent=card)
            rm.clicked.connect(lambda _=False, m=mid: self._remove_model(m))
            right.addWidget(rm)
        elif self.active_id == mid:
            cb = make_button("Cancel", variant="tertiary", size="small", parent=card)
            cb.clicked.connect(lambda _=False, m=mid: self._cancel_download(m))
            right.addWidget(cb)
            bar.setVisible(True)
            if mid in self._dl_last:
                self._show_progress(mid, *self._dl_last[mid])
        else:
            busy = self.active_id is not None
            db = make_button("Download", variant="secondary", size="small", parent=card)
            db.setEnabled(not (no_gpu or busy))
            if busy:
                db.setToolTip("Another download is currently active")
            db.clicked.connect(lambda _=False, m=mid: self._start_model_download(m))
            right.addWidget(db)
        right.addStretch(1)
        h.addLayout(right)
        card.body.addLayout(h)
        self._apply_state_text(mid)
        return card

    def _apply_state_text(self, mid: str) -> None:
        pair = self._bars.get(mid)
        if not pair:
            return
        text, kind = {
            "downloading": ("Downloading.....", "warn"), "unpacking": ("Unpacking.....", "warn"),
            "error": ("Error ✗", "error"), "done": ("DONE ✓", "ok"),
        }.get(self._dl_state.get(mid, ""), ("", "secondary"))
        pair[1].setText(text)
        _kind(pair[1], kind)

    def _select_menu(self, mid: str) -> None:
        m = QMenu(self)
        m.addAction("Use for pictures", lambda: self._apply_selection(mid, "image"))
        m.addAction("Use for videos", lambda: self._apply_selection(mid, "video"))
        m.addAction("Use for both", lambda: self._apply_selection(mid, "both"))
        m.exec(QCursor.pos())

    def _label_of(self, mid: str) -> str:
        for it in self._catalog_items():
            if it["id"] == mid:
                return it["label"]
        return mid

    def _apply_selection(self, mid: str, target: str) -> None:
        if target in ("image", "both"):
            we_settings.set("upscaleImageModel", mid)
        if target in ("video", "both"):
            we_settings.set("upscaleVideoModel", mid)
        _log(f"Using {self._label_of(mid)} {({'image': 'for pictures', 'video': 'for videos'}).get(target, 'for both')}")
        self._changed()
        self.refresh_models()

    def _remove_model(self, mid: str) -> None:
        if QMessageBox.question(self, "Remove Model", "Delete this model from disk?") != QMessageBox.Yes:
            return
        try:
            we_upscale.remove_model(mid)
        except OSError as e:  # e.g. the file is open in a running conversion
            _log(f"Could not remove {self._label_of(mid)}: {e}", "error")
            QMessageBox.warning(self, "Remove Model",
                                f"Could not delete {self._label_of(mid)}. Close anything using it and try again.\n\n{e}")
        else:
            self._dl_state.pop(mid, None)
            self._dl_last.pop(mid, None)
            _log(f"Removed {self._label_of(mid)}")
        self._changed()
        self.refresh_models()

    @staticmethod
    def _downloaded_ids() -> list:
        """installed_models() leaves out the ultrawide fill (inpaint) model; Delete all must still remove it."""
        ids = [m["id"] for m in we_upscale.installed_models() or []]
        ids += [c["id"] for c in we_upscale.CATALOG
                if c["id"] not in ids and we_upscale.model_state(c["id"]) == "downloaded"]
        return ids

    def _delete_all_models(self) -> None:
        installed = [{"id": mid} for mid in self._downloaded_ids()]
        if not installed or self.active_id is not None:
            return
        n = len(installed)
        try:  # the models folder only, not the engine or FFmpeg
            mdir = we_upscale.models_dir()
            mb = round(sum(f.stat().st_size for f in mdir.iterdir() if f.is_file()) / (1024 * 1024)) if mdir.is_dir() else 0
        except OSError:
            mb = 0
        ans = QMessageBox.question(
            self,
            "Delete all models",
            f"Delete all {n} downloaded models (about {mb} MB)? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        deleted_ids: set[str] = set()
        failed: list[str] = []
        for entry in installed:
            mid = entry["id"]
            try:
                we_upscale.remove_model(mid)
                deleted_ids.add(mid)
            except OSError as exc:  # e.g. the file is open in a running conversion
                failed.append(self._label_of(mid))
                _log(f"Failed to remove {mid}: {exc}", "error")
        if we_settings.get("upscaleImageModel", "") in deleted_ids:
            we_settings.set("upscaleImageModel", "")
        if we_settings.get("upscaleVideoModel", "") in deleted_ids:
            we_settings.set("upscaleVideoModel", "")
        _log(f"Deleted {len(deleted_ids)} model(s)")
        if failed:
            QMessageBox.warning(self, "Delete all models",
                                "Could not delete: " + ", ".join(failed) + ". Close anything using them and try again.")
        self._changed()
        self.refresh_models()

    def _rename_custom(self, mid: str, title: QLabel, left: QVBoxLayout) -> None:
        name, old = mid[len("custom:"):], title.text()
        edit = _RenameEdit(old, self)
        left.replaceWidget(title, edit)
        title.hide()
        edit.setFocus()
        edit.selectAll()
        done = {"v": False}

        def finish(save: bool):
            if done["v"]:
                return
            done["v"] = True
            new = edit.text().strip()
            if save and new and new != old:
                try:
                    we_upscale.rename_custom_model(name, new)
                    _log(f"Renamed model {old} to {new}")
                    self._changed()
                except ValueError as e:
                    QMessageBox.critical(self, "Name not saved", str(e))
            self.refresh_models()

        edit.editingFinished.connect(lambda: finish(True))
        edit.cancelled.connect(lambda: finish(False))

    def _add_custom_model(self) -> None:
        dlg = CustomModelGuideDialog(self)
        if dlg.exec() != dlg.DialogCode.Accepted:
            return
        p = QFileDialog.getExistingDirectory(self, "Select folder with .param and .bin files")
        if not p:
            return
        folder = pathlib.Path(p)
        if not we_upscale.scan_model_folder(folder):
            QMessageBox.critical(self, "No Model Found",
                                 "This folder has no model. A model is two files with the same name: one .param and one .bin.")
            return
        _log(f"Adding models from {folder}")

        def work():
            try:
                self.bus.added.emit(we_upscale.add_custom_model(folder), "", str(folder))
            except Exception as e:  # noqa: BLE001
                self.bus.added.emit([], str(e), str(folder))

        threading.Thread(target=work, daemon=True).start()

    def _on_custom_added(self, names: list, error: str, folder: str) -> None:
        if error:
            _log(f"Could not add models from {folder}: {error}", "error")
            QMessageBox.critical(self, "Model not added", error)
        for n in names:
            self._dl_state[f"custom:{n}"] = "done"
            _log(f"Added custom model {n} from {folder}")
        self._changed()
        self.refresh_models()

    # ------------------------------------------------------------ downloads
    def _start_model_download(self, mid: str) -> None:
        self._start_download(mid, lambda cb, ev: we_upscale.install_model(mid, on_progress=cb, cancel=ev),
                             f"Downloading {self._label_of(mid)}")

    def _start_ffmpeg_download(self) -> None:
        self._start_download("ffmpeg", lambda cb, ev: we_upscale.install_ffmpeg(on_progress=cb, cancel=ev), "Downloading FFmpeg")

    def _start_download(self, mid: str, fn, log_text: str) -> None:
        if self.active_id is not None:
            QMessageBox.information(self, "Download in progress", "Please wait for current download to complete.")
            return
        ev = threading.Event()
        self.active_id, self.active_cancel = mid, ev
        _log(log_text)
        last = [0.0, 0.0]

        def cb(label, done, total):
            frac = (done / total) if total else -1.0
            now = time.time()
            if frac >= 0 and abs(frac - last[1]) < 0.005 and now - last[0] < 0.1:
                return
            last[0] = now
            if frac >= 0:
                last[1] = frac
            self.bus.progress.emit(mid, frac, str(label))

        def work():
            try:
                fn(cb, ev)
                self.bus.done.emit(mid)
            except we_upscale.Cancelled:
                self.bus.cancelled.emit(mid)
            except Exception as e:  # noqa: BLE001
                self.bus.error.emit(mid, str(e))

        threading.Thread(target=work, daemon=True).start()
        self.refresh_models()
        self.refresh_ffmpeg()

    def _cancel_download(self, mid: str) -> None:
        if self.active_cancel is not None and self.active_id == mid:
            self.active_cancel.set()
            self._dl_state.pop(mid, None)
            self._dl_last.pop(mid, None)
            pair = self._bars.get(mid)
            if pair:
                pair[0].setVisible(False)
                self._apply_state_text(mid)
            _log(f"Download cancelled: {'FFmpeg' if mid == 'ffmpeg' else self._label_of(mid)}")

    def _show_progress(self, mid: str, frac: float, text: str) -> None:
        pair = self._bars.get(mid)
        if not pair:
            return
        bar, st = pair
        bar.setVisible(True)
        bar.set_value(max(0.0, frac) * 100)
        pct = f" {int(round(frac * 100))}%" if frac >= 0 else ""
        st.setText(f"{text}{pct}")
        _kind(st, "warn")

    def _on_progress(self, mid: str, frac: float, text: str) -> None:
        if self.active_id != mid or (self.active_cancel is not None and self.active_cancel.is_set()):
            return
        self._dl_last[mid] = (frac, text)
        self._dl_state[mid] = "unpacking" if text.startswith(("Unpacking", "Joining")) else "downloading"
        self._show_progress(mid, frac, text)

    def _finish_dl(self, mid: str, state: str, log_text: str, level: str = "info") -> None:
        self.active_id = self.active_cancel = None
        self._dl_last.pop(mid, None)
        if state:
            self._dl_state[mid] = state
        else:
            self._dl_state.pop(mid, None)
        if log_text:
            _log(log_text, level)
        self._changed()
        self.refresh_all()

    def _on_done(self, mid: str) -> None:
        self._finish_dl(mid, "done", f"Downloaded {'FFmpeg' if mid == 'ffmpeg' else self._label_of(mid)}")

    def _on_error(self, mid: str, err: str) -> None:
        self._finish_dl(mid, "error", f"Download failed: {'FFmpeg' if mid == 'ffmpeg' else self._label_of(mid)}: {err}", "error")

    def _on_cancelled(self, mid: str) -> None:
        if mid and mid != "ffmpeg":
            try:
                we_upscale.remove_model(mid)
            except Exception:
                pass
        self._finish_dl(mid, "", "")

    # ------------------------------------------------------------ card 3: video support
    def _build_video(self, lay) -> None:
        c = self._card("VIDEO SUPPORT", lay)
        self.ff_box = QVBoxLayout()
        self.ff_box.setSpacing(6)
        c.body.addLayout(self.ff_box)

    def refresh_ffmpeg(self) -> None:
        def clear(lay) -> None:
            while lay.count():
                it = lay.takeAt(0)
                if it.widget():
                    it.widget().hide()
                    it.widget().deleteLater()
                elif it.layout():
                    clear(it.layout())
        clear(self.ff_box)
        if we_upscale.ffmpeg():
            self.ff_box.addWidget(self._note("✓ FFmpeg is installed and ready for video upscaling.", self, "ok"))
            row = QHBoxLayout()
            self.ff_remove_btn = make_button("Remove FFmpeg", variant="tertiary", size="small", parent=self)
            self.ff_remove_btn.clicked.connect(self._remove_ffmpeg)
            row.addWidget(self.ff_remove_btn)
            row.addStretch(1)
            self.ff_box.addLayout(row)
            return
        self.ff_box.addWidget(self._note("FFmpeg is needed to upscale video wallpapers (mp4).", self))
        st = QLabel("", self)
        st.setObjectName("secondary")
        st.setWordWrap(True)
        bar = GradientProgress(self)
        bar.setVisible(False)
        self._bars["ffmpeg"] = (bar, st)
        self.ff_box.addWidget(st)
        self.ff_box.addWidget(bar)
        self._apply_state_text("ffmpeg")
        row = QHBoxLayout()
        if self.active_id == "ffmpeg":
            self.ffmpeg_btn = make_button("Cancel", variant="tertiary", size="small", parent=self)
            self.ffmpeg_btn.clicked.connect(lambda: self._cancel_download("ffmpeg"))
            bar.setVisible(True)
            if "ffmpeg" in self._dl_last:
                self._show_progress("ffmpeg", *self._dl_last["ffmpeg"])
        else:
            self.ffmpeg_btn = make_button("Download FFmpeg (75 MB)", variant="primary", size="small", parent=self)
            self.ffmpeg_btn.setEnabled(self.active_id is None)
            self.ffmpeg_btn.clicked.connect(self._start_ffmpeg_download)
        row.addWidget(self.ffmpeg_btn)
        row.addStretch(1)
        self.ff_box.addLayout(row)

    def _remove_ffmpeg(self) -> None:
        if QMessageBox.question(self, "Remove FFmpeg", "Delete FFmpeg from disk?") != QMessageBox.Yes:
            _log("FFmpeg removal cancelled")
            return
        ff_dir = we_upscale.root() / "ffmpeg"
        mb = sum(f.stat().st_size for f in ff_dir.rglob("*") if f.is_file()) / 1e6 if ff_dir.exists() else 0
        we_upscale.remove_ffmpeg()
        if we_upscale.ffmpeg():
            _log(f"FFmpeg folder removed ({mb:.0f} MB), but another FFmpeg is still found on PATH: {we_upscale.ffmpeg()}", "warn")
        elif ff_dir.exists():
            _log("Could not remove FFmpeg: a file is in use. Close other programs and try again.", "error")
        else:
            _log(f"Removed FFmpeg ({mb:.0f} MB freed)")
        self._changed()
        self.refresh_all()

    # ------------------------------------------------------------ card 4: output shape
    def _build_shape(self, lay) -> None:
        c = self._card("OUTPUT SHAPE", lay)
        self._shape_group = QButtonGroup(self)
        cur = we_settings.get("upscaleShapeMode", "cover")
        for mode, text, tip in (
            ("cover", "Fill screen (cover)", "Scales and crops so the entire chosen resolution is filled with no black bars. "
                                             "Crops edges if ratios differ."),
            ("letterbox", "Fit whole image (letterbox)", "Preserves the entire original image without cropping, "
                                                         "adding black bars if ratios differ."),
        ):
            rb = QRadioButton(text, c)
            rb.setChecked(cur == mode)
            self._shape_group.addButton(rb)
            rb.toggled.connect(lambda on, m=mode: on and self._set_shape(m))
            c.body.addWidget(rb)
            c.body.addWidget(self._note(tip, c))

    def _set_shape(self, mode: str) -> None:
        if not self._building:
            we_settings.set("upscaleShapeMode", mode)
            _log(f"Output shape: {mode}")

    # ------------------------------------------------------------ card 5: status
    def _build_status(self, lay) -> None:
        c = self._card("STATUS", lay)
        self.status_btn = make_button("+ Details", variant="tertiary", size="small", parent=c)
        self.status_btn.clicked.connect(self._toggle_status)
        row = QHBoxLayout()
        row.addWidget(self.status_btn)
        row.addStretch(1)
        c.body.addLayout(row)

        self.status_box = QWidget(c)
        self.status_box.setVisible(False)
        v = QVBoxLayout(self.status_box)
        v.setContentsMargins(0, 4, 0, 0)
        v.setSpacing(4)
        self.st_engine = self._note("Engine: checking...", self.status_box, "caption")
        self.st_dev = self._note("Graphics card: checking...", self.status_box, "caption")
        self.st_models = self._note("Models: checking...", self.status_box, "caption")
        self.st_ffmpeg = self._note("Video support: checking...", self.status_box, "caption")
        for w in (self.st_engine, self.st_dev, self.st_models, self.st_ffmpeg):
            v.addWidget(w)

        self.unfixed_box = QWidget(self.status_box)
        ub = QVBoxLayout(self.unfixed_box)
        ub.setContentsMargins(0, 0, 0, 0)
        self.unfixed_lbl = self._note("", self.unfixed_box, "warn")
        ub.addWidget(self.unfixed_lbl)
        self.review_btn = make_button("Review...", variant="secondary", size="small", parent=self.unfixed_box)
        self.review_btn.clicked.connect(self._review_unfixed)
        r2 = QHBoxLayout()
        r2.addWidget(self.review_btn)
        r2.addStretch(1)
        ub.addLayout(r2)
        v.addWidget(self.unfixed_box)

        trow = QWidget(self.status_box)
        tf = FlowLayout(trow, spacing=10)
        self.test_btn = make_button("Test upscaler", variant="secondary", size="small", parent=trow)
        self.test_btn.clicked.connect(self._run_test)
        tf.addWidget(self.test_btn)
        v.addWidget(trow)
        self.test_lbl = self._note("", self.status_box, "secondary")
        v.addWidget(self.test_lbl)
        c.body.addWidget(self.status_box)

    def _toggle_status(self) -> None:
        show = not self.status_box.isVisible()
        self.status_box.setVisible(show)
        self.status_btn.setText(("- " if show else "+ ") + "Details")

    def _hw_tip(self) -> tuple:
        raw, names = we_upscale.devices_cached(), we_upscale.gpu_names_cached() or []
        if raw is None and not names:
            return "Checking graphics cards...", "secondary"
        devs = raw or []
        if not devs and not names:
            return "No compatible graphics card found. AI upscaling is unavailable on this PC.", "warn"
        raw_names = [d[1] for d in devs] if devs else names
        weak = ("intel", "radeon(tm) graphics", "uhd", "iris", "virtual")
        if any(not any(w in n.lower() for w in weak) for n in raw_names):
            return "Your graphics card can run every model. Heavy models give the most detail.", "secondary"
        return "Your PC has built-in graphics. Light models will be much faster.", "secondary"

    def refresh_status(self) -> None:
        tip, kind = self._hw_tip()
        self.hw_tip_lbl.setText(tip)
        _kind(self.hw_tip_lbl, kind)
        eng = we_upscale.engine_ready()
        self.st_engine.setText(f"Engine: {'Installed' if eng else 'Not installed'}")
        _kind(self.st_engine, "ok" if eng else "secondary")
        raw, names = we_upscale.devices_cached(), we_upscale.gpu_names_cached() or []
        devs = raw or []
        if raw is None:
            self.st_dev.setText("Graphics card: Checking graphics cards...")
            _kind(self.st_dev, "secondary")
        elif eng and devs:
            self.st_dev.setText("Graphics card: " + ", ".join(d[1] for d in devs))
            _kind(self.st_dev, "caption")
        elif not eng and names:
            self.st_dev.setText("Graphics card: " + ", ".join(names) + " (confirmed after the first model download)")
            _kind(self.st_dev, "secondary")
        else:
            self.st_dev.setText("Graphics card: none found. AI upscaling is unavailable on this PC.")
            _kind(self.st_dev, "warn")
        self.enable_cb.setEnabled(not self._no_gpu())

        img, vid = we_settings.get("upscaleImageModel", ""), we_settings.get("upscaleVideoModel", "")
        img_l = "no model selected"
        vid_l = "same as pictures" if not vid or vid == img else "no model selected"
        for m in we_upscale.installed_models():
            lbl = m.get("label") or m.get("name") or m.get("id", "")
            if m.get("id") == img:
                img_l = lbl
            if vid and m.get("id") == vid:
                vid_l = lbl
        self.st_models.setText(f"Pictures: {img_l}  ·  Videos: {vid_l}")
        ff = bool(we_upscale.ffmpeg())
        self.st_ffmpeg.setText(f"Video support: {'Installed' if ff else 'Not installed'}")
        _kind(self.st_ffmpeg, "ok" if ff else "secondary")

        fails = load_upscale_failures()
        pics = sum(len(e) for e in fails.values())
        self.unfixed_box.setVisible(pics > 0)
        if pics:
            self.unfixed_lbl.setText(f"{pics} picture(s) in {len(fails)} wallpaper(s) were not upscaled.")
        run_in_pool(we_upscale.disk_usage_mb, on_done=self._set_disk)

    def _set_disk(self, mb) -> None:
        if shiboken6.isValid(self.disk_lbl):      # the window may have been closed while the size was computed
            self.disk_lbl.setText(f"Using {mb} MB · Real-ESRGAN / BSD 3-Clause")

    def refresh_all(self) -> None:
        was, self._building = self._building, True
        self._sync_device_combo()
        self._building = was
        self.refresh_models()
        self.refresh_ffmpeg()

    def _review_unfixed(self) -> None:
        from weq.dialogs import UpscaleFailuresWindow
        self._fail_win = UpscaleFailuresWindow(self.window(), failures=load_upscale_failures())
        self._fail_win.show()

    # ------------------------------------------------------------ test
    def _run_test(self) -> None:
        if not we_upscale.engine_ready():
            self.test_lbl.setText("Engine not installed")
            _kind(self.test_lbl, "error")
            return
        self.test_btn.setEnabled(False)
        self.test_lbl.setText("Running test...")
        _kind(self.test_lbl, "secondary")

        def work():
            inp = we_upscale.root() / "engine" / "input.jpg"
            if not inp.is_file():
                dev = pathlib.Path(os.environ.get("APPDATA", "")) / "WallEngine" / "upscaler" / "realesrgan" / "input.jpg"
                inp = dev if dev.is_file() else inp
            if not inp.is_file():
                self.bus.tested.emit(False, "Missing test input image")
                return
            try:
                from PIL import Image
                t0 = time.time()
                with Image.open(inp) as im:
                    we_upscale.upscale_image(im, 2.0)
                dur = time.time() - t0
                devs = we_upscale.devices(refresh=True)
                chosen = [d.strip() for d in str(we_settings.get("upscaleDevice", "auto")).split(",")]
                names = [n for i, n in devs if i in chosen]
                self.bus.tested.emit(True, f"Working: {dur:.1f} s on {' + '.join(names) if names else 'automatic graphics card'}")
            except Exception as e:  # noqa: BLE001
                self.bus.tested.emit(False, f"Test failed: {e}")

        threading.Thread(target=work, daemon=True).start()

    def _on_tested(self, ok: bool, text: str) -> None:
        self.test_btn.setEnabled(True)
        self.test_lbl.setText(text)
        _kind(self.test_lbl, "ok" if ok else "error")
        _log(f"Engine test {'passed' if ok else 'failed'}: {text}", "info" if ok else "error")
        self.refresh_all()
