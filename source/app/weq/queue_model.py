"""Queue model + delegate. Rules ported from the Tk app (_make_item, add_to_queue, remake_item)."""
from __future__ import annotations

import json
import pathlib

from PySide6.QtCore import QAbstractListModel, QEvent, QModelIndex, QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

import we_convert
import we_settings
from weq import log as wlog
from weq import theme
from weq.widgets.shape_button import shape_path
from weq.workers import has_onnxruntime, load_thumb, run_in_pool

ITEM_ROLE = Qt.UserRole + 1
FINISHED = ("done", "failed", "skipped")
WF_LABELS = {"crop": "Crop", "stretch": "Stretch to fill", "ai": "AI fill"}


def _pkg_scene_wh(pkg: pathlib.Path):
    """(width, height) from scene.json inside a scene.pkg, reading only the header and that one file. None if unreadable."""
    import struct
    try:
        with open(pkg, "rb") as f:
            def rstr():
                return f.read(struct.unpack("<I", f.read(4))[0]).decode("utf-8", "replace")
            if not rstr().startswith("PKGV"):
                return None
            entries = []
            for _ in range(struct.unpack("<I", f.read(4))[0]):
                name = rstr()
                off, size = struct.unpack("<II", f.read(8))
                entries.append((name, off, size))
            base = f.tell()
            for name, off, size in entries:
                if name == "scene.json":
                    f.seek(base + off)
                    op = json.loads(f.read(size).decode("utf-8-sig"))["general"]["orthogonalprojection"]
                    return int(op["width"]), int(op["height"])
    except Exception:
        pass
    return None


def _folder_mb(p: pathlib.Path) -> float:
    try:
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1e6
    except Exception:
        return 0.0


