"""Settings > Appearance tab, same controls as the Tk app (we_gui.mount_appearance_ui).

Colours are shown as colour squares (not names), in three separate blocks: Background, Primary Accent,
Secondary Accent (ALT), plus a "Customise colours" table with every role. A click applies at once.
All theme edits go through weq.theme so the whole app restyles and theme.json is saved (debounced).
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget,
)

import we_theme
from weq import theme
from weq.widgets import Card, GradientSlider, PresetTile
from weq.widgets.colors import ColorRow, ColorSwatch, FlowLayout, SwatchGrid, clean_hex
from weq.widgets.simple import GradientProgress, make_button, show_toast

ROLE_GROUPS = [   # same groups and labels as the Tk role table
    ("Accents", [("accent", "Primary Accent"), ("accentAlt", "Secondary Accent")]),
    ("Surfaces", [("background", "Page Background"), ("surface", "Surface"), ("surfaceVariant", "Surface Variant"), ("card", "Card")]),
    ("Lines", [("border", "Card Border"), ("borderGlow", "Border Glow"), ("divider", "Divider"), ("grid", "Grid Background Lines"), ("beam", "CRT Scan Beam")]),
    ("Status", [("success", "Success"), ("warning", "Warning"), ("danger", "Danger"), ("info", "Info")]),
    ("Text", [("text", "Primary Text"), ("textSecondary", "Muted Text"), ("textDisabled", "Disabled Text"), ("onAccent", "Text on Accent")]),
]
STYLE_NAMES = {"CYBERPUNK": "Cyberpunk", "ONE_UI": "One UI"}
MODE_NAMES = {"SYSTEM": "System", "DARK": "Dark", "LIGHT": "Light"}


def preset_label(pid: str, pdata: dict) -> str:
    """Tile text that always names the style: 'One UI · Tokyo Night', 'Cyberpunk · Matrix'."""
    name = pdata.get("name") or pid.replace("_", " ").title()
    style = STYLE_NAMES.get(pdata.get("style"), "")
    if not style or name.lower().startswith(style.lower()):
        return name
    return f"{style} · {name}"


class _PresetGrid(QWidget):
    """Preset tiles in 2 / 3 / 4 columns depending on the width (same breakpoints as Tk)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(8)
        self._tiles: list = []
        self._cols = 0

    def set_tiles(self, tiles):
        self._tiles = list(tiles)
        self._cols = 0
        self._layout()

    def _layout(self):
        w = self.width()
        cols = 4 if w >= 700 else (3 if w >= 440 else 2)
        if cols == self._cols:
            return
        self._cols = cols
        for t in self._tiles:
            self._grid.removeWidget(t)
        for c in range(4):
            self._grid.setColumnStretch(c, 1 if c < cols else 0)
        for i, t in enumerate(self._tiles):
            self._grid.addWidget(t, i // cols, i % cols)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._layout()


class _ThemeTab(QWidget):
    """Shared theme-editing, card, slider, and combo helpers for Appearance and Animations tabs."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._building = True

    @staticmethod
    def _edit(fn, custom: bool = True) -> None:
        d = copy.deepcopy(theme.theme_data())
        fn(d)
        if custom:
            d["presetId"] = "custom"
        theme.apply(d)

    def _set_key(self, key, value, custom: bool = False) -> None:
        if self._building or theme.theme_data().get(key) == value:
            return
        self._edit(lambda d: d.__setitem__(key, value), custom=custom)

    def _card(self, title: str, lay) -> Card:
        c = Card(title, self)
        lay.addWidget(c)
        return c

    def _caption(self, text: str, parent) -> QLabel:
        lb = QLabel(text, parent)
        lb.setObjectName("caption")
        lb.setWordWrap(True)
        return lb

    def _pair(self, parent, flow, label: str, items, key: str) -> QComboBox:
        """label + combo kept together as one flow item. items: dict value -> shown text (or list of str)."""
        w = QWidget(parent)
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.addWidget(QLabel(label, w))
        cb = QComboBox(w)
        if isinstance(items, dict):
            for val, shown in items.items():
                cb.addItem(shown, val)
        else:
            for val in items:
                cb.addItem(val, val)
        cb.currentIndexChanged.connect(lambda _i, k=key, b=cb: self._set_key(k, b.currentData()))
        h.addWidget(cb)
        flow.addWidget(w)
        return cb

    def _add_slider(self, c: Card, key: str, text: str, mn: float, mx: float, step: float, fmt: str, label_sample: str) -> None:
        row = QHBoxLayout()
        lb = QLabel("", c)
        lb.setMinimumWidth(self.fontMetrics().horizontalAdvance(label_sample) + 6)
        row.addWidget(lb)
        sl = GradientSlider(mn, mx, step, c)
        row.addWidget(sl, 1)
        sl.valueChangedLive.connect(lambda v, k=key, l=lb, t=text, f=fmt: self._slider_live(k, v, l, t, f))
        self._sliders[key] = (sl, lb, text, fmt)
        c.body.addLayout(row)

    def _slider_live(self, key, v, label, text, fmt) -> None:
        label.setText(f"{text}: {fmt.format(v)}")
        if not self._building:
            theme.apply_live(key, round(float(v), 1) if key == "cornerFactor" else int(v))

    @staticmethod
    def _select(cb: QComboBox, value) -> None:
        i = cb.findData(value)
        if i >= 0 and i != cb.currentIndex():
            with QSignalBlocker(cb):
                cb.setCurrentIndex(i)


class AppearanceTab(_ThemeTab):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(10)
        self._labels: list = []          # (QLabel, text) re-cased on theme change
        self._build_preview(lay)
        self._build_theme(lay)
        self._build_colours(lay)
        self._build_look(lay)
        self._build_io(lay)
        lay.addStretch(1)
        self._building = False
        theme.bus.theme_changed.connect(self._sync)
        self._sync()

    # ------------------------------------------------------------ theme editing
    @staticmethod
    def _edit(fn, custom: bool = True) -> None:
        d = copy.deepcopy(theme.theme_data())
        fn(d)
        if custom:
            d["presetId"] = "custom"
        theme.apply(d)

    def _set_key(self, key, value, custom: bool = False) -> None:
        if self._building or theme.theme_data().get(key) == value:
            return
        self._edit(lambda d: d.__setitem__(key, value), custom=custom)

    def _set_accent(self, name: str, hex_code: str) -> None:
        def f(d):
            d["accent"] = name
            d["accentHex"] = hex_code
        self._edit(f)

    def _set_role(self, role: str, hex_code: str) -> None:
        hx = clean_hex(hex_code)
        if hx:
            self._edit(lambda d: d.setdefault("roles", {}).__setitem__(role, hx))

    # card/surface shades follow a picked background; a preset's grey cards would otherwise stay on top of it
    _BG_FAMILY = (("surface", 0.04), ("card", 0.07), ("surfaceVariant", 0.11))

    def _set_background(self, hex_code: str) -> None:
        hx = clean_hex(hex_code)
        if not hx:
            return
        lift = theme.tokens().text

        def f(d):
            roles = d.setdefault("roles", {})
            roles["background"] = hx
            for role, amount in self._BG_FAMILY:
                roles[role] = we_theme.blend(lift, hx, amount)
        self._edit(f)

    def _reset_role(self, role: str) -> None:
        def f(d):
            roles = d.setdefault("roles", {})
            roles.pop(role, None)
            if role == "background":
                for r, _ in self._BG_FAMILY:
                    roles.pop(r, None)
        self._edit(f)

    def _reset_all_roles(self) -> None:
        self._edit(lambda d: d.__setitem__("roles", {}))

    def _apply_preset(self, pid: str) -> None:
        pdata = copy.deepcopy(we_theme.PRESETS.get(pid) or {})
        if not pdata:
            return
        pdata.pop("name", None)

        def f(d):
            d.update(pdata)
            d["presetId"] = pid
        self._edit(f, custom=False)

    # ------------------------------------------------------------ cards
    def _card(self, title: str, lay) -> Card:
        c = Card(title, self)
        lay.addWidget(c)
        return c

    def _caption(self, text: str, parent) -> QLabel:
        lb = QLabel(text, parent)
        lb.setObjectName("caption")
        lb.setWordWrap(True)
        return lb

    def _build_preview(self, lay) -> None:
        c = self._card("LIVE PREVIEW", lay)
        holder = QWidget(c)
        fl = FlowLayout(holder, spacing=8)
        fl.addWidget(make_button("Primary button", variant="primary", parent=holder))
        fl.addWidget(make_button("Secondary button", variant="secondary", parent=holder))
        c.body.addWidget(holder)
        c.body.addWidget(QLineEdit("Sample input", c))
        bar = GradientProgress(c)
        bar.set_value(65)
        c.body.addWidget(bar)
        row = QHBoxLayout()
        st = QLabel("Converting 12 / 18", c)
        st.setObjectName("secondary")
        st.setWordWrap(True)
        row.addWidget(st, 1)
        alt = QLabel("ALT", c)
        alt.setObjectName("accentText")
        row.addWidget(alt)
        ok = QLabel("VERIFIED", c)
        ok.setObjectName("ok")
        row.addWidget(ok)
        c.body.addLayout(row)

    def _build_theme(self, lay) -> None:
        c = self._card("THEME", lay)
        self._preset_tiles = []
        self._preset_grid = _PresetGrid(c)
        for pid, pdata in (we_theme.PRESETS or {}).items():
            pt = we_theme.resolve_tokens({k: v for k, v in pdata.items() if k != "name"})
            tile = PresetTile(preset_label(pid, pdata), (pt.background, pt.accent, pt.accentAlt), self._preset_grid)
            tile._pid = pid
            tile.clicked.connect(lambda k=pid: self._apply_preset(k))
            self._preset_tiles.append(tile)
        self._preset_grid.set_tiles(self._preset_tiles)
        c.body.addWidget(self._preset_grid)

        holder = QWidget(c)
        fl = FlowLayout(holder, spacing=16)
        self.style_cb = self._pair(holder, fl, "Style:", STYLE_NAMES, "style")
        self.mode_cb = self._pair(holder, fl, "Mode:", MODE_NAMES, "mode")
        c.body.addWidget(holder)

    def _pair(self, parent, flow, label: str, items, key: str) -> QComboBox:
        """label + combo kept together as one flow item. items: dict value -> shown text (or list of str)."""
        w = QWidget(parent)
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.addWidget(QLabel(label, w))
        cb = QComboBox(w)
        if isinstance(items, dict):
            for val, shown in items.items():
                cb.addItem(shown, val)
        else:
            for val in items:
                cb.addItem(val, val)
        cb.currentIndexChanged.connect(lambda _i, k=key, b=cb: self._set_key(k, b.currentData()))
        h.addWidget(cb)
        flow.addWidget(w)
        return cb

    def _build_colours(self, lay) -> None:
        c = self._card("COLOURS", lay)
        b = c.body

        # 1. Background
        self.bg_grid = SwatchGrid(c)
        self.bg_grid.picked.connect(self._set_background)
        b.addWidget(self.bg_grid)
        self.bg_row = ColorRow("Background (BG)", "Apply", True, c)
        self.bg_row.picked.connect(self._set_background)
        self.bg_row.applied.connect(self._set_background)
        self.bg_row.reset.connect(lambda: self._reset_role("background"))
        b.addWidget(self.bg_row)

        # 2. Primary accent
        b.addWidget(self._caption("Primary Accent", c))
        self.acc_grid = SwatchGrid(c)
        self.acc_grid.picked.connect(self._accent_swatch)
        b.addWidget(self.acc_grid)
        self.acc_row = ColorRow("Primary Accent Hex", "Apply Hex", False, c)
        self.acc_row.picked.connect(lambda hx: self._set_accent("custom", hx))
        self.acc_row.applied.connect(lambda hx: self._set_accent("custom", hx))
        b.addWidget(self.acc_row)

        # 3. Secondary accent
        b.addWidget(self._caption("Secondary Accent (ALT)", c))
        self.alt_grid = SwatchGrid(c)
        self.alt_grid.picked.connect(lambda hx: self._set_role("accentAlt", hx))
        b.addWidget(self.alt_grid)
        self.alt_row = ColorRow("Secondary Accent Hex", "Apply", True, c)
        self.alt_row.picked.connect(lambda hx: self._set_role("accentAlt", hx))
        self.alt_row.applied.connect(lambda hx: self._set_role("accentAlt", hx))
        self.alt_row.reset.connect(lambda: self._reset_role("accentAlt"))
        b.addWidget(self.alt_row)

        # custom hex + disclosure
        holder = QWidget(c)
        fl = FlowLayout(holder, spacing=10)
        self.custom_accent_btn = make_button("Custom Hex...", variant="secondary", size="small", parent=holder)
        self.custom_accent_btn.clicked.connect(self._pick_custom_accent)
        fl.addWidget(self.custom_accent_btn)
        self.roles_toggle_btn = make_button("+ Customise colours", variant="tertiary", size="small", parent=holder)
        self.roles_toggle_btn.clicked.connect(self._toggle_roles)
        fl.addWidget(self.roles_toggle_btn)
        b.addWidget(holder)

        self.roles_panel = QWidget(c)
        self.roles_panel.setVisible(False)
        rp = QVBoxLayout(self.roles_panel)
        rp.setContentsMargins(0, 4, 0, 0)
        rp.setSpacing(4)
        top = QHBoxLayout()
        top.addStretch(1)
        self.reset_roles_btn = make_button("Reset All Roles", variant="secondary", size="small", parent=self.roles_panel)
        self.reset_roles_btn.clicked.connect(self._reset_all_roles)
        top.addWidget(self.reset_roles_btn)
        rp.addLayout(top)
        self._role_widgets: dict = {}
        for gname, roles in ROLE_GROUPS:
            g = QLabel(gname, self.roles_panel)
            g.setObjectName("caption")
            self._labels.append((g, gname))
            rp.addWidget(g)
            for role, rlabel in roles:
                rp.addWidget(self._role_row(role, rlabel))
        b.addWidget(self.roles_panel)

    def _role_row(self, role: str, label: str) -> QWidget:
        w = QWidget(self.roles_panel)
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        lb = QLabel(label, w)
        lb.setWordWrap(True)
        lb.setMinimumWidth(0)
        h.addWidget(lb, 1)
        sw = ColorSwatch("#000000", "Click to pick", scale=1.4, parent=w)
        h.addWidget(sw)
        ed = QLineEdit(w)
        ed.setMaxLength(7)
        ed.setFixedWidth(self.fontMetrics().horizontalAdvance("#MMMMMMM") + 18)
        h.addWidget(ed)
        pick = make_button("Pick", variant="secondary", size="small", parent=w)
        reset = make_button("Reset", variant="tertiary", size="small", parent=w)
        h.addWidget(pick)
        h.addWidget(reset)

        def do_pick():
            cur = theme.tokens().colors.get(role, "#ffffff")
            col = QColorDialog.getColor(QColor(cur), self.window(), f"Choose colour for {label}")
            if col.isValid():
                self._set_role(role, col.name())

        sw.clicked.connect(do_pick)
        pick.clicked.connect(do_pick)
        reset.clicked.connect(lambda: self._reset_role(role))
        ed.returnPressed.connect(lambda: self._set_role(role, ed.text()))
        ed.editingFinished.connect(lambda: clean_hex(ed.text()) and clean_hex(ed.text()) != theme.tokens().colors.get(role)
                                   and self._set_role(role, ed.text()))
        self._role_widgets[role] = (sw, ed)
        return w

    def _build_look(self, lay) -> None:
        c = self._card("APPEARANCE", lay)
        b = c.body
        holder = QWidget(c)
        fl = FlowLayout(holder, spacing=20)
        self.oled_cb = QCheckBox("OLED Mode (Pure black)", holder)
        self.oled_cb.toggled.connect(lambda v: self._set_key("oled", bool(v)))
        fl.addWidget(self.oled_cb)
        b.addWidget(holder)

        self._sliders = {}
        for key, text, mn, mx, step, fmt in (
            ("glow", "Glow", 0, 100, 1, "{:.0f}%"),
            ("cornerFactor", "Corner factor", 0.5, 2.0, 0.1, "{:.1f}x"),
        ):
            self._add_slider(c, key, text, mn, mx, step, fmt, "Corner factor: 2.0x")

        holder2 = QWidget(c)
        fl2 = FlowLayout(holder2, spacing=16)
        self.hdr_cb = self._pair(holder2, fl2, "Header style:", ["collapsing", "compact", "none"], "headerStyle")
        self.case_cb = self._pair(holder2, fl2, "Label case:", ["as style", "UPPERCASE", "Normal"], "labelCase")
        b.addWidget(holder2)

    def _build_io(self, lay) -> None:
        holder = QWidget(self)
        fl = FlowLayout(holder, spacing=8)
        self.export_theme_btn = make_button("Export JSON", variant="secondary", size="small", parent=holder)
        self.export_theme_btn.clicked.connect(self._export_theme_json)
        self.import_theme_btn = make_button("Import JSON", variant="secondary", size="small", parent=holder)
        self.import_theme_btn.clicked.connect(self._import_theme_json)
        self.reset_theme_btn = make_button("Reset to defaults", variant="danger", size="small", parent=holder)
        self.reset_theme_btn.clicked.connect(self._reset_theme_defaults)
        for w in (self.export_theme_btn, self.import_theme_btn, self.reset_theme_btn):
            fl.addWidget(w)
        lay.addWidget(holder)

    # ------------------------------------------------------------ actions
    def _accent_swatch(self, hex_code: str) -> None:
        dark = theme.tokens().is_dark
        for name, pair in we_theme.ACCENTS.items():
            if pair[0 if dark else 1].lower() == hex_code.lower():
                self._set_accent(name, hex_code)
                return
        self._set_accent("custom", hex_code)

    def _pick_custom_accent(self) -> None:
        col = QColorDialog.getColor(QColor(theme.tokens().accent), self.window(), "Choose Accent Colour")
        if col.isValid():
            self._set_accent("custom", col.name())

    def _toggle_roles(self) -> None:
        show = not self.roles_panel.isVisible()
        self.roles_panel.setVisible(show)
        self.roles_toggle_btn.setText(("- " if show else "+ ") + "Customise colours")

    def _export_theme_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export Theme", "theme.json", "JSON (*.json)")
        if path:
            Path(path).write_text(json.dumps(theme.theme_data(), indent=2), encoding="utf-8")
            show_toast(self.window(), "Theme exported", kind="ok")

    def _import_theme_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Theme", "", "JSON (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not a theme file")
            merged = copy.deepcopy(we_theme.DEFAULT_THEME)
            merged.update(data)
            theme.apply(merged)
            show_toast(self.window(), "Theme imported", kind="ok")
        except Exception as exc:
            show_toast(self.window(), f"Import failed: {exc}", kind="error")

    def _reset_theme_defaults(self) -> None:
        theme.apply(copy.deepcopy(we_theme.DEFAULT_THEME))
        show_toast(self.window(), "Theme reset to defaults", kind="ok")

    # ------------------------------------------------------------ sync
    def _sync(self) -> None:
        """Make every control show the current theme (no signals fire)."""
        was, self._building = self._building, True
        try:
            td, t = theme.theme_data(), theme.tokens()
            dark = t.is_dark
            for tile in self._preset_tiles:
                tile.set_active(tile._pid == td.get("presetId"))
            for cb, key, default in ((self.style_cb, "style", "CYBERPUNK"), (self.mode_cb, "mode", "DARK"),
                                     (self.hdr_cb, "headerStyle", "collapsing"), (self.case_cb, "labelCase", "as style")):
                self._select(cb, td.get(key, default))
            with QSignalBlocker(self.oled_cb):
                self.oled_cb.setChecked(bool(td.get("oled", False)))
            for key, default in (("glow", 75), ("cornerFactor", 1.0)):
                sl, lb, text, fmt = self._sliders[key]
                v = float(td.get(key, default))
                if not sl._drag:
                    sl.setValue(v)
                lb.setText(f"{text}: {fmt.format(v)}")

            bg = t.colors.get("background", t.background)
            self.bg_grid.set_items([(hx, f"{n} ({hx})") for n, hx in we_theme.BG_SWATCHES["dark" if dark else "light"]])
            self.bg_grid.set_current(bg)
            self.bg_row.set_hex(bg)
            acc = [(pair[0 if dark else 1], name.title()) for name, pair in we_theme.ACCENTS.items()]
            self.acc_grid.set_items([(hx, f"{n} ({hx})") for hx, n in acc])
            self.acc_grid.set_current(t.accent)
            self.acc_row.set_hex(t.accent)
            alt = t.colors.get("accentAlt", t.accentAlt)
            self.alt_grid.set_items([(hx, f"{n} ({hx})") for hx, n in acc])
            self.alt_grid.set_current(alt)
            self.alt_row.set_hex(alt)
            for role, (sw, ed) in self._role_widgets.items():
                val = t.accent if role == "accent" else t.colors.get(role, "#ffffff")
                sw.set_hex(val)
                if not ed.hasFocus():
                    ed.setText(val)
            for lb, text in self._labels:
                lb.setText(t.format_label(text))
        finally:
            self._building = was


class AnimationsTab(_ThemeTab):
    """Settings > Animations tab: global motion level/feel, Cyberpunk background FX, UI & Library toggles."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(10)
        self._sliders: dict = {}

        c = self._card("ANIMATIONS", lay)
        b = c.body
        holder = QWidget(c)
        fl = FlowLayout(holder, spacing=16)
        self.motion_cb = self._pair(holder, fl, "Animations:", ["auto", "full", "reduced", "none"], "motionStyle")
        self.motion_cb.setToolTip("auto picks full, reduced or none from your PC (CPU cores and RAM).")
        self.feel_cb = self._pair(holder, fl, "Motion:", {"SNAPPY_CYBER": "Snappy Cyber", "CALM_SPRING": "Calm Spring"}, "motionFeel")
        b.addWidget(holder)
        b.addWidget(self._caption("Animations: none turns every animation off.", c))

        cb_holder = QWidget(c)
        cb_fl = FlowLayout(cb_holder, spacing=20)
        self.scan_cb = QCheckBox("CRT Scanlines && Grid (Cyberpunk)", cb_holder)
        self.beam_cb = QCheckBox("Moving scan line (Cyberpunk)", cb_holder)
        self.drift_cb = QCheckBox("Grid drift (Cyberpunk)", cb_holder)
        self.fx_cb = QCheckBox("Button flash && shake", cb_holder)
        self.hover_cb = QCheckBox("Library: play animated preview on hover", cb_holder)
        self.marquee_cb = QCheckBox("Library: scroll long names on hover", cb_holder)
        self._checks = (
            (self.scan_cb, "scanlines"),
            (self.beam_cb, "scanBeam"),
            (self.drift_cb, "gridDrift"),
            (self.fx_cb, "uiEffects"),
            (self.hover_cb, "libHoverPreview"),
            (self.marquee_cb, "libTitleScroll"),
        )
        for cb, key in self._checks:
            cb.toggled.connect(lambda v, k=key: self._set_key(k, bool(v)))
            cb_fl.addWidget(cb)
        b.addWidget(cb_holder)

        self._add_slider(c, "scanBeamOpacity", "Scan line", 0, 100, 1, "{:.0f}%", "Scan line: 100%")

        lay.addStretch(1)
        self._building = False
        theme.bus.theme_changed.connect(self._sync)
        self._sync()

    def _sync(self) -> None:
        was, self._building = self._building, True
        try:
            td, t = theme.theme_data(), theme.tokens()
            self._select(self.motion_cb, td.get("motionStyle", "auto"))
            self._select(self.feel_cb, td.get("motionFeel") or getattr(t, "motionFeel", "SNAPPY_CYBER"))
            for cb, key in self._checks:
                with QSignalBlocker(cb):
                    cb.setChecked(bool(td.get(key, True)))
            sl, lb, text, fmt = self._sliders["scanBeamOpacity"]
            v = float(td.get("scanBeamOpacity", 35))
            if not sl._drag:
                sl.setValue(v)
            lb.setText(f"{text}: {fmt.format(v)}")
        finally:
            self._building = was
