"""Theme system for Wall Engine.
Defines tokens, two styles (Cyberpunk & One UI), derived colors, shape/type/motion tokens,
safe persistence to %APPDATA%\\WallEngine\\theme.json, and WCAG contrast maths.
"""
import copy, json, os, pathlib, sys
from typing import Any, Dict

_MOTION_CACHE = None

def detect_motion_level() -> str:
    """Pick an animation level from the PC: cores and RAM. Never raises."""
    global _MOTION_CACHE
    if _MOTION_CACHE:
        return _MOTION_CACHE
    try:
        import ctypes, os
        class MEM(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MEM(); m.dwLength = ctypes.sizeof(MEM)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        gb, cores = m.ullTotalPhys / 2**30, os.cpu_count() or 1
    except Exception:
        _MOTION_CACHE = "reduced"
        return _MOTION_CACHE
    if cores >= 8 and gb >= 15:
        _MOTION_CACHE = "full"
    elif cores >= 4 and gb >= 7:
        _MOTION_CACHE = "reduced"
    else:
        _MOTION_CACHE = "none"
    return _MOTION_CACHE

_FONTS_LOADED = False

def load_fonts(font_dir=None) -> bool:
    """Make the website fonts usable by Tkinter for this process only (no install). Safe to call twice."""
    global _FONTS_LOADED
    if _FONTS_LOADED:
        return True
    try:
        import ctypes
        if font_dir:
            d = pathlib.Path(font_dir)
        else:
            base = getattr(sys, "_MEIPASS", None)
            d = (pathlib.Path(base) / "assets" / "fonts") if base else (pathlib.Path(__file__).resolve().parents[1] / "assets" / "fonts")
        n = 0
        for f in sorted(d.glob("*.ttf")):
            n += 1 if ctypes.windll.gdi32.AddFontResourceExW(str(f), 0x10, 0) else 0
        _FONTS_LOADED = n > 0
    except Exception:
        _FONTS_LOADED = False
    return _FONTS_LOADED

BG_SWATCHES = {
    "dark": [("OLED Black", "#000000"), ("Near Black", "#0B0E14"), ("Charcoal", "#121212"),
             ("Deep Navy", "#0F1724"), ("Deep Purple", "#120B24"), ("Dark Green", "#07140E"),
             ("Slate", "#1A1B26"), ("Nord", "#2E3440"), ("Warm Dark", "#1A1410")],
    "light": [("White", "#FFFFFF"), ("Soft Grey", "#F6F6F6"), ("Cool White", "#EEF3F8"),
              ("Light Blue", "#E3F0FF"), ("Light Green", "#E6F5EA"), ("Warm Cream", "#FBF4E6"),
              ("Lavender", "#EEE8FA"), ("Rose", "#FBE9EE"), ("Stone", "#E4E4E0")],
}

ACCENTS = {            # name: (dark mode hex, light mode hex) - same as the website THEME_TOKENS.md
    "cyan":   ("#00F0FF", "#007C8A"),
    "blue":   ("#3E91FF", "#0A6BE8"),
    "purple": ("#8E6BFF", "#6A45D4"),
    "pink":   ("#FF5E8A", "#D6225B"),
    "yellow": ("#FCEE0A", "#8A7A00"),
    "orange": ("#FF8A3D", "#D96000"),
    "green":  ("#34C759", "#1E9E45"),
    "red":    ("#FF003C", "#D50032"),
    "teal":   ("#20B2AA", "#008080"),
}
OLD_ACCENT_NAMES = {"lime": "green", "amber": "yellow"}

# 19 user-overridable colour roles (15 base + 4 website FX roles)
ROLE_NAMES = [
    "background",
    "surface",
    "surfaceVariant",
    "card",
    "border",
    "borderGlow",
    "divider",
    "grid",
    "beam",
    "text",
    "textSecondary",
    "textDisabled",
    "onAccent",
    "accent",
    "accentAlt",
    "success",
    "warning",
    "danger",
    "info",
]

# Base role definitions by style and mode (aligned with web THEME_TOKENS.md)
PALETTES = {
    "DARK": {
        "CYBERPUNK": {
            "background": "#0b0e14",
            "surface": "#12161e",
            "surfaceVariant": "#161a24",
            "card": "#171c26",
            "border": "#222b3a",
            "divider": "#222b3a",
            "text": "#eeeeee",
            "textSecondary": "#8a8f98",
            "textDisabled": "#5a6278",
            "accentAlt": "#fcee0a",
            "success": "#00ff66",
            "warning": "#fcee0a",
            "danger": "#ff003c",
            "info": "#00f0ff",
        },
        "ONE_UI": {
            "background": "#121212",
            "surface": "#1a1a1a",
            "surfaceVariant": "#2e2e2e",
            "card": "#242424",
            "border": "#333333",
            "divider": "#333333",
            "text": "#f2f2f2",
            "textSecondary": "#9a9a9f",
            "textDisabled": "#5a6278",
            "accentAlt": "#3e91ff",
            "success": "#34c759",
            "warning": "#ffb340",
            "danger": "#ff453a",
            "info": "#3e91ff",
        },
    },
    "OLED": {
        "CYBERPUNK": {
            "background": "#000000",
            "surface": "#0a0b10",
            "surfaceVariant": "#161a24",
            "card": "#10131b",
            "border": "#1e2838",
            "divider": "#1e2838",
            "text": "#eeeeee",
            "textSecondary": "#8a8f98",
            "textDisabled": "#565d72",
            "accentAlt": "#fcee0a",
            "success": "#00ff66",
            "warning": "#fcee0a",
            "danger": "#ff003c",
            "info": "#00f0ff",
        },
        "ONE_UI": {
            "background": "#000000",
            "surface": "#0e0e0e",
            "surfaceVariant": "#2c2c2e",
            "card": "#1c1c1e",
            "border": "#2c2c2e",
            "divider": "#2c2c2e",
            "text": "#f2f2f2",
            "textSecondary": "#9a9a9f",
            "textDisabled": "#565d72",
            "accentAlt": "#3e91ff",
            "success": "#34c759",
            "warning": "#ffb340",
            "danger": "#ff453a",
            "info": "#3e91ff",
        },
    },
    "LIGHT": {
        "CYBERPUNK": {
            "background": "#f4f6fa",
            "surface": "#eaedf5",
            "surfaceVariant": "#dde1ee",
            "card": "#ffffff",
            "border": "#cbd2e1",
            "divider": "#e2e6f0",
            "text": "#11141c",
            "textSecondary": "#4d5568",
            "textDisabled": "#8f96a8",
            "accentAlt": "#d9006c",
            "success": "#059669",
            "warning": "#b45309",
            "danger": "#dc2626",
            "info": "#0284c7",
        },
        "ONE_UI": {
            "background": "#f7f8fa",
            "surface": "#ffffff",
            "surfaceVariant": "#eceff4",
            "card": "#f0f2f6",
            "border": "#d2d7e2",
            "divider": "#e5e9f0",
            "text": "#11141c",
            "textSecondary": "#4d5568",
            "textDisabled": "#8f96a8",
            "accentAlt": "#7c3aed",
            "success": "#059669",
            "warning": "#b45309",
            "danger": "#dc2626",
            "info": "#2563eb",
        },
    },
}

PRESETS: Dict[str, Dict[str, Any]] = {
    "cyberpunk_neon": {
        "name": "Cyberpunk Neon",
        "style": "CYBERPUNK",
        "mode": "DARK",
        "oled": False,
        "accent": "cyan",
        "accentHex": "#00e5ff",
        "glow": 80,
        "cornerFactor": 1.0,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": True,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {},
    },
    "cyberpunk_night_city": {
        "name": "Cyberpunk Night City",
        "style": "CYBERPUNK",
        "mode": "DARK",
        "oled": True,
        "accent": "pink",
        "accentHex": "#ff2a85",
        "glow": 90,
        "cornerFactor": 1.0,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": True,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {},
    },
    "cyberpunk_matrix": {
        "name": "Cyberpunk Matrix",
        "style": "CYBERPUNK",
        "mode": "DARK",
        "oled": True,
        "accent": "lime",
        "accentHex": "#84cc16",
        "glow": 75,
        "cornerFactor": 1.0,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": True,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {},
    },
    "one_ui_calm_dark": {
        "name": "One UI Calm Dark",
        "style": "ONE_UI",
        "mode": "DARK",
        "oled": False,
        "accent": "blue",
        "accentHex": "#2563eb",
        "glow": 0,
        "cornerFactor": 1.0,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": False,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {},
    },
    "one_ui_pure_light": {
        "name": "One UI Pure Light",
        "style": "ONE_UI",
        "mode": "LIGHT",
        "oled": False,
        "accent": "blue",
        "accentHex": "#2563eb",
        "glow": 0,
        "cornerFactor": 1.0,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": False,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {},
    },
    "one_ui_oled_night": {
        "name": "One UI OLED Night",
        "style": "ONE_UI",
        "mode": "DARK",
        "oled": True,
        "accent": "purple",
        "accentHex": "#8b5cf6",
        "glow": 0,
        "cornerFactor": 1.0,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": False,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {},
    },
    # Web designer presets (synced with web cyber-theme-editor.js)
    "matrix": {
        "name": "Matrix",
        "style": "CYBERPUNK",
        "mode": "DARK",
        "oled": True,
        "accent": "custom",
        "accentHex": "#00ff66",
        "glow": 80,
        "cornerFactor": 1.0,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": True,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {"accentAlt": "#00cc44"},
    },
    "synthwave": {
        "name": "Synthwave 84",
        "style": "CYBERPUNK",
        "mode": "DARK",
        "oled": False,
        "accent": "custom",
        "accentHex": "#ff007f",
        "glow": 90,
        "cornerFactor": 1.0,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": True,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {"background": "#120b24", "surface": "#1c1333", "card": "#1c1333", "accentAlt": "#00f0ff"},
    },
    "tokyo_night": {
        "name": "Tokyo Night",
        "style": "ONE_UI",
        "mode": "DARK",
        "oled": False,
        "accent": "custom",
        "accentHex": "#7aa2f7",
        "glow": 30,
        "cornerFactor": 1.2,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": False,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {"background": "#1a1b26", "surface": "#24283b", "card": "#24283b"},
    },
    "monochrome": {
        "name": "Monochrome Void",
        "style": "CYBERPUNK",
        "mode": "DARK",
        "oled": True,
        "accent": "custom",
        "accentHex": "#e0e0e0",
        "glow": 20,
        "cornerFactor": 1.0,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": True,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {"accentAlt": "#aaaaaa"},
    },
    "nord": {
        "name": "Nordic Arctic",
        "style": "ONE_UI",
        "mode": "DARK",
        "oled": False,
        "accent": "custom",
        "accentHex": "#88c0d0",
        "glow": 40,
        "cornerFactor": 1.0,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": False,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {"background": "#2e3440", "surface": "#3b4252", "card": "#3b4252"},
    },
    "amber_crt": {
        "name": "Amber CRT",
        "style": "CYBERPUNK",
        "mode": "DARK",
        "oled": True,
        "accent": "custom",
        "accentHex": "#ffb000",
        "glow": 75,
        "cornerFactor": 1.0,
        "headerStyle": "collapsing",
        "listStyle": "cards",
        "labelCase": "as style",
        "motionStyle": "auto",
        "scanlines": True,
        "gridDrift": True,
        "uiEffects": True,
        "libHoverPreview": True,
        "libTitleScroll": True,
        "roles": {"accentAlt": "#ff8000"},
    },
}

DEFAULT_THEME: Dict[str, Any] = {
    "v": 1,
    "style": "CYBERPUNK",
    "mode": "DARK",
    "oled": False,
    "accent": "cyan",
    "accentHex": "#00e5ff",
    "presetId": "cyberpunk_neon",
    "glow": 75,
    "cornerFactor": 1.0,
    "headerStyle": "collapsing",
    "listStyle": "cards",
    "labelCase": "as style",
    "motionStyle": "auto",
    "scanlines": True,
    "gridDrift": True,
    "uiEffects": True,
    "libHoverPreview": True,
    "libTitleScroll": True,
    "roles": {},
}


# --- Contrast and Blending Maths ---

def hex_to_rgb(hex_code: str):
    h = hex_code.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(round(c)))) for c in rgb))