class QueueModel(QAbstractListModel):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list[dict] = []
        self.busy = False

    # -- model API
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._items)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._items)):
            return None
        it = self._items[index.row()]
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            return it.get("title", "")
        if role == ITEM_ROLE:
            return it
        return None

    def items(self) -> list[dict]:
        return self._items

    def set_busy(self, busy: bool):
        self.busy = bool(busy)
        if self._items:
            self.dataChanged.emit(self.index(0), self.index(len(self._items) - 1))

    def _touch(self, row: int):
        if 0 <= row < len(self._items):
            i = self.index(row)
            self.dataChanged.emit(i, i)
        self.changed.emit()

    # -- building an item (light, sync) + slow parts in the pool
    def _make_item(self, path):
        p = pathlib.Path(path)
        if p.is_file():
            p = p.parent
        p = p.resolve()
        pj_file = p / "project.json"
        try:
            pj = json.loads(pj_file.read_text(encoding="utf-8-sig"))
        except Exception:
            wlog.log(f"Not a wallpaper folder: {p}", source="Home")
            return None
        wtype = str(pj.get("type", "scene")).lower()
        try:
            is_editable = p.is_relative_to(we_convert.get_projects_dir().resolve())
        except Exception:
            is_editable = False
        res_str, scene_wh = "", None
        if (p / "scene.json").exists():
            try:
                op = json.loads((p / "scene.json").read_text(encoding="utf-8-sig"))["general"]["orthogonalprojection"]
                scene_wh = (int(op["width"]), int(op["height"]))
                res_str = f"{scene_wh[0]}×{scene_wh[1]}"
            except Exception:
                pass
        wf = we_settings.get("wideFillDefault", "crop")
        if wf not in WF_LABELS or (wf == "ai" and not has_onnxruntime()):
            wf = "crop"
        return {
            "path": str(p), "title": pj.get("title", p.name), "type": wtype, "mb": 0.0,
            "wid": p.name if p.name.isdigit() else None, "state": "pending", "error": "", "out_path": "",
            "thumb": None, "is_editable": is_editable, "res": res_str, "scene_wh": scene_wh,
            "wide_fill": wf if wtype == "scene" else "crop", "pct": 0.0, "_pj": pj,
        }

    def _load_slow(self, item: dict):
        path = pathlib.Path(item["path"])

        def work():
            mb = _folder_mb(path)
            img = None
            for n in ("preview.jpg", "preview.gif", "preview.png"):
                if (path / n).exists():
                    img = load_thumb(path / n, 48)
                    if img is not None:
                        break
            vres = ""
            if not item["res"] and (path / "scene.pkg").is_file():     # packed scene: size is inside the pkg
                wh = _pkg_scene_wh(path / "scene.pkg")
                if wh:
                    vres = f"{wh[0]}×{wh[1]}"
            if item["type"] == "video" and not item["res"]:
                try:
                    import we_upscale
                    if we_upscale.ffmpeg():
                        vf = path / item["_pj"].get("file", "")
                        if vf.is_file():
                            vi = we_upscale.video_info(vf)
                            vres = f"{vi['width']}×{vi['height']}"
                except Exception:
                    pass
            return mb, img, vres

        def done(res):
            mb, img, vres = res
            item["mb"] = mb
            if img is not None:
                item["thumb"] = QPixmap.fromImage(img)
            if vres:
                item["res"] = vres
            if item in self._items:
                self._touch(self._items.index(item))

        run_in_pool(work, on_done=done)

    # -- public operations
    def add_paths(self, paths: list[str]) -> int:
        added = skipped = 0
        for path in paths:
            if self._add_one(path):
                added += 1
            else:
                skipped += 1
        if len(paths) > 1:
            wlog.log(f"Dropped {len(paths)} folder(s): {added} added, {skipped} skipped"
                     + (" (already queued or invalid)" if skipped else ""), source="Home")
        return added

    def _add_one(self, path) -> bool:
        item = self._make_item(path)
        if not item:
            return False
        for row, ex in enumerate(self._items):
            if ex.get("path") != item["path"]:
                continue
            st = ex.get("state", "pending")
            title = ex.get("title") or item["title"]
            if st in FINISHED:
                self._items[row] = item
                wlog.log(f"Added {title} again: it will be converted again with your current settings", source="Home")
                self._load_slow(item)
                self._touch(row)
                return True
            if st == "running":
                wlog.log(f"{title} is being converted right now", source="Home")
            else:
                wlog.log(f"{title} is already in the queue", source="Home")
            return False
        self.beginInsertRows(QModelIndex(), len(self._items), len(self._items))
        self._items.append(item)
        self.endInsertRows()
        wlog.log(f"Added {item['title']} to the queue", source="Home")
        self._load_slow(item)
        self.changed.emit()
        return True

    def remove(self, row: int):
        if self.busy or not (0 <= row < len(self._items)):
            return
        title = self._items[row].get("title", "")
        self.beginRemoveRows(QModelIndex(), row, row)
        self._items.pop(row)
        self.endRemoveRows()
        wlog.log(f"Removed {title} from the queue", source="Home")
        self.changed.emit()

    def remake(self, row: int):
        if self.busy or not (0 <= row < len(self._items)):
            return
        it = self._items[row]
        it.update(state="pending", error="", out_path="", out_res="", pct=0.0)
        it.pop("upscale_failed", None)
        wlog.log(f"Remake: {it.get('title', 'Wallpaper')} will be converted again with your current settings", source="Home")
        self._touch(row)

    def clear(self):
        if self.busy:
            return
        n = len(self._items)
        self.beginResetModel()
        self._items.clear()
        self.endResetModel()
        wlog.log(f"Cleared the queue ({n} items)", source="Home")
        self.changed.emit()

    def clear_finished(self):
        if self.busy:
            return
        keep = [it for it in self._items if it.get("state") != "done"]
        n = len(self._items) - len(keep)
        self.beginResetModel()
        self._items[:] = keep
        self.endResetModel()
        wlog.log(f"Cleared {n} finished items", source="Home")
        self.changed.emit()

    def set_wide_fill(self, row: int, mode: str):
        if 0 <= row < len(self._items) and mode in WF_LABELS:
            it = self._items[row]
            if it.get("type") != "scene":
                return
            it["wide_fill"] = mode
            wlog.log(f"{it.get('title', '')}: wide fill set to {WF_LABELS[mode]}", source="Home")
            self._touch(row)

    def set_state(self, row: int, state: str, **fields):
        if 0 <= row < len(self._items):
            self._items[row]["state"] = state
            self._items[row].update(fields)
            self._touch(row)

    # -- wiring to ConvertRunner (all calls arrive on the UI thread through queued signals)
    def attach_runner(self, runner):
        runner.item_started.connect(lambda r: self.set_state(r, "running", pct=0.0, error=""))
        runner.progress.connect(self._on_progress)
        runner.item_done.connect(lambda r, out: self.set_state(r, "done", out_path=out, error="", pct=100.0))
        runner.item_failed.connect(lambda r, e: self.set_state(r, "failed", error=e))
        runner.item_skipped.connect(lambda r, why: self.set_state(r, "skipped", error=why))
        runner.item_report.connect(lambda r, rep: self._set_fields(r, upscale_failed=list((rep or {}).get("upscale_failed", []))))
        runner.all_done.connect(lambda ok, bad: self.set_busy(False))

    def _set_fields(self, row, **f):
        if 0 <= row < len(self._items):
            self._items[row].update(f)
            self._touch(row)

    def _on_progress(self, row, overall_pct, text):
        # per-row pct: overall includes finished rows, so keep the raw overall value for the footer and show it on the row
        self._set_fields(row, pct=overall_pct)


