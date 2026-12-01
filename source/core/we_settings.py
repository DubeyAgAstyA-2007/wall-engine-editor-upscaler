"""Persistent path configuration and auto-detection for Wall Engine.
Manages %APPDATA%\\WallEngine\\settings.json with atomic writes,
safe fallbacks, validation rules, and Steam library auto-detection.
"""
import copy, json, os, pathlib, re, subprocess, sys, tempfile, uuid
from typing import Any, Dict, Optional, Tuple

SETTINGS_VERSION = 1


def get_settings_path() -> pathlib.Path:
    custom = os.environ.get("WE_SETTINGS_PATH")
    if custom:
        return pathlib.Path(custom)
    base = os.environ.get("APPDATA")
    if not base:
        base = str(pathlib.Path.home())
    return pathlib.Path(base) / "WallEngine" / "settings.json"


def load() -> Dict[str, Any]:
    """Load settings from %APPDATA%\\WallEngine\\settings.json.
    Returns {} if missing, empty, or corrupted.
    """
    path = get_settings_path()
    if not path.exists():
        return {}
    try:
        text = path.read_text(encoding="utf-8")
        if not text.strip():
            return {}
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def save(data: Dict[str, Any]) -> None:
    """Save settings atomically preserving unknown keys."""
    path = get_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    # Merge with current on-disk data to preserve any unknown keys
    current = load()
    merged = copy.deepcopy(current)
    merged.update(data)
    merged["v"] = SETTINGS_VERSION

    # Atomic write via temp file in same directory
    temp_name = path.with_name(f"settings_{uuid.uuid4().hex}.tmp")
    try:
        temp_name.write_text(
            json.dumps(merged, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        temp_name.replace(path)
    except Exception:
        if temp_name.exists():
            try:
                temp_name.unlink()
            except OSError:
                pass
        raise


def get(key: str, default: Any = None) -> Any:
    return load().get(key, default)


def set(key: str, value: Any) -> None:
    current = load()
    current[key] = value
    save(current)


# --- Auto-detection ---

def autodetect() -> Dict[str, Optional[str]]:
    """Auto-detect Steam Workshop and wallpaper app projects folders."""
    detected = {"workshopDir": None, "projectsDir": None, "weDir": None}
    steam_bases = []

    # 1. Read Steam registry locations
    try:
        import winreg
        for hive, subkey, valname in [
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        ]:
            try:
                k = winreg.OpenKey(hive, subkey)
                v, _ = winreg.QueryValueEx(k, valname)
                winreg.CloseKey(k)
                if v:
                    p = pathlib.Path(v)
                    if p not in steam_bases:
                        steam_bases.append(p)
            except Exception:
                pass
    except Exception:
        pass

    # Hardcoded default fallback base
    default_steam = pathlib.Path(r"C:\Program Files (x86)\Steam")
    if default_steam not in steam_bases:
        steam_bases.append(default_steam)

    # 2. Check each steam base and parse libraryfolders.vdf
    all_libraries = []
    for base in steam_bases:
        if base.exists() and base.is_dir():
            if base not in all_libraries:
                all_libraries.append(base)
            vdf = base / "steamapps" / "libraryfolders.vdf"
            if vdf.exists():
                try:
                    content = vdf.read_text(encoding="utf-8", errors="replace")
                    for m in re.finditer(r'"path"\s+"([^"]+)"', content, re.IGNORECASE):
                        p = pathlib.Path(m.group(1).replace("\\\\", "\\"))
                        if p.exists() and p.is_dir() and p not in all_libraries:
                            all_libraries.append(p)
                except Exception:
                    pass

    # 3. For each library, look for workshop content 431960 and myprojects
    for lib in all_libraries:
        if detected["workshopDir"] is None:
            ws = lib / "steamapps" / "workshop" / "content" / "431960"
            if ws.exists() and ws.is_dir():
                detected["workshopDir"] = str(ws)

        if detected["projectsDir"] is None:
            proj = lib / "steamapps" / "common" / "wallpaper_engine" / "projects" / "myprojects"
            if proj.exists() and proj.is_dir():
                detected["projectsDir"] = str(proj)

        if detected["weDir"] is None:
            we = lib / "steamapps" / "common" / "wallpaper_engine"
            if we.exists() and we.is_dir():
                detected["weDir"] = str(we)

    return detected


def find_we_dir(path_str: Optional[str]) -> Optional[pathlib.Path]:
    """Return the wallpaper app folder (Steam's install folder) for a path that is that folder, inside it, or above it. None if not found."""
    if not path_str or not str(path_str).strip():
        return None
    p = pathlib.Path(str(path_str).strip().strip('"'))
    for cand in [p, *p.parents]:
        if cand.name.lower() == "wallpaper_engine":
            return cand
    for sub in ("steamapps/common/wallpaper_engine", "common/wallpaper_engine", "wallpaper_engine"):
        cand = p / sub
        if cand.is_dir():
            return cand
    return None


def derive_dirs(we_dir) -> Dict[str, str]:
    """The three settings values that follow from the wallpaper app folder."""
    we = pathlib.Path(we_dir)
    return {
        "weDir": str(we),
        "workshopDir": str(we.parent.parent / "workshop" / "content" / "431960"),
        "projectsDir": str(we / "projects" / "myprojects"),
    }


# --- Validators ---

def validate_workshop(path_str: Optional[str]) -> Tuple[bool, bool, str]:
    """Validate workshop directory.
    Returns: (is_valid, is_warning, message)
    """
    if not path_str or not str(path_str).strip():
        return False, False, "✕ Path is required"

    p = pathlib.Path(path_str)
    if not p.exists():
        return False, False, "✕ Not found: Folder does not exist"
    if not p.is_dir():
        return False, False, "✕ Invalid: Path is not a directory"

    # Check for wallpapers (subfolders with project.json)
    wallpaper_count = 0
    try:
        for sub in p.iterdir():
            if sub.is_dir() and (sub / "project.json").exists():
                wallpaper_count += 1
    except Exception as e:
        return False, False, f"✕ Error reading folder: {e}"

    if wallpaper_count == 0:
        return True, True, "⚠ Warning: No wallpapers found here yet"

    return True, False, f"✓ OK: Workshop folder ({wallpaper_count} wallpapers found)"


def validate_projects(path_str: Optional[str], workshop_str: Optional[str] = None) -> Tuple[bool, bool, str]:
    """Validate projects output directory.
    Returns: (is_valid, is_warning, message)
    """
    if not path_str or not str(path_str).strip():
        return False, False, "✕ Path is required"

    p = pathlib.Path(path_str)
    if not p.exists():
        return False, False, "✕ Not found: Folder does not exist"
    if not p.is_dir():
        return False, False, "✕ Invalid: Path is not a directory"

    # Safety check: Projects folder cannot be inside or equal to Workshop folder
    if workshop_str:
        try:
            ws_p = pathlib.Path(workshop_str).resolve()
            proj_p = p.resolve()
            if proj_p == ws_p or ws_p in proj_p.parents:
                return False, False, "✕ Invalid: Projects folder cannot be inside the Workshop folder"
        except Exception:
            pass

    # Check writability
    test_file = p / f".we_write_test_{uuid.uuid4().hex}"
    try:
        test_file.write_text("test", encoding="utf-8")
        test_file.unlink()
    except Exception as e:
        return False, False, f"✕ Permission denied: Folder is not writable ({e})"

    # Warning if not named myprojects
    if p.name.lower() != "myprojects":
        return True, True, f"⚠ Warning: Folder name '{p.name}' is not 'myprojects'"

    return True, False, "✓ OK: Projects folder ready"


def validate_we_dir(path_str: Optional[str]) -> Tuple[bool, bool, str, Dict[str, str]]:
    """Validate the one wallpaper app folder.
    Returns: (is_valid, is_warning, message, dirs). dirs is {} when not valid."""
    if not path_str or not str(path_str).strip():
        return False, False, "✕ Path is required", {}
    we = find_we_dir(path_str)
    if we is None:
        return False, False, "✕ This is not the wallpaper app folder. The path should end with \\steamapps\\common\\wallpaper_engine", {}
    if not we.is_dir():
        return False, False, "✕ Not found: Folder does not exist", {}
    has_exe = (we / "wallpaper32.exe").exists() or (we / "wallpaper64.exe").exists()
    if not has_exe and not (we / "projects").is_dir():
        return False, False, "✕ The wallpaper app is not installed in this folder", {}
    dirs = derive_dirs(we)
    try:
        pathlib.Path(dirs["projectsDir"]).mkdir(parents=True, exist_ok=True)
    except Exception as e:
        return False, False, f"✕ Cannot create the projects folder ({e})", {}
    proj_ok, _, proj_msg = validate_projects(dirs["projectsDir"], dirs["workshopDir"])
    if not proj_ok:
        return False, False, proj_msg, {}
    ws_ok, ws_warn, _ = validate_workshop(dirs["workshopDir"])
    if not ws_ok or ws_warn:
        return True, True, "⚠ Folder is OK, but no downloaded wallpapers were found yet", dirs
    return True, False, "✓ OK: wallpaper app folder found", dirs


def are_settings_valid() -> bool:
    """Return True if both saved settings exist and are valid."""
    return validate_we_dir(load().get("weDir"))[0]


PRESET_KEYS = ("mode", "res", "w", "h", "size", "mb", "model", "shape", "gpu")


def get_presets() -> dict:
    p = load().get("presets")
    return p if isinstance(p, dict) else {}


DEFAULT_PRESETS = {
    "1080p": {"mode": "res", "res": "1920 x 1080"},
    "1440p": {"mode": "res", "res": "2560 x 1440"},
    "Ultrawide 1440p": {"mode": "res", "res": "Custom...", "w": "3440", "h": "1440"},
}


def seed_default_presets() -> None:
    """Add the starter presets once. They are ordinary presets, so deleting one sticks (the flag stops re-adding)."""
    if load().get("defaultPresetsSeeded"):
        return
    presets = get_presets()
    for name, v in DEFAULT_PRESETS.items():
        presets.setdefault(name, {k: v.get(k) for k in PRESET_KEYS})
    set("presets", presets)
    set("defaultPresetsSeeded", True)


def save_preset(name: str, values: dict) -> str:
    """Save or overwrite a preset. Returns the cleaned name. Raises ValueError for a bad name."""
    name = (name or "").strip()
    if not name or len(name) > 40:
        raise ValueError("Preset name must be 1 to 40 characters.")
    presets = get_presets()
    presets[name] = {k: values.get(k) for k in PRESET_KEYS}
    set("presets", presets)
    return name


def delete_presets(names) -> None:
    presets = get_presets()
    for n in names:
        presets.pop(n, None)
    set("presets", presets)


def rename_preset(old: str, new: str) -> str:
    new = (new or "").strip()
    presets = get_presets()
    if old not in presets:
        raise ValueError("Preset not found.")
    if not new or len(new) > 40:
        raise ValueError("Preset name must be 1 to 40 characters.")
    if new != old and new in presets:
        raise ValueError("A preset with that name already exists.")
    presets[new] = presets.pop(old)
    set("presets", presets)
    return new


def we_control(cmd: str) -> bool:
    """Run `wallpaper64.exe -control <cmd>` (cmd: 'stop' or 'play'). Returns False if WE is not found or fails."""
    we = pathlib.Path(load().get("weDir") or "")
    exe = next((we / n for n in ("wallpaper64.exe", "wallpaper32.exe") if (we / n).exists()), None)
    if not exe:
        return False
    try:
        subprocess.run([str(exe), "-control", cmd], timeout=5,
                       creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        return True
    except Exception:
        return False


# --- Self-Test ---

def selftest():
    print("=" * 60)
    print("RUNNING we_settings.py SELF-TEST")
    print("=" * 60)

    # 1. Test autodetect
    detected = autodetect()
    print(f"Autodetected: {detected}")

    # 2. Test validators
    # 2a: non-existent folder
    v, w, m = validate_workshop("C:\\non_existent_folder_abc123")
    assert not v and not w and "Not found" in m, f"Failed non-existent workshop test: {m}"
    print("  [PASS] Reject non-existent workshop folder")

    # 2b: valid workshop folder (if detected or using test dir)
    if detected.get("workshopDir"):
        v, w, m = validate_workshop(detected["workshopDir"])
        assert v, f"Failed workshop validation on detected path: {m}"
        print(f"  [PASS] Validate real workshop folder ({m})")

    # 2c: projects inside workshop safety rule
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = pathlib.Path(tmp)
        ws_dir = tmp_p / "workshop"
        ws_dir.mkdir()
        sub_proj = ws_dir / "inside_proj"
        sub_proj.mkdir()
        v, w, m = validate_projects(str(sub_proj), str(ws_dir))
        assert not v and "cannot be inside" in m, f"Safety rule failed: {m}"
        print("  [PASS] Reject projects inside workshop folder")

    # 2d: warn if not named myprojects
    with tempfile.TemporaryDirectory() as tmp:
        v, w, m = validate_projects(tmp)
        assert v and w and "not 'myprojects'" in m, f"Warning failed: {m}"
        print("  [PASS] Warn if projects folder not named 'myprojects'")

    # 3. Test atomic save, corrupt-file handling, and unknown fields
    settings_path = get_settings_path()
    orig_content = settings_path.read_text(encoding="utf-8") if settings_path.exists() else None

    try:
        # Atomic save + unknown key
        save({"workshopDir": "C:\\test\\ws", "projectsDir": "C:\\test\\proj", "extraKey": 12345})
        loaded = load()
        assert loaded.get("workshopDir") == "C:\\test\\ws"
        assert loaded.get("extraKey") == 12345
        assert loaded.get("v") == 1
        print("  [PASS] Atomic save and unknown keys preserved")

        # Corrupt file handling
        settings_path.write_text("{{{ INVALID JSON", encoding="utf-8")
        corrupt_load = load()
        assert corrupt_load == {}, f"Corrupted file did not return empty dict: {corrupt_load}"
        print("  [PASS] Corrupted file safely returns {}")

    finally:
        if orig_content is not None:
            settings_path.write_text(orig_content, encoding="utf-8")
        elif settings_path.exists():
            settings_path.unlink()

    print("=" * 60)
    print("ALL we_settings.py SELF-TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        print(f"Settings path: {get_settings_path()}")
        print(f"Current: {load()}")
        print(f"Autodetect: {autodetect()}")
