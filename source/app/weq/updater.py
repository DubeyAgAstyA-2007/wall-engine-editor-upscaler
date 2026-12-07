"""App self-updater and installer-picked pending model helpers (no Qt widgets)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, Signal

import we_settings
import we_upscale
from weq.version import REPO

LATEST_API = f"https://api.github.com/repos/{REPO}/releases/latest"
_ALLOWED_HOSTS = ("github.com", "objects.githubusercontent.com")
_MAX_API_BYTES = 2 * 1024 * 1024
_REG_PENDING_PATH = r"Software\WallEngine\PendingModels"


class UpdateRelay(QObject):
    """Thread-safe signal relay for background update downloads."""

    progress = Signal(int, int)
    done = Signal(object)
    error = Signal(str)


def _is_allowed_url(url: Any) -> bool:
    if not isinstance(url, str) or not url:
        return False
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and host in _ALLOWED_HOSTS


def _parse_version(value: Any) -> Optional[tuple[int, ...]]:
    if not isinstance(value, str):
        return None
    s = value.strip()
    if s.startswith(("v", "V")):
        s = s[1:]
    if not s:
        return None
    parts = s.split(".")
    if any(not p or not p.isdigit() or not p.isascii() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def is_newer(remote: Any, local: Any) -> bool:
    """Compare dotted integer version strings (leading 'v' allowed)."""
    rv = _parse_version(remote)
    lv = _parse_version(local)
    if rv is None or lv is None:
        return False
    n = max(len(rv), len(lv))
    rv_pad = rv + (0,) * (n - len(rv))
    lv_pad = lv + (0,) * (n - len(lv))
    return rv_pad > lv_pad


def latest_release(timeout: float = 6) -> Optional[dict[str, Any]]:
    """Fetch the latest GitHub release metadata, or None on any error."""
    try:
        req = urllib.request.Request(
            LATEST_API,
            headers={
                "User-Agent": "WallEngine-Updater",
                "Accept": "application/vnd.github+json",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(_MAX_API_BYTES)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            return None
        tag = str(data.get("tag_name") or "").strip()
        if not tag:
            return None
        version = tag[1:] if tag.startswith(("v", "V")) else tag
        assets: list[dict[str, Any]] = []
        for item in data.get("assets") or []:
            if isinstance(item, dict):
                assets.append({
                    "name": str(item.get("name") or ""),
                    "url": str(item.get("browser_download_url") or ""),
                    "size": int(item.get("size") or 0),
                })
        return {
            "version": version,
            "tag": tag,
            "url": str(data.get("html_url") or ""),
            "notes": str(data.get("body") or ""),
            "assets": assets,
        }
    except Exception:
        return None


def is_portable() -> bool:
    """True when running as a frozen portable zip layout."""
    if not getattr(sys, "frozen", False):
        return False
    try:
        return (Path(sys.executable).parent.parent / "portable-setup.ps1").exists()
    except OSError:
        return False


def pick_asset(assets: list[dict[str, Any]], portable: bool) -> Optional[dict[str, Any]]:
    """Select the matching GitHub release asset for portable or MSI installs."""
    suffix = "-portable.zip" if portable else "-x64.msi"
    for asset in assets or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        url = str(asset.get("url") or "")
        if name.endswith(suffix) and _is_allowed_url(url):
            return asset
    return None


def download(
    asset: dict[str, Any],
    dest_dir: Path | str,
    on_progress: Optional[Callable[[int, int], None]] = None,
    cancel: Optional[Any] = None,
) -> Path:
    """Download an asset to dest_dir via a .part file and verify its size."""
    url = str(asset.get("url") or "")
    if not _is_allowed_url(url):
        raise ValueError("Untrusted download URL")
    raw_name = str(asset.get("name") or "")
    name = Path(raw_name).name
    if not name or name != raw_name or ".." in name:
        raise ValueError("Invalid asset filename")

    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    final_path = dest / name
    part_path = dest / f"{name}.part"
    expected_size = int(asset.get("size") or 0)

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "WallEngine-Updater"})
        with urllib.request.urlopen(req, timeout=30) as resp, open(part_path, "wb") as fh:
            hdr_len = resp.headers.get("Content-Length") if hasattr(resp, "headers") else None
            total = expected_size or (int(hdr_len) if hdr_len and str(hdr_len).isdigit() else 0)
            done = 0
            while True:
                if cancel is not None and getattr(cancel, "is_set", lambda: False)():
                    raise RuntimeError("Download cancelled")
                chunk = resp.read(64 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if on_progress is not None:
                    on_progress(done, total)

        actual_size = part_path.stat().st_size
        if expected_size > 0 and actual_size != expected_size:
            raise ValueError(f"Downloaded size ({actual_size}) does not match expected size ({expected_size})")

        part_path.replace(final_path)
        return final_path
    except Exception:
        part_path.unlink(missing_ok=True)
        raise


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    root = dest_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            target = (root / member.filename).resolve()
            if target != root and root not in target.parents:
                raise ValueError(f"Unsafe archive path: {member.filename}")
        zf.extractall(root)


def install(path: Path | str, portable: bool) -> None:
    """Launch the downloaded installer or portable updater script, then quit the app."""
    pkg = Path(path)
    if not portable:
        subprocess.Popen(["msiexec", "/i", str(pkg), "/passive"])
    else:
        stage_dir = Path(tempfile.mkdtemp(prefix="we_update_"))
        _safe_extract_zip(pkg, stage_dir)
        src_dir = stage_dir / "WallEngineEditor"
        if not src_dir.is_dir():
            src_dir = stage_dir

        exe_path = Path(sys.executable).resolve()
        exe_dir = exe_path.parent
        pid = os.getpid()
        cmd_path = stage_dir.parent / f"we_update_{pid}.cmd"
        script = (
            "@echo off\r\n"
            "chcp 65001 >nul\r\n"
            "setlocal\r\n"
            ":waitloop\r\n"
            f'tasklist /NH /FI "PID eq {pid}" 2>nul | findstr /R "\\<{pid}\\>" >nul\r\n'
            "if not errorlevel 1 (\r\n"
            "    ping -n 2 127.0.0.1 >nul\r\n"
            "    goto waitloop\r\n"
            ")\r\n"
            f'robocopy "{src_dir}" "{exe_dir}" /E /R:5 /W:1 >nul\r\n'
            f'start "" "{exe_path}"\r\n'
            f'rmdir /S /Q "{stage_dir}" 2>nul\r\n'
            '(goto) 2>nul & del "%~f0"\r\n'
        )
        cmd_path.write_text(script, encoding="utf-8")
        subprocess.Popen(
            ["cmd.exe", "/c", str(cmd_path)],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is not None:
        app.quit()


def _is_safe_model_id(mid: Any) -> bool:
    return (
        isinstance(mid, str)
        and bool(mid)
        and "/" not in mid
        and "\\" not in mid
        and ".." not in mid
    )


def pending_models() -> list[str]:
    """Return safe, known, un-installed model ids requested by settings or installer registry."""
    raw: list[Any] = []
    stored = we_settings.get("pendingModels", [])
    if isinstance(stored, list):
        raw.extend(stored)

    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_PENDING_PATH) as key:
                idx = 0
                while True:
                    try:
                        name, _val, _typ = winreg.EnumValue(key, idx)
                        raw.append(name)
                        idx += 1
                    except OSError:
                        break
        except Exception:
            pass

    catalog_ids = {
        entry.get("id")
        for entry in (we_upscale.CATALOG or [])
        if isinstance(entry, dict) and entry.get("id")
    }

    result: list[str] = []
    seen: set[str] = set()
    for mid in raw:
        if not _is_safe_model_id(mid) or mid in seen or mid not in catalog_ids:
            continue
        try:
            state = we_upscale.model_state(mid)
            if state in ("installed", "downloaded"):
                continue
        except Exception:
            pass
        seen.add(mid)
        result.append(mid)
    return result


def clear_pending_models(ids: list[str]) -> None:
    """Remove ids from the pendingModels setting and installer registry key."""
    remove_set = {str(mid) for mid in (ids or [])}
    cur = we_settings.get("pendingModels", [])
    if isinstance(cur, list):
        remaining = [m for m in cur if m not in remove_set]
        we_settings.set("pendingModels", remaining)

    if sys.platform == "win32" and remove_set:
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                _REG_PENDING_PATH,
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                for mid in remove_set:
                    try:
                        winreg.DeleteValue(key, mid)
                    except OSError:
                        pass
        except Exception:
            pass