# ====================================================================== delegate
class QueueDelegate(QStyledItemDelegate):
    remove_clicked = Signal(int)
    remake_clicked = Signal(int)
    state_clicked = Signal(int)
    open_clicked = Signal(int)
    wide_fill_clicked = Signal(int, QPoint)       # row, global position for a menu
    fail_tag_clicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover = (-1, "")

    # -- geometry
    def _metrics(self, option):
        t = theme.tokens()
        fm = QFontMetrics(option.font)
        thumb = max(48, fm.height() * 3)
        pad = t.space2
        return t, fm, thumb, pad

    def sizeHint(self, option, index):
        t, fm, thumb, pad = self._metrics(option)
        return QSize(100, thumb + 2 * pad + 4)

    def _layout(self, option, item, busy):
        t, fm, thumb, pad = self._metrics(option)
        r = option.rect.adjusted(2, 2, -2, -2)
        L = {"row": r}
        L["thumb"] = QRect(r.left() + pad, r.top() + (r.height() - thumb) // 2, thumb, thumb)
        right = r.right() - pad
        cap = QFontMetrics(option.font)

        def take(w):
            nonlocal right
            rect = QRect(right - w, r.top() + (r.height() - cap.height() - 2 * t.space1) // 2, w, cap.height() + 2 * t.space1)
            right -= w + pad
            return rect

        L["remove"] = take(cap.horizontalAdvance("✕") + 2 * t.space2)
        st = item.get("state", "pending")
        if st in FINISHED:
            L["remake"] = take(cap.horizontalAdvance("Remake") + 2 * t.space2)
        L["state"] = take(cap.horizontalAdvance(self.state_text(item)[0]) + 2 * t.space2)
        if item.get("upscale_failed"):
            L["fail"] = take(cap.horizontalAdvance(f"⚠ {len(item['upscale_failed'])} not upscaled") + pad)
        text_left = L["thumb"].right() + pad * 2
        L["text"] = QRect(text_left, r.top() + pad, max(20, right - text_left), r.height() - 2 * pad)
        line = fm.height() + 2
        L["title"] = QRect(L["text"].left(), L["text"].top(), L["text"].width(), line)
        sub_y = L["title"].bottom() + 4
        x = L["text"].left()
        meta = self.meta_text(item)
        mw = min(fm.horizontalAdvance(meta) + 6, L["text"].width())
        L["meta"] = QRect(x, sub_y, mw, line)
        x += mw + pad
        if st == "done" and item.get("out_path"):
            w = fm.horizontalAdvance("Open folder")
            L["open"] = QRect(x, sub_y, w, line)
            x += w + pad
        if item.get("type") == "scene":
            lab = WF_LABELS.get(item.get("wide_fill", "crop"), "Crop") + " ▾"
            w = fm.horizontalAdvance(lab) + 2 * t.space2
            if x + w <= L["text"].right():
                L["wf"] = QRect(x, sub_y - 2, w, line + 4)
        return L

    @staticmethod
    def meta_text(item) -> str:
        if item.get("is_editable"):
            return "Already editable · will be updated in place"
        res = f"{item['res']} · " if item.get("res") else ""
        if item.get("state") == "done":
            out_res = item.get("out_res") or item.get("res", "")
            return f"Done · {out_res + ' · ' if out_res else ''}{item.get('mb', 0.0):.1f} MB"
        return f"{str(item.get('type', 'scene')).capitalize()} · {res}{item.get('mb', 0.0):.1f} MB"

    @staticmethod
    def state_text(item):
        st = item.get("state", "pending")
        if st == "running":
            pct = item.get("pct", 0.0)
            return (f"› Working {pct:.0f}%" if pct > 0 else "› Working"), "accent"
        return {"done": ("✓ Done", "success"), "failed": ("✕ Failed", "danger"),
                "skipped": ("· Skipped", "warning")}.get(st, ("· Pending", "textSecondary"))

    # -- painting
    def paint(self, painter: QPainter, option, index):
        item = index.data(ITEM_ROLE)
        if not item:
            return
        model = index.model()
        busy = getattr(model, "busy", False)
        t, fm, thumb, pad = self._metrics(option)
        L = self._layout(option, item, busy)
        sel = bool(option.state & QStyle.State_Selected)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        path = shape_path(QRectF(L["row"]), t, t.radiusS)
        painter.setPen(QPen(QColor(t.accent if sel else t.border), t.borderWidth))
        painter.setBrush(QColor(t.surfaceVariant if sel else t.card))
        painter.drawPath(path)
        # thumbnail
        pm = item.get("thumb")
        if pm is not None:
            painter.drawPixmap(L["thumb"], pm.scaled(L["thumb"].size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
        else:
            painter.setPen(QPen(QColor(t.border), 1))
            painter.setBrush(QColor(t.surface))
            painter.drawRect(L["thumb"])
            painter.setPen(QColor(t.textSecondary))
            painter.drawText(L["thumb"], Qt.AlignCenter, str(item.get("type", "scene"))[:4].upper())
        # title (bold, elided) + meta
        bold = painter.font()
        bold.setBold(True)
        painter.setFont(bold)
        painter.setPen(QColor(t.text))
        marker = "▸ " if sel else ""
        painter.drawText(L["title"], Qt.AlignLeft | Qt.AlignVCenter,
                         QFontMetrics(bold).elidedText(marker + str(item.get("title", "")), Qt.ElideRight, L["title"].width()))
        painter.setFont(option.font)
        painter.setPen(QColor(t.textSecondary))
        painter.drawText(L["meta"], Qt.AlignLeft | Qt.AlignVCenter,
                         fm.elidedText(self.meta_text(item), Qt.ElideRight, L["meta"].width()))
        hov_row, hov_part = self._hover
        if "open" in L:
            painter.setPen(QColor(t.accentHover if (hov_row == index.row() and hov_part == "open") else t.accent))
            painter.drawText(L["open"], Qt.AlignLeft | Qt.AlignVCenter, "Open folder")
        if "wf" in L:
            enabled = not busy
            painter.setPen(QPen(QColor(t.border), 1))
            painter.setBrush(QColor(t.surface))
            painter.drawRoundedRect(QRectF(L["wf"]), min(t.radiusS, 4), min(t.radiusS, 4))
            painter.setPen(QColor(t.text if enabled else t.textDisabled))
            painter.drawText(L["wf"], Qt.AlignCenter, WF_LABELS.get(item.get("wide_fill", "crop"), "Crop") + " ▾")
        # state pill
        txt, col = self.state_text(item)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(t.surfaceVariant if not sel else t.surface))
        painter.drawRoundedRect(QRectF(L["state"]), min(t.radiusS, 6), min(t.radiusS, 6))
        painter.setPen(QColor(getattr(t, col)))
        painter.drawText(L["state"], Qt.AlignCenter, txt)
        if "fail" in L:
            painter.setPen(QColor(t.warning))
            painter.drawText(L["fail"], Qt.AlignCenter, f"⚠ {len(item['upscale_failed'])} not upscaled")
        for key, label in (("remake", "Remake"), ("remove", "✕")):
            if key in L:
                hov = hov_row == index.row() and hov_part == key and not busy
                if hov:
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(t.accent10))
                    painter.drawRoundedRect(QRectF(L[key]), min(t.radiusS, 6), min(t.radiusS, 6))
                painter.setPen(QColor(t.textDisabled if busy else t.accent))
                painter.drawText(L[key], Qt.AlignCenter, label)
        painter.restore()

    # -- mouse
    def _hit(self, option, item, busy, pos):
        L = self._layout(option, item, busy)
        for key in ("remove", "remake", "wf", "fail", "open", "state"):
            if key in L and L[key].contains(pos):
                return key
        return ""

    def editorEvent(self, event, model, option, index):
        item = index.data(ITEM_ROLE)
        if not item:
            return False
        busy = getattr(model, "busy", False)
        if event.type() == QEvent.MouseMove:
            part = self._hit(option, item, busy, event.position().toPoint())
            if self._hover != (index.row(), part):
                self._hover = (index.row(), part)
                view = option.widget
                if view is not None:
                    view.viewport().update()
            return False
        if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            part = self._hit(option, item, busy, event.position().toPoint())
            row = index.row()
            if part == "remove" and not busy:
                self.remove_clicked.emit(row)
                return True
            if part == "remake" and not busy:
                self.remake_clicked.emit(row)
                return True
            if part == "wf" and not busy:
                self.wide_fill_clicked.emit(row, event.globalPosition().toPoint())
                return True
            if part == "state":
                self.state_clicked.emit(row)
                return True
            if part == "open":
                self.open_clicked.emit(row)
                return True
            if part == "fail":
                self.fail_tag_clicked.emit(row)
                return True
        return False