def blend(fg_hex: str, bg_hex: str, alpha: float) -> str:
    """Simulate alpha blending fg over bg because Tkinter does not support alpha channel."""
    alpha = max(0.0, min(1.0, float(alpha)))
    fg = hex_to_rgb(fg_hex)
    bg = hex_to_rgb(bg_hex)
    r = fg[0] * alpha + bg[0] * (1.0 - alpha)
    g = fg[1] * alpha + bg[1] * (1.0 - alpha)
    b = fg[2] * alpha + bg[2] * (1.0 - alpha)
    return rgb_to_hex((r, g, b))


def lum(hex_str: str) -> float:
    """Calculate relative luminance for WCAG contrast calculation."""
    rgb = [c / 255.0 for c in hex_to_rgb(hex_str)]
    rgb = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def contrast(c1: str, c2: str) -> float:
    """Calculate WCAG 2.1 contrast ratio between two hex colours."""
    l1, l2 = lum(c1), lum(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def get_on_accent(accent_hex: str) -> str:
    """Return either #ffffff or #000000 to guarantee maximum contrast (target >= 4.5:1)."""
    cw = contrast(accent_hex, "#ffffff")
    cb = contrast(accent_hex, "#000000")
    return "#ffffff" if cw >= cb else "#000000"


def ensure_contrast(fg_hex: str, bg_hex: str, target: float = 4.5) -> str:
    """Move fg toward black or white (whichever gives more contrast) until it reaches target."""
    end = "#ffffff" if contrast("#ffffff", bg_hex) >= contrast("#000000", bg_hex) else "#000000"
    for i in range(0, 101, 2):
        c = blend(end, fg_hex, i / 100)
        if contrast(c, bg_hex) >= target:
            return c
    return end


# --- Windows Integration ---

def get_system_theme_mode() -> str:
    """Check Windows registry for AppsUseLightTheme."""
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        )
        val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        winreg.CloseKey(key)
        return "LIGHT" if val == 1 else "DARK"
    except Exception:
        return "DARK"


def get_system_animation_enabled() -> bool:
    """Check Windows SPI_GETCLIENTAREAANIMATION."""
    try:
        import ctypes
        from ctypes import wintypes
        b = wintypes.BOOL()
        if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(b), 0):
            return bool(b.value)
    except Exception:
        pass
    return True


def _hex_to_colorref(hex_code: str) -> int:
    r, g, b = hex_to_rgb(hex_code)
    return (b << 16) | (g << 8) | r


def set_window_dark_mode(hwnd: int, dark: bool, caption_hex: str = None, text_hex: str = None, border_hex: str = None):
    """Set DWM title bar theme attribute + Windows 11 caption/text/border colors."""
    try:
        import ctypes
        from ctypes import c_int, c_uint32, byref
        dwm = ctypes.windll.dwmapi
        val = c_int(1 if dark else 0)
        # Try DWMWA_USE_IMMERSIVE_DARK_MODE = 20, fallback to 19
        res = dwm.DwmSetWindowAttribute(hwnd, 20, byref(val), ctypes.sizeof(val))
        if res != 0:
            dwm.DwmSetWindowAttribute(hwnd, 19, byref(val), ctypes.sizeof(val))
        # Windows 11 DWMWA_BORDER_COLOR (34), DWMWA_CAPTION_COLOR (35), DWMWA_TEXT_COLOR (36)
        for attr, hx in ((34, border_hex), (35, caption_hex), (36, text_hex)):
            if hx and isinstance(hx, str) and hx.startswith("#"):
                cref = c_uint32(_hex_to_colorref(hx))
                dwm.DwmSetWindowAttribute(hwnd, attr, byref(cref), ctypes.sizeof(cref))
    except Exception:
        pass


# --- Persistence ---

def get_theme_path() -> pathlib.Path:
    base = os.environ.get("APPDATA")
    if not base:
        base = str(pathlib.Path.home())
    p = pathlib.Path(base) / "WallEngine" / "theme.json"
    return p


def load_theme() -> Dict[str, Any]:
    """Load theme from %APPDATA%\\WallEngine\\theme.json.
    Broken, corrupted, or missing file never crashes and falls back to defaults.
    Preserves all unknown fields.
    """
    path = get_theme_path()
    theme = copy.deepcopy(DEFAULT_THEME)
    if not path.exists():
        return theme
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            # Preserve unknown fields and overlay known fields
            theme.update(data)
            # Validate types and ranges safely
            if theme.get("style") not in ("CYBERPUNK", "ONE_UI"):
                theme["style"] = DEFAULT_THEME["style"]
            if theme.get("mode") not in ("SYSTEM", "LIGHT", "DARK"):
                theme["mode"] = DEFAULT_THEME["mode"]
            if not isinstance(theme.get("oled"), bool):
                theme["oled"] = False
            if not isinstance(theme.get("glow"), (int, float)):
                theme["glow"] = DEFAULT_THEME["glow"]
            theme["glow"] = max(0, min(100, int(theme["glow"])))
            if not isinstance(theme.get("cornerFactor"), (int, float)):
                theme["cornerFactor"] = 1.0
            theme["cornerFactor"] = max(0.5, min(2.0, float(theme["cornerFactor"])))
            if not isinstance(theme.get("roles"), dict):
                theme["roles"] = {}
            if theme.get("motionFeel") not in ("SNAPPY_CYBER", "CALM_SPRING", None):
                theme["motionFeel"] = None
    except Exception:
        # Broken JSON or read error: safely use defaults
        theme = copy.deepcopy(DEFAULT_THEME)
    return theme


def save_theme(theme: Dict[str, Any]):
    """Save theme dict to %APPDATA%\\WallEngine\\theme.json."""
    try:
        path = get_theme_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        # Ensure v is 1
        data = copy.deepcopy(theme)
        data["v"] = 1
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        sys.stderr.write(f"Failed to save theme: {e}\n")


# --- Token Resolution ---

class Tokens:
    """Resolved design tokens for all widgets and canvas drawing."""
    def __init__(self, raw_dict: Dict[str, Any]):
        self.raw = raw_dict
        self.style: str = raw_dict.get("style", "CYBERPUNK")
        self.mode_setting: str = raw_dict.get("mode", "DARK")
        self.oled_setting: bool = bool(raw_dict.get("oled", False))

        # Effective mode
        if self.mode_setting == "SYSTEM":
            self.mode = get_system_theme_mode()
        else:
            self.mode = self.mode_setting

        self.is_dark = (self.mode == "DARK")
        self.is_oled = self.is_dark and self.oled_setting

        palette_key = "OLED" if self.is_oled else ("DARK" if self.is_dark else "LIGHT")
        style_key = "CYBERPUNK" if self.style == "CYBERPUNK" else "ONE_UI"
        base_palette = copy.copy(PALETTES[palette_key][style_key])

        # Accent
        accent_name = OLD_ACCENT_NAMES.get(raw_dict.get("accent", "cyan"), raw_dict.get("accent", "cyan"))
        if accent_name in ACCENTS:
            accent_hex = ACCENTS[accent_name][0 if self.is_dark else 1]
        else:
            accent_hex = raw_dict.get("accentHex", "#00F0FF" if self.is_dark else "#007C8A")
            if not (isinstance(accent_hex, str) and accent_hex.startswith("#") and len(accent_hex) in (4, 7)):
                accent_hex = "#00F0FF" if self.is_dark else "#007C8A"

        base_palette["accent"] = accent_hex

        # Overlay user role overrides
        user_roles = raw_dict.get("roles", {})
        if isinstance(user_roles, dict):
            for role, val in user_roles.items():
                if role in ROLE_NAMES and isinstance(val, str) and val.startswith("#"):
                    if not self._role_fits_mode(role, val):
                        continue   # e.g. a dark preset background in light mode would leave dark text on dark
                    base_palette[role] = val

        # Populate colour attributes
        self.colors = base_palette
        self.background = base_palette["background"]
        self.surface = base_palette["surface"]
        self.surfaceVariant = base_palette["surfaceVariant"]
        self.card = base_palette["card"]
        self.border = base_palette["border"]
        self.divider = base_palette["divider"]
        self.text = base_palette["text"]
        self.textSecondary = base_palette["textSecondary"]
        self.textDisabled = base_palette["textDisabled"]
        self.accent = base_palette["accent"]
        if "accentAlt" in user_roles and isinstance(user_roles["accentAlt"], str) and user_roles["accentAlt"].startswith("#"):
            self.accentAlt = user_roles["accentAlt"]
        else:
            self.accentAlt = base_palette.get("accentAlt", blend(self.accent, self.text, 0.25))

        if self.is_dark and not raw_dict.get("roles", {}).get("background"):
            # faint accent tint so the app is not plain grey/black; text contrast stays AA because the shift is tiny
            self.background = blend(self.accent, self.background, 0.035)
            self.surface = blend(self.accent, self.surface, 0.05)
            self.surfaceVariant = blend(self.accent, self.surfaceVariant, 0.07)
            self.card = blend(self.accent, self.card, 0.06)
            self.border = blend(self.accent, self.border, 0.18)
            for k in ("background", "surface", "surfaceVariant", "card", "border"):
                self.colors[k] = getattr(self, k)

        # readability pass for every style/mode/custom colour: neon on light, navy on dark, grey custom text...
        def readable(fg: str, target: float) -> str:
            for bg in (self.card, self.background, self.surface):
                fg = ensure_contrast(fg, bg, target)
            return fg
        self.text = readable(self.text, 4.5)
        self.textSecondary = readable(self.textSecondary, 4.5)
        self.accent = readable(self.accent, 3.0)
        self.accentAlt = readable(self.accentAlt, 3.0)
        for k in ("text", "textSecondary", "accent"):
            self.colors[k] = getattr(self, k)

        self.success = base_palette["success"]
        self.warning = base_palette["warning"]
        self.danger = base_palette["danger"]
        self.info = base_palette["info"]

        # Derived colours
        self.onAccent = get_on_accent(self.accent)
        self.accent10 = blend(self.accent, self.background, 0.10)
        self.accent20 = blend(self.accent, self.background, 0.20)
        self.accent35 = blend(self.accent, self.background, 0.35)
        self.accent60 = blend(self.accent, self.background, 0.60)
        self.accentHover = blend("#ffffff" if self.is_dark else "#000000", self.accent, 0.18)
        self.accentPressed = blend("#000000" if self.is_dark else "#ffffff", self.accent, 0.22)
        self.focusRing = self.accent
        self.scanlineColor = blend(self.accent, self.background, 0.04)
        self.accentBorder = self.accent60 if self.style == "CYBERPUNK" else self.border
        roles = raw_dict.get("roles", {}) or {}
        self.borderGlow = roles.get("borderGlow") or blend(self.accent, self.card, 0.50)
        self.gridColor = roles.get("grid") or blend(self.accent, self.background, 0.05)
        self.beamColor = roles.get("beam") or self.accent
        if roles.get("onAccent"):
            self.onAccent = roles["onAccent"]
        self.borderAlt = blend(self.accentAlt, self.card, 0.55) if self.style == "CYBERPUNK" else self.border   # second-colour card line
        self.borderInner = self.borderAlt if self.style == "CYBERPUNK" else self.card   # inner line of the double card border (invisible in One UI)
        # small section labels: second colour in Cyberpunk (kept readable), plain muted text in One UI
        self.labelAlt = ensure_contrast(self.accentAlt, self.card, 4.5) if self.style == "CYBERPUNK" else self.textSecondary
        self.colors["borderGlow"] = self.borderGlow
        self.colors["grid"] = self.gridColor
        self.colors["beam"] = self.beamColor
        self.colors["onAccent"] = self.onAccent
        self.spacing = 8
        self.controlHeight = 36 if self.style == "CYBERPUNK" else 44

        # Standard spacing scale tokens (4, 8, 12, 16, 24 px)
        self.space1 = 4
        self.space2 = 8
        self.space3 = 12
        self.space4 = 16
        self.space5 = 24

        # Tooltip tokens (strictly verified >= 4.5:1 contrast across all themes)
        if self.is_dark:
            self.tooltipBg = self.surfaceVariant
            self.tooltipFg = self.text
            self.tooltipBorder = self.accentBorder if self.style == "CYBERPUNK" else self.border
        else:
            self.tooltipBg = "#1e2230"
            self.tooltipFg = "#f8f9fa"
            self.tooltipBorder = "#3a4155"

        # Shapes
        self.cornerFactor = float(raw_dict.get("cornerFactor", 1.0))
        self.glow_setting = int(raw_dict.get("glow", 75))
        if self.style == "CYBERPUNK":
            self.cornerCut = max(2, round(10 * self.cornerFactor))
            self.radiusS = 0
            self.radiusM = 0
            self.radiusL = 0
            self.borderWidth = 1
            self.glowLayers = 5
            self.glowBlur = 4
            self.glowStrength = max(0.0, min(1.0, self.glow_setting / 100.0))
            self.elevation = 0
            self.scanlines = bool(raw_dict.get("scanlines", True))
        else:
            self.cornerCut = 0
            self.radiusS = max(4, round(8 * self.cornerFactor))
            self.radiusM = max(8, round(16 * self.cornerFactor))
            self.radiusL = max(12, round(24 * self.cornerFactor))
            self.borderWidth = 1
            self.glowLayers = 0
            self.glowBlur = 0
            self.glowStrength = 0.0
            self.elevation = 1
            self.scanlines = False

        # Typography (website fonts in Cyberpunk; Segoe UI in One UI)
        if self.style == "CYBERPUNK":
            ok = load_fonts()
            HUD = "Orbitron" if ok else "Consolas"
            BODY = "Rajdhani Medium" if ok else "Consolas"
            BODYB = "Rajdhani" if ok else "Consolas"
            MONO = "Share Tech Mono" if ok else "Consolas"
            self.fontFamily = HUD
            self.fontTitle = (HUD, 15, "bold")
            self.fontSubtitle = (BODY, 11)
            self.fontBody = (BODY, 12)
            self.fontBodyBold = (BODYB, 12, "bold")
            self.fontCaption = (HUD, 8, "bold")
            self.fontButton = (HUD, 9, "bold")
            self.fontMono = (MONO, 10)
            self.labelCase = raw_dict.get("labelCase", "as style")
        else:
            self.fontFamily = "Segoe UI"
            self.fontTitle = ("Segoe UI Semibold", 18)
            self.fontSubtitle = ("Segoe UI", 10)
            self.fontBody = ("Segoe UI", 11)
            self.fontBodyBold = ("Segoe UI", 11, "bold")
            self.fontCaption = ("Segoe UI", 10)
            self.fontButton = ("Segoe UI", 11, "bold")
            self.fontMono = ("Consolas", 10)
            self.labelCase = raw_dict.get("labelCase", "as style")

        # Layout & Motion
        self.headerStyle = raw_dict.get("headerStyle", "collapsing")
        self.listStyle = raw_dict.get("listStyle", "cards")
        motion_style = raw_dict.get("motionStyle", "auto")
        if motion_style == "default":
            motion_style = "full" if get_system_animation_enabled() else "none"
        elif motion_style == "auto":
            motion_style = detect_motion_level()
        self.motionLevel = motion_style if motion_style in ("full", "reduced", "none") else "full"
        self.motionStyle = motion_style
        mf = raw_dict.get("motionFeel")
        if mf not in ("SNAPPY_CYBER", "CALM_SPRING"):
            mf = "SNAPPY_CYBER" if self.style == "CYBERPUNK" else "CALM_SPRING"
        self.scanBeam = bool(raw_dict.get("scanBeam", True))
        on = self.motionLevel != "none"
        self.gridDrift = on and bool(raw_dict.get("gridDrift", True))
        self.uiEffects = on and bool(raw_dict.get("uiEffects", True))
        self.libHoverPreview = on and bool(raw_dict.get("libHoverPreview", True))
        self.libTitleScroll = on and bool(raw_dict.get("libTitleScroll", True))
        try:
            self.scanBeamOpacity = max(0, min(100, int(raw_dict.get("scanBeamOpacity", 35))))
        except (TypeError, ValueError):
            self.scanBeamOpacity = 35
        self.motionFeel = mf
        self.durMicro, self.durStd, self.durEmphasis, self.durStagger, self.durPulse = 120, 240, 420, 50, 2400

    _SURFACE_ROLES = ("background", "surface", "surfaceVariant", "card", "border", "divider")

    def _role_fits_mode(self, role: str, val: str) -> bool:
        """A colour override only applies in the mode it was made for (dark surfaces / light text in dark mode)."""
        if role not in self._SURFACE_ROLES:
            return True   # text/accent overrides are kept and made readable by the contrast pass
        try:
            light = contrast(val, "#000000") > contrast(val, "#ffffff")
        except Exception:
            return True
        return light != self.is_dark

    def format_label(self, text: str) -> str:
        """Format label text according to labelCase token."""
        if not text:
            return text
        if self.labelCase == "UPPERCASE":
            return text.upper()
        elif self.labelCase == "Normal":
            return text
        else:  # "as style"
            return text.upper() if self.style == "CYBERPUNK" else text


def resolve_tokens(theme_dict: Dict[str, Any]) -> Tokens:
    return Tokens(theme_dict)
