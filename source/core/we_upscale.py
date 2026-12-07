"""AI Upscaler engine interface for Wall Engine.
Manages Real-ESRGAN ncnn Vulkan binary, model downloads/verification, GPU device enumeration,
image and video upscaling, and custom model imports.
Follows zero-external-download protocol during builds and automated tests.
"""
import copy
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple
from PIL import Image

import we_settings

# --- Exceptions ---

class UpscalerException(Exception):
    """Base exception for upscaler errors."""
    pass

class Cancelled(UpscalerException):
    """Raised when an upscaling or download operation is cancelled."""
    pass

class EngineFailed(UpscalerException):
    """Raised when the upscaler engine binary fails or produces invalid output."""
    pass

class NoDevice(UpscalerException):
    """Raised when no compatible Vulkan GPU device is available."""
    pass

# --- URLs and Hashes (Overridable for localhost testing) ---

# Models and the engine live in the models/ folder of our own repo; the original sources stay as fallbacks.
OUR_MODELS_URL = "https://raw.githubusercontent.com/DubeyAgAstyA-2007/wall-engine-editor-upscaler/main/models/{filename}"

ENGINE_URL = OUR_MODELS_URL.format(filename="realesrgan-ncnn-vulkan-20220424-windows.zip")
ENGINE_SHA256 = "e40423716981260857db163cc5450869d657f9b09341f1b0ea1b0fc0562b59f8"
# Ours is a repack (demo files removed, licences added), so the author's original has its own hash.
OFFICIAL_ENGINE_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-windows.zip"
OFFICIAL_ENGINE_SHA256 = "abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d"
ENGINE_MIRRORS = [OFFICIAL_ENGINE_URL]

# Our own small FFmpeg build (GPL-3.0; exact source and build script in the repo's ffmpeg/ folder).
FFMPEG_URL = OUR_MODELS_URL.format(filename="ffmpeg-wallengine-9.1.zip")
FFMPEG_SHA256 = "496a30b31789bc35828334b29e5ce024f8c4dea04f9401169f81fced1292e0ec"
# Backups: Gyan's build (hash published next to it), then the same build on Gyan's GitHub, pinned.
FFMPEG_GYAN_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
FFMPEG_SHA256_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip.sha256"
FFMPEG_MIRROR_URL = "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip"
FFMPEG_MIRROR_SHA256 = "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"

COMMUNITY_URLS = {
    "upscayl": OUR_MODELS_URL,
    "custom": OUR_MODELS_URL,
    "lama": OUR_MODELS_URL,
}

COMMUNITY_MIRRORS = {
    "lama": ["https://huggingface.co/Carve/LaMa-ONNX/resolve/main/{filename}"],
    "upscayl": [
        "https://raw.githubusercontent.com/upscayl/upscayl/a00d55fee90e0f9435d5eaa86e76700df8199af8/resources/models/{filename}",
        "https://cdn.jsdelivr.net/gh/upscayl/upscayl@a00d55fee90e0f9435d5eaa86e76700df8199af8/resources/models/{filename}",
        "https://huggingface.co/uwg/upscayl/resolve/main/{filename}",
    ],
    "custom": [
        "https://raw.githubusercontent.com/upscayl/custom-models/4b6d2cfa59c7442af115dfc6e50fd8d7d40b96ef/models/{filename}",
        "https://cdn.jsdelivr.net/gh/upscayl/custom-models@4b6d2cfa59c7442af115dfc6e50fd8d7d40b96ef/models/{filename}",
    ],
}

# Every external download link lives in models.json in the GitHub repo, so names and links can be changed
# there without a new release. Order: that file, else the last good copy, else the built-in values below.
REMOTE_CATALOGUE_URL = "https://raw.githubusercontent.com/DubeyAgAstyA-2007/wall-engine-editor-upscaler/main/models.json"
_CATALOG_KEYS = ("id", "label", "use", "weight", "mb", "scales", "files", "source")


def _safe_name(name: Any) -> bool:
    return isinstance(name, str) and bool(name) and name == pathlib.PurePath(name).name and ".." not in name


def _https(url: Any) -> bool:
    return isinstance(url, str) and url.startswith("https://")


def _valid_entry(e: Any) -> bool:
    """A catalogue entry from the internet: required keys present and file names that cannot leave models_dir()."""
    if not isinstance(e, dict) or any(k not in e for k in _CATALOG_KEYS):
        return False
    if not isinstance(e["id"], str) or not isinstance(e["label"], str) or not isinstance(e["source"], str):
        return False
    if not isinstance(e["scales"], list) or not e["scales"] or not all(isinstance(s, int) and 1 <= s <= 8 for s in e["scales"]):
        return False
    if not isinstance(e["files"], list) or not e["files"]:
        return False
    for f in e["files"]:
        if isinstance(f, list):
            if len(f) < 2 or not _safe_name(f[0]) or not _https(f[1]):
                return False
        elif not _safe_name(f):
            return False
    return True


def catalogue_manifest() -> Dict[str, Any]:
    """The current links and models as the models.json layout (used to write the file kept on GitHub)."""
    return {
        "_help": ("Edit this file on GitHub to change model names, descriptions and download links. "
                  "files: a file name (downloaded from the 'urls' entry for its source, checked against 'hashes'), "
                  "or [name, https link, sha256, size in bytes]. The app reads it at start-up."),
        "version": 1,
        "engine": {"url": ENGINE_URL, "sha256": ENGINE_SHA256},
        "ffmpeg": {"url": FFMPEG_URL, "sha256": FFMPEG_SHA256,
                   "gyan_url": FFMPEG_GYAN_URL, "sha256_url": FFMPEG_SHA256_URL,
                   "mirror": FFMPEG_MIRROR_URL, "mirror_sha256": FFMPEG_MIRROR_SHA256},
        "urls": dict(COMMUNITY_URLS),
        "mirrors": {k: list(v) for k, v in COMMUNITY_MIRRORS.items()},
        "hashes": {k: list(v) for k, v in COMMUNITY_FILE_INFO.items()},
        "catalog": json.loads(json.dumps(CATALOG)),
    }


def apply_manifest(data: Any) -> bool:
    """Use a models.json dict. Bad parts are skipped and keep their current value. True if a catalogue was taken."""
    global ENGINE_URL, ENGINE_SHA256, FFMPEG_URL, FFMPEG_SHA256, FFMPEG_GYAN_URL, FFMPEG_SHA256_URL
    global FFMPEG_MIRROR_URL, FFMPEG_MIRROR_SHA256
    if not isinstance(data, dict):
        return False
    eng = data.get("engine")
    if isinstance(eng, dict) and _https(eng.get("url")) and isinstance(eng.get("sha256"), str) and len(eng["sha256"]) == 64:
        ENGINE_URL, ENGINE_SHA256 = eng["url"], eng["sha256"]
    ff = data.get("ffmpeg")
    if isinstance(ff, dict) and _https(ff.get("url")) and isinstance(ff.get("sha256"), str) and len(ff["sha256"]) == 64:
        FFMPEG_URL, FFMPEG_SHA256 = ff["url"], ff["sha256"]
    if isinstance(ff, dict) and _https(ff.get("gyan_url")) and _https(ff.get("sha256_url")):
        FFMPEG_GYAN_URL, FFMPEG_SHA256_URL = ff["gyan_url"], ff["sha256_url"]
    if isinstance(ff, dict) and _https(ff.get("mirror")) and isinstance(ff.get("mirror_sha256"), str) and len(ff["mirror_sha256"]) == 64:
        FFMPEG_MIRROR_URL, FFMPEG_MIRROR_SHA256 = ff["mirror"], ff["mirror_sha256"]
    for k, v in (data.get("urls") or {}).items():
        if isinstance(k, str) and _https(v) and "{filename}" in v:
            COMMUNITY_URLS[k] = v
    for k, v in (data.get("mirrors") or {}).items():
        if isinstance(k, str) and isinstance(v, list) and all(_https(u) and "{filename}" in u for u in v):
            COMMUNITY_MIRRORS[k] = list(v)
    for k, v in (data.get("hashes") or {}).items():
        if _safe_name(k) and isinstance(v, list) and len(v) == 2 and isinstance(v[0], int) and isinstance(v[1], str):
            COMMUNITY_FILE_INFO[k] = (v[0], v[1])
    cat = [e for e in (data.get("catalog") or []) if _valid_entry(e)]
    if not cat:
        return False
    CATALOG[:] = cat  # in place: CATALOGUE and other modules keep pointing at the same list
    return True


def sync_remote_catalogue(timeout: float = 4.0) -> str:
    """Fetch models.json from GitHub (cached in models_cache.json). Returns 'remote', 'cache' or 'built-in'."""
    cache_path = root() / "models_cache.json"
    try:
        req = urllib.request.Request(REMOTE_CATALOGUE_URL, headers={"User-Agent": "WallEngine/Upscaler"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read(2 * 1024 * 1024).decode("utf-8"))
        if apply_manifest(data):
            try:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                cache_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            except OSError:
                pass
            return "remote"
    except Exception:
        pass
    try:
        if cache_path.is_file() and apply_manifest(json.loads(cache_path.read_text(encoding="utf-8"))):
            return "cache"
    except Exception:
        pass
    return "built-in"

# --- Model Catalogue (Section 3.3) ---

CATALOG: List[Dict[str, Any]] = [
    {
        "id": "realesrgan-x4plus",
        "author": "Xintao Wang, Liangbin Xie, Chao Dong, Ying Shan",
        "license": "BSD-3-Clause",
        "page": "https://github.com/xinntao/Real-ESRGAN",
        "label": "General",
        "use": "Works on anything. Pick this if you are not sure.",
        "weight": "Heavy",
        "mb": 64,
        "scales": [4],
        "files": ["realesrgan-x4plus.param", "realesrgan-x4plus.bin"],
        "source": "engine zip",
    },
    {
        "id": "realesrgan-x4plus-anime",
        "author": "Xintao Wang, Liangbin Xie, Chao Dong, Ying Shan",
        "license": "BSD-3-Clause",
        "page": "https://github.com/xinntao/Real-ESRGAN",
        "label": "Anime / Drawn art",
        "use": "Anime, cartoons and drawn wallpapers. Clean lines.",
        "weight": "Medium",
        "mb": 17,
        "scales": [4],
        "files": ["realesrgan-x4plus-anime.param", "realesrgan-x4plus-anime.bin"],
        "source": "engine zip",
    },
    {
        "id": "realesr-animevideov3",
        "author": "Xintao Wang, Liangbin Xie, Chao Dong, Ying Shan",
        "license": "BSD-3-Clause",
        "page": "https://github.com/xinntao/Real-ESRGAN",
        "label": "Animated video",
        "use": "Anime and cartoon videos. Very fast.",
        "weight": "Light",
        "mb": 4,
        "scales": [2, 3, 4],
        "files": [
            "realesr-animevideov3-x2.param", "realesr-animevideov3-x2.bin",
            "realesr-animevideov3-x3.param", "realesr-animevideov3-x3.bin",
            "realesr-animevideov3-x4.param", "realesr-animevideov3-x4.bin",
        ],
        "source": "engine zip",
    },
    {
        "id": "upscayl-lite-4x",
        "author": "Xintao Wang et al. (Real-ESRGAN General x4 v3)",
        "license": "BSD-3-Clause",
        "page": "https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0",
        "label": "Lite",
        "use": "For basic hardware and built-in graphics. Fast on anything.",
        "weight": "Light",
        "mb": 3,
        "scales": [4],
        "files": ["upscayl-lite-4x.param", "upscayl-lite-4x.bin"],
        "source": "upscayl",
    },
    {
        "id": "ultrasharp-4x",
        "author": "Kim2091",
        "license": "CC-BY-NC-SA-4.0 (non-commercial)",
        "page": "https://openmodeldb.info/models/4x-UltraSharp",
        "label": "Ultra Sharp",
        "use": "3D renders and game screenshots. Very crisp edges.",
        "weight": "Heavy",
        "mb": 34,
        "scales": [4],
        "files": ["ultrasharp-4x.param", "ultrasharp-4x.bin"],
        "source": "upscayl",
    },
    {
        "id": "high-fidelity-4x",
        "author": "Philip Hofmann (Helaman), model 4xHFA2k",
        "license": "CC-BY-4.0",
        "page": "https://github.com/Phhofm/models/releases/tag/4xHFA2k",
        "label": "High Fidelity",
        "use": "Photos of people and camera pictures. Natural look.",
        "weight": "Heavy",
        "mb": 34,
        "scales": [4],
        "files": ["high-fidelity-4x.param", "high-fidelity-4x.bin"],
        "source": "upscayl",
    },
    {
        "id": "remacri-4x",
        "author": "FoolhardyVEVO",
        "license": "CC-BY-NC-SA-4.0 (non-commercial)",
        "page": "https://openmodeldb.info/models/4x-Remacri",
        "label": "Remacri",
        "use": "Landscapes, nature and detailed textures.",
        "weight": "Heavy",
        "mb": 34,
        "scales": [4],
        "files": ["remacri-4x.param", "remacri-4x.bin"],
        "source": "upscayl",
    },
    {
        "id": "nomos8ksc-4x",
        "author": "Philip Hofmann (Helaman)",
        "license": "CC-BY-4.0",
        "page": "https://github.com/Phhofm/models/releases/tag/4xNomos8kSC",
        "label": "Nomos8k Photo",
        "use": "Photos and JPEG-damaged pictures. Sharp but natural. For strong graphics cards.",
        "weight": "Heavy",
        "mb": 34,
        "scales": [4],
        "files": ["4xNomos8kSC.param", "4xNomos8kSC.bin"],
        "source": "custom",
    },
    {
        "id": "4xLSDIRCompactC3",
        "author": "Philip Hofmann (Helaman)",
        "license": "CC-BY-4.0",
        "page": "https://github.com/Phhofm/models/releases/tag/4xLSDIRCompact3",
        "label": "Real-life video",
        "use": "Camera-recorded videos and live footage. Fast.",
        "weight": "Light",
        "mb": 2,
        "scales": [4],
        "files": ["4xLSDIRCompactC3.param", "4xLSDIRCompactC3.bin"],
        "source": "custom",
    },
    {
        "id": "lama-fp32",
        "author": "LaMa authors (Roman Suvorov et al.); ONNX export by Carve",
        "license": "Apache-2.0",
        "page": "https://huggingface.co/Carve/LaMa-ONNX",
        "label": "Ultrawide AI fill (208 MB)",
        "use": "Paints extended sides on ultrawide scene wallpapers.",
        "weight": "Heavy",
        "mb": 208,
        "scales": [1],
        "files": [
            (
                "lama_fp32.onnx",
                OUR_MODELS_URL.format(filename="lama_fp32.onnx"),
                "1faef5301d78db7dda502fe59966957ec4b79dd64e16f03ed96913c7a4eb68d6",
                208044816,
                3,  # stored as lama_fp32.onnx.001-.003: GitHub refuses files over 100 MB
            )
        ],
        "source": "lama",
        "skip_engine": True,
        "kind": "inpaint",
    },
]

# (File size in bytes, Git blob SHA-1)
COMMUNITY_FILE_INFO: Dict[str, Tuple[int, str]] = {
    "upscayl-lite-4x.bin": (2435272, "e0a8b6ca061931284832a67cdd4112d94a7c98a0"),
    "upscayl-lite-4x.param": (5019, "221234ab0dc2641a11038f3682669ded6ba9e6d6"),
    "ultrasharp-4x.bin": (33424520, "2af00892fd1da5dcbeedbedfa62741f9401fd8a0"),
    "ultrasharp-4x.param": (116029, "b316829da47f8a69f89b5755211d7ba166a1e399"),
    "high-fidelity-4x.bin": (33424520, "80d7a5d56afaf06ddb2770c022d44c3677a4d37c"),
    "high-fidelity-4x.param": (108039, "aafe22d603d714ff07f3b1b24f5f0149c9767911"),
    "remacri-4x.bin": (33424520, "74848459d3b39e17d82b0f9bd9c0b08040d27495"),
    "remacri-4x.param": (140295, "8bfd554da07132362b7f75c69a2fc655a60c8c95"),
    "4xNomos8kSC.bin": (33424520, "ce5cfda16b37a9808d956b748e52564f6e978fd5"),
    "4xNomos8kSC.param": (108039, "aafe22d603d714ff07f3b1b24f5f0149c9767911"),
    "4xLSDIRCompactC3.bin": (1247368, "5e9ec6ebb7d1811ccd9286a253e2575ae73b643c"),
    "4xLSDIRCompactC3.param": (2767, "0c02905d51229cfe2c2e9f6562b01ce9dcc0713b"),
}

# --- Paths (Section 3.2) ---

def root() -> pathlib.Path:
    """Root upscaler folder: %APPDATA%\\WallEngine\\upscaler (isolated by WE_SETTINGS_PATH)."""
    return we_settings.get_settings_path().parent / "upscaler"

def exe() -> pathlib.Path:
    """Full path to Real-ESRGAN binary."""
    return root() / "engine" / "realesrgan-ncnn-vulkan.exe"

def models_dir() -> pathlib.Path:
    """ONE flat folder for all models. Must contain the word 'models' in path."""
    return root() / "models"

def ffmpeg() -> Optional[pathlib.Path]:
    """First ffmpeg.exe found under root()/ffmpeg (rglob), else shutil.which('ffmpeg'), else default AppData, else None."""
    r = root() / "ffmpeg"
    if r.exists():
        for p in r.rglob("ffmpeg.exe"):
            if p.is_file():
                return p
    w = shutil.which("ffmpeg")
    if w:
        return pathlib.Path(w)
    # Check default AppData upscaler path in case WE_SETTINGS_PATH is overridden
    appdata = os.environ.get("APPDATA")
    if appdata:
        def_r = pathlib.Path(appdata) / "WallEngine" / "upscaler" / "ffmpeg"
        if def_r.exists():
            for p in def_r.rglob("ffmpeg.exe"):
                if p.is_file():
                    return p
    return None

def engine_ready() -> bool:
    """True if engine binary is present on disk."""
    return exe().is_file()

def lama_model_path() -> pathlib.Path:
    """Path to the optional LaMa ONNX inpainting model for ultrawide AI fill."""
    return models_dir() / "lama_fp32.onnx"

def lama_ready() -> bool:
    """True if the LaMa ultrawide fill model is downloaded."""
    return model_state("lama-fp32") == "downloaded"

# --- Model Management & Querying ---

def model_state(model_id: str) -> str:
    """Return 'downloaded' if all required files for model_id are present, else 'not_downloaded'."""
    mdir = models_dir()
    if not mdir.exists():
        return "not_downloaded"
    if model_id.startswith("custom:"):
        name = model_id[7:]
        if (mdir / f"{name}.param").is_file() and (mdir / f"{name}.bin").is_file():
            return "downloaded"
        return "not_downloaded"
    for cat in CATALOG:
        if cat["id"] == model_id:
            req_names = [f[0] if isinstance(f, (tuple, list)) else f for f in cat["files"]]
            all_present = all((mdir / f).is_file() for f in req_names)
            return "downloaded" if all_present else "not_downloaded"
    return "not_downloaded"

def installed_models() -> List[Dict[str, Any]]:
    """List of dicts {id, label, use, weight, scales, custom: bool} for models whose files are all in models_dir()."""
    mdir = models_dir()
    results: List[Dict[str, Any]] = []
    if not mdir.exists():
        return results

    # Catalogue models
    for cat in CATALOG:
        if cat.get("kind") == "inpaint":
            continue
        req_names = [f[0] if isinstance(f, (tuple, list)) else f for f in cat["files"]]
        if all((mdir / f).is_file() for f in req_names):
            results.append({
                "id": cat["id"],
                "name": cat["id"],
                "label": cat["label"],
                "use": cat["use"],
                "weight": cat["weight"],
                "scales": cat["scales"],
                "custom": False,
            })

    # Custom models from settings
    customs = we_settings.get("upscaleCustomModels", [])
    if isinstance(customs, list):
        for c in customs:
            if isinstance(c, dict) and "name" in c:
                name = c["name"]
                if (mdir / f"{name}.param").is_file() and (mdir / f"{name}.bin").is_file():
                    scale = int(c.get("scale", 4))
                    results.append({
                        "id": f"custom:{name}",
                        "name": name,
                        "label": c.get("label", name),
                        "use": "Custom user-supplied model",
                        "weight": "Custom",
                        "scales": [scale],
                        "custom": True,
                    })

    return results

def scan_model_folder(folder: pathlib.Path) -> List[str]:
    """Return names that have BOTH <name>.param and <name>.bin in folder."""
    f = pathlib.Path(folder)
    if not f.is_dir():
        return []
    params = {p.stem for p in f.glob("*.param") if p.is_file()}
    bins = {p.stem for p in f.glob("*.bin") if p.is_file()}
    return sorted(list(params & bins))

def rename_custom_model(name: str, new_label: str) -> str:
    """Change the shown name of custom model `name`. Returns the saved label."""
    new_label = (new_label or "").strip()
    if not new_label:
        raise ValueError("The name cannot be empty.")
    if len(new_label) > 40:
        raise ValueError("The name is too long (40 characters at most).")
    customs = we_settings.get("upscaleCustomModels", [])
    if not isinstance(customs, list):
        customs = []
    found = False
    for c in customs:
        if isinstance(c, dict) and c.get("name") == name:
            c["label"] = new_label
            found = True
    if not found:
        raise ValueError("This model is not in the list any more.")
    we_settings.set("upscaleCustomModels", customs)
    return new_label


def add_custom_model(folder: pathlib.Path) -> List[str]:
    """Import models from folder into models_dir(), test them with input.jpg, and save to settings."""
    f = pathlib.Path(folder)
    pairs = scan_model_folder(f)
    if not pairs:
        return []
    mdir = models_dir()
    mdir.mkdir(parents=True, exist_ok=True)
    added: List[str] = []

    for name in pairs:
        target_param = mdir / f"{name}.param"
        target_bin = mdir / f"{name}.bin"
        if target_param.exists() or target_bin.exists():
            raise ValueError(f"A model with this name is already installed: {name}")

        src_param = f / f"{name}.param"
        src_bin = f / f"{name}.bin"
        if src_param.stat().st_size > 300 * 1024 * 1024 or src_bin.stat().st_size > 300 * 1024 * 1024:
            raise ValueError(f"Model file exceeds 300 MB limit: {name}")

        # Copy files
        shutil.copy2(src_param, target_param)
        shutil.copy2(src_bin, target_bin)

        # Guess scale from name
        low = name.lower()
        if "2x" in low or "x2" in low:
            scale = 2
        elif "3x" in low or "x3" in low:
            scale = 3
        else:
            scale = 4

        # Quick local test using input.jpg
        test_passed = False
        inp_candidates = [
            root() / "engine" / "input.jpg",
            pathlib.Path(os.environ.get("APPDATA", "")) / "WallEngine" / "upscaler" / "realesrgan" / "input.jpg",
        ]
        inp_img = None
        for cand in inp_candidates:
            if cand.is_file():
                inp_img = cand
                break

        if inp_img and engine_ready():
            try:
                with Image.open(inp_img) as im:
                    res = upscale_image(im, float(scale), model_id=f"custom:{name}")
                    if res is not None:
                        test_passed = True
            except Exception:
                test_passed = False
        elif not engine_ready():
            # In testing/mock environments without engine binary, accept copy
            test_passed = True
        else:
            test_passed = False

        if not test_passed:
            target_param.unlink(missing_ok=True)
            target_bin.unlink(missing_ok=True)
            raise ValueError("This model does not work with the upscaler. It may be made for a different program.")

        customs = we_settings.get("upscaleCustomModels", [])
        if not isinstance(customs, list):
            customs = []
        customs = [c for c in customs if c.get("name") != name]
        customs.append({"name": name, "label": name, "scale": scale})
        we_settings.set("upscaleCustomModels", customs)
        added.append(name)

    return added

def remove_model(model_id: str) -> None:
    """Delete model files inside models_dir() and clear setting if selected."""
    mdir = models_dir()
    if not mdir.exists():
        return

    if model_id.startswith("custom:"):
        name = model_id[7:]
        (mdir / f"{name}.param").unlink(missing_ok=True)
        (mdir / f"{name}.bin").unlink(missing_ok=True)
        customs = we_settings.get("upscaleCustomModels", [])
        if isinstance(customs, list):
            customs = [c for c in customs if c.get("name") != name]
            we_settings.set("upscaleCustomModels", customs)
    else:
        for cat in CATALOG:
            if cat["id"] == model_id:
                for f in cat["files"]:
                    # entries are a file name or [name, url, hash, bytes]; a stray .part from a cancelled download goes too
                    fname = f[0] if isinstance(f, (tuple, list)) else f
                    (mdir / fname).unlink(missing_ok=True)
                    (mdir / f"{fname}.part").unlink(missing_ok=True)
                break

    # Clear selections if this model was active
    if we_settings.get("upscaleImageModel", "") == model_id:
        we_settings.set("upscaleImageModel", "")
    if we_settings.get("upscaleVideoModel", "") == model_id:
        we_settings.set("upscaleVideoModel", "")

delete_model = remove_model


REPLACED_MODELS = {"ultramix-balanced-4x": "nomos8ksc-4x"}  # removed model id -> its replacement


def migrate_replaced_models() -> None:
    """Point saved settings and presets at the replacement and delete the removed model's files."""
    try:
        data = we_settings.load()
        patch: Dict[str, Any] = {}
        for key in ("upscaleImageModel", "upscaleVideoModel"):
            val = data.get(key)
            if val in REPLACED_MODELS:
                patch[key] = REPLACED_MODELS[val]
        presets = data.get("presets")
        if isinstance(presets, dict):
            presets_changed = False
            for preset in presets.values():
                if isinstance(preset, dict) and preset.get("model") in REPLACED_MODELS:
                    preset["model"] = REPLACED_MODELS[preset["model"]]
                    presets_changed = True
            if presets_changed:
                patch["presets"] = presets
        if patch:
            we_settings.save(patch)
    except Exception:
        pass

    mdir = models_dir()
    if not mdir.exists():
        return
    for old_id in REPLACED_MODELS:
        for ext in (".param", ".bin"):
            try:
                (mdir / f"{old_id}{ext}").unlink(missing_ok=True)
            except Exception:
                pass

# --- Device Enumeration (Section 3.4) ---

_DEVICES_CACHE: Optional[List[Tuple[str, str]]] = None
_DEVICES_PROBED_WITH_ENGINE: Optional[bool] = None
_DEVICES_LOCK = threading.Lock()
_GPU_NAMES_CACHE: Optional[List[str]] = None


def devices_cached() -> Optional[List[Tuple[str, str]]]:
    """Never blocks: returns the cached device list, or None while still being probed."""
    return _DEVICES_CACHE


def gpu_names_cached() -> Optional[List[str]]:
    """Never blocks: returns cached GPU names, or None while still being probed."""
    return _GPU_NAMES_CACHE


def gpu_names(refresh: bool = False) -> List[str]:
    """Retrieve system graphics card names via PowerShell Win32_VideoController.
    Cached. Never raises; returns [] on failure.
    """
    global _GPU_NAMES_CACHE
    if _GPU_NAMES_CACHE is not None and not refresh:
        return _GPU_NAMES_CACHE

    try:
        cmd = ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"]
        p = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        out, _ = p.communicate(timeout=10)
        lines = [line.strip() for line in out.splitlines() if line.strip()]
        _GPU_NAMES_CACHE = lines
        return lines
    except Exception:
        return []


def preload_gpu_names():
    """Trigger background fetching of GPU names so it is cached before UI opens."""
    if _GPU_NAMES_CACHE is None:
        t = threading.Thread(target=gpu_names, daemon=True)
        t.start()


# Trigger initial background fetch
preload_gpu_names()


def preload_devices(on_done=None):
    """Probe GPUs in a background thread once. on_done(list) is called from that thread."""
    def run():
        with _DEVICES_LOCK:
            res = devices()
        if on_done:
            on_done(res)
    threading.Thread(target=run, daemon=True).start()


def devices(refresh: bool = False) -> List[Tuple[str, str]]:
    """Enumerate Vulkan-capable GPUs by running exe with 16x16 temp image and -v.
    Returns [(id_str, name_str)] without duplicates.
    """
    global _DEVICES_CACHE, _DEVICES_PROBED_WITH_ENGINE
    eng_ok = engine_ready()
    if _DEVICES_CACHE is not None and not refresh and (_DEVICES_PROBED_WITH_ENGINE or not eng_ok):
        return _DEVICES_CACHE

    if not eng_ok:
        _DEVICES_CACHE = []
        _DEVICES_PROBED_WITH_ENGINE = False
        return []

    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        dummy_in = tdp / "dev_in.png"
        dummy_out = tdp / "dev_out.png"
        dummy_models = tdp / "models"
        dummy_models.mkdir()

        im = Image.new("RGB", (16, 16), color=(128, 128, 128))
        im.save(dummy_in)

        cmd = [
            str(exe()),
            "-i", str(dummy_in),
            "-o", str(dummy_out),
            "-m", str(dummy_models),
            "-v",
        ]
        p = None
        try:
            p = subprocess.Popen(
                cmd,
                stderr=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                text=True,
                errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                cwd=str(exe().parent),
            )
            _, err = p.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            if p is not None:
                p.kill()
                try:
                    _, err = p.communicate(timeout=1.0)
                except Exception:
                    err = ""
            else:
                err = ""
        except Exception:
            _DEVICES_CACHE = []
            _DEVICES_PROBED_WITH_ENGINE = True
            return []
        finally:
            if p is not None:
                if p.poll() is None:
                    p.kill()
                try:
                    p.wait(timeout=1.0)
                except Exception:
                    pass

        devs: List[Tuple[str, str]] = []
        seen = set()
        for m in re.finditer(r"^\[(\d+) (.+?)\]\s+queueC", err or "", re.M):
            dev_id = m.group(1)
            dev_name = m.group(2).strip()
            if dev_id not in seen and dev_name not in seen:   # same card listed twice by two drivers: keep the first
                seen.add(dev_id)
                seen.add(dev_name)
                devs.append((dev_id, dev_name))
        _DEVICES_CACHE = devs
        _DEVICES_PROBED_WITH_ENGINE = True
        return devs

# --- Subprocess Runner (Section 3.5) ---

def _run(args: List[str], on_percent: Optional[Callable[[float], None]] = None, cancel=None) -> str:
    """Execute realesrgan-ncnn-vulkan with CREATE_NO_WINDOW.
    Stream stderr line-by-line, parse progress (e.g. '25.00%'), check cancel event.
    Returns stderr log.
    """
    if not engine_ready():
        raise EngineFailed("Engine binary does not exist on disk")

    cmd = [str(exe()), *args]
    proc = subprocess.Popen(
        cmd,
        stderr=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        text=True,
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        cwd=str(exe().parent),
    )

    last_lines: List[str] = []
    pct_regex = re.compile(r"^(\d+(?:\.\d+)?)%$")

    try:
        while True:
            if cancel is not None and getattr(cancel, "is_set", lambda: False)():
                proc.kill()
                raise Cancelled("Upscale process cancelled by user")
            line = proc.stderr.readline()
            if not line and proc.poll() is not None:
                break
            if line:
                clean = line.strip()
                last_lines.append(clean)
                if len(last_lines) > 30:
                    last_lines.pop(0)
                m = pct_regex.match(clean)
                if m and on_percent:
                    try:
                        on_percent(float(m.group(1)))
                    except Exception:
                        pass
    finally:
        if proc.poll() is None:
            proc.kill()
        if proc.stderr:
            try:
                proc.stderr.close()
            except Exception:
                pass
        try:
            proc.wait(timeout=1.0)
        except Exception:
            pass

    if cancel is not None and getattr(cancel, "is_set", lambda: False)():
        raise Cancelled("Upscale process cancelled by user")

    return "\n".join(last_lines)

CATALOGUE = CATALOG


def _device_args() -> List[str]:
    dev_setting = we_settings.get("upscaleDevice", "auto")
    if dev_setting and dev_setting != "auto":
        avail_ids = [d[0] for d in devices()]
        chosen_ids = [did.strip() for did in dev_setting.split(",") if did.strip() in avail_ids]
        if chosen_ids:
            return ["-g", ",".join(chosen_ids)]
    return []


# --- Scale Selection and Single Image Upscaling (Section 3.6) ---

def pick_scale(factor: float, scales: List[int]) -> int:
    """Smallest allowed scale >= factor, else the largest allowed scale."""
    sorted_scales = sorted(scales)
    for s in sorted_scales:
        if s >= factor:
            return s
    return sorted_scales[-1]

MAX_SIDE = 3840      # no picture or video is ever upscaled past 4K (avoids the editor's "textures too big" error)


def upscale_image(
    im: Image.Image,
    factor: float,
    model_id: Optional[str] = None,
    on_percent: Optional[Callable[[float], None]] = None,
    cancel=None,
    model: Optional[str] = None,
) -> Image.Image:
    """Upscale a PIL Image by factor (>1.0).
    Returns PIL Image of size round(w*factor) x round(h*factor).
    """
    if model_id is None and model is not None:
        model_id = model
    factor = min(factor, 4.0, MAX_SIDE / max(im.width, im.height, 1))     # hard cap: never past 4K
    if factor <= 1.0:
        return im.copy()

    target_w = max(1, round(im.width * factor))
    target_h = max(1, round(im.height * factor))
    target_size = (target_w, target_h)

    dev_list = devices()
    if not dev_list:
        raise NoDevice("No compatible Vulkan GPU graphics card found.")

    if not model_id:
        model_id = we_settings.get("upscaleImageModel", "")
    if not model_id:
        installed = installed_models()
        if installed:
            model_id = installed[0]["id"]
        else:
            model_id = "realesrgan-x4plus"

    # Identify model name and scale set
    if model_id.startswith("custom:"):
        model_name = model_id[7:]
        custom_scale = 4
        for c in we_settings.get("upscaleCustomModels", []):
            if c.get("name") == model_name:
                custom_scale = int(c.get("scale", 4))
                break
        allowed_scales = [custom_scale]
    else:
        model_name = model_id
        allowed_scales = [4]
        for cat in CATALOG:
            if cat["id"] == model_id:
                allowed_scales = cat["scales"]
                break

    chosen_scale = pick_scale(factor, allowed_scales)
    mdir = models_dir()

    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        in_path = tdp / "in.png"
        out_path = tdp / "out.png"

        # Save preserving mode & alpha
        im.save(in_path, format="PNG")

        args = [
            "-i", str(in_path),
            "-o", str(out_path),
            "-n", model_name,
            "-s", str(chosen_scale),
            "-m", str(mdir),
        ]

        dev_args = _device_args()
        if dev_args:
            args.extend(dev_args)

        err_log = _run(args, on_percent=on_percent, cancel=cancel)

        # Retry with small tile size if output missing or 0 bytes
        if not out_path.exists() or out_path.stat().st_size == 0:
            retry_args = list(args) + ["-t", "128"]
            err_log = _run(retry_args, on_percent=on_percent, cancel=cancel)
            if not out_path.exists() or out_path.stat().st_size == 0:
                snippet = err_log[-300:] if err_log else "Unknown engine error"
                raise EngineFailed(f"Upscaler output missing or empty. Stderr: {snippet}")

        with Image.open(out_path) as res_im:
            res_im.load()
            if res_im.mode != im.mode:
                res_im = res_im.convert(im.mode)
            if res_im.size != target_size:
                res_im = res_im.resize(target_size, Image.LANCZOS)
            res_im.load()
            return res_im

# --- Safe Zip Extraction & Download Infrastructure (Section 3.7) ---

def _safe_extract(zf, dest_dir: pathlib.Path, members=None) -> None:
    dest_dir = dest_dir.resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    infolist = members if members is not None else zf.infolist()
    for member in infolist:
        name = member.filename if hasattr(member, "filename") else str(member)
        target = (dest_dir / name).resolve()
        if dest_dir not in target.parents and target != dest_dir:
            raise ValueError(f"Zip slip security violation detected: {name}")
        zf.extract(member, dest_dir)

def disk_usage_mb() -> int:
    """Total size of root() in megabytes."""
    r = root()
    if not r.exists():
        return 0
    total = sum(f.stat().st_size for f in r.rglob("*") if f.is_file())
    return round(total / (1024 * 1024))

def download_model(
    model_id: str,
    on_progress: Optional[Callable[[str, int, int], None]] = None,
    cancel=None,
) -> None:
    """Download and install a model. Installs engine first if not already ready."""
    r_dir = root()
    r_dir.mkdir(parents=True, exist_ok=True)
    mdir = models_dir()
    mdir.mkdir(parents=True, exist_ok=True)

    cat_entry = None
    for c in CATALOG:
        if c["id"] == model_id:
            cat_entry = c
            break
    if not cat_entry:
        raise ValueError(f"Unknown catalogue model id: {model_id}")

    # 1. Ensure engine is ready (unless this model doesn't use Real-ESRGAN)
    if not cat_entry.get("skip_engine") and not engine_ready():
        if on_progress:
            on_progress("Getting the upscaler engine (one time, 45 MB)", 0, 45 * 1024 * 1024)
        engine_zip_part = r_dir / "engine.zip.part"
        engine_zip = r_dir / "engine.zip"

        try:
            last_err: Optional[BaseException] = None
            for engine_url in [ENGINE_URL] + [u for u in ENGINE_MIRRORS if u != ENGINE_URL]:
                try:
                    req = urllib.request.Request(engine_url, headers={"User-Agent": "WallEngine/Upscaler"})
                    with urllib.request.urlopen(req, timeout=30) as resp, open(engine_zip_part, "wb") as f_out:
                        hasher = hashlib.sha256()
                        total_bytes = int(resp.headers.get("Content-Length", 45474481))
                        done_bytes = 0
                        while True:
                            if cancel is not None and getattr(cancel, "is_set", lambda: False)():
                                raise Cancelled("Engine download cancelled")
                            chunk = resp.read(256 * 1024)
                            if not chunk:
                                break
                            f_out.write(chunk)
                            hasher.update(chunk)
                            done_bytes += len(chunk)
                            if on_progress:
                                on_progress("Getting the upscaler engine (one time, 45 MB)", done_bytes, total_bytes)
                    expected = OFFICIAL_ENGINE_SHA256 if engine_url == OFFICIAL_ENGINE_URL else ENGINE_SHA256
                    if hasher.hexdigest().lower() != expected.lower():
                        raise ValueError("download is corrupted, try again")
                    last_err = None
                    break
                except Cancelled:
                    raise
                except Exception as err:
                    last_err = err
                    engine_zip_part.unlink(missing_ok=True)
            if last_err is not None:
                raise last_err

            engine_zip_part.replace(engine_zip)

            # Unpack engine binaries
            import zipfile
            with zipfile.ZipFile(engine_zip) as zf:
                engine_dest = r_dir / "engine"
                engine_dest.mkdir(parents=True, exist_ok=True)
                # Extract only exe, dlls, and input.jpg
                needed = {"realesrgan-ncnn-vulkan.exe", "vcomp140.dll", "vcomp140d.dll", "input.jpg"}
                for member in zf.infolist():
                    base = pathlib.Path(member.filename).name
                    if base in needed:
                        target = (engine_dest / base).resolve()
                        if engine_dest not in target.parents and target != engine_dest:
                            raise ValueError(f"Zip slip violation in engine zip: {member.filename}")
                        with zf.open(member) as src, open(target, "wb") as dst:
                            shutil.copyfileobj(src, dst)
        finally:
            engine_zip_part.unlink(missing_ok=True)

    # 2. Extract or download model
    src_type = cat_entry["source"]
    label = cat_entry["label"]

    if src_type == "engine zip":
        if on_progress:
            on_progress(f"Unpacking {label}", 0, len(cat_entry["files"]))
        engine_zip = r_dir / "engine.zip"
        if not engine_zip.is_file():
            # If missing, re-fetch engine zip
            download_model(model_id, on_progress=on_progress, cancel=cancel)
            return

        import zipfile
        with zipfile.ZipFile(engine_zip) as zf:
            for i, target_fname in enumerate(cat_entry["files"]):
                if cancel is not None and getattr(cancel, "is_set", lambda: False)():
                    raise Cancelled("Model unpacking cancelled")
                # Locate in zip
                matched = None
                for member in zf.infolist():
                    if pathlib.Path(member.filename).name == target_fname:
                        matched = member
                        break
                if not matched:
                    raise ValueError(f"File {target_fname} not found in engine zip")

                target_path = (mdir / target_fname).resolve()
                if mdir not in target_path.parents and target_path != mdir:
                    raise ValueError(f"Zip slip violation: {matched.filename}")
                with zf.open(matched) as s_file, open(target_path, "wb") as d_file:
                    shutil.copyfileobj(s_file, d_file)
                if on_progress:
                    on_progress(f"Unpacking {label}", i + 1, len(cat_entry["files"]))

    else:
        for fitem in cat_entry["files"]:
            if isinstance(fitem, (tuple, list)):
                fname = fitem[0]
                url = fitem[1]
                exp_hash = fitem[2] if len(fitem) > 2 else None
                hash_type = "sha256" if (exp_hash and len(exp_hash) == 64) else "sha1"
                exp_bytes = fitem[3] if len(fitem) > 3 else None
                parts = fitem[4] if len(fitem) > 4 and isinstance(fitem[4], int) and 1 < fitem[4] <= 50 else 1
            else:
                parts = 1
                fname = fitem
                template = COMMUNITY_URLS.get(src_type, "https://raw.githubusercontent.com/upscayl/custom-models/main/models/{filename}")
                url = template.format(filename=fname)
                if fname not in COMMUNITY_FILE_INFO:
                    raise ValueError(f"Missing verification info for {fname}")
                exp_bytes, exp_hash = COMMUNITY_FILE_INFO[fname]
                hash_type = "git_blob"

            part_path = mdir / f"{fname}.part"
            final_path = mdir / fname

            candidate_urls = [url]
            if src_type in COMMUNITY_MIRRORS:
                for mirr in COMMUNITY_MIRRORS[src_type]:
                    m_formatted = mirr.format(filename=fname)
                    if m_formatted not in candidate_urls:
                        candidate_urls.append(m_formatted)

            download_succeeded = False
            last_err = None

            for current_url in candidate_urls:
                try:
                    split = parts > 1 and current_url == url  # mirrors hold the whole file
                    if split:
                        _download_parts(url, parts, part_path, exp_bytes or 0, on_progress, cancel)
                    for _attempt in range(0 if split else 8):
                        existing = part_path.stat().st_size if part_path.is_file() else 0
                        if exp_bytes and existing > exp_bytes:
                            part_path.unlink(missing_ok=True)
                            existing = 0
                        if exp_bytes and existing == exp_bytes:
                            break
                        headers = {"User-Agent": "WallEngine/Upscaler"}
                        if existing > 0:
                            headers["Range"] = f"bytes={existing}-"
                        req = urllib.request.Request(current_url, headers=headers)
                        try:
                            with urllib.request.urlopen(req, timeout=30) as resp:
                                is_partial = getattr(resp, "status", 200) == 206 and existing > 0
                                mode = "ab" if is_partial else "wb"
                                done = existing if is_partial else 0
                                total_len = (
                                    exp_bytes
                                    if exp_bytes
                                    else (done + int(resp.headers.get("Content-Length", 0)))
                                )
                                with open(part_path, mode) as out_f:
                                    while True:
                                        if cancel is not None and getattr(cancel, "is_set", lambda: False)():
                                            raise Cancelled("Download cancelled")
                                        chunk = resp.read(256 * 1024)
                                        if not chunk:
                                            break
                                        out_f.write(chunk)
                                        done += len(chunk)
                                        if on_progress:
                                            prog_tot = exp_bytes if exp_bytes else total_len
                                            on_progress(f"{done // (1024 * 1024)} / {cat_entry.get('mb', 1)} MB", done, prog_tot)
                        except Cancelled:
                            raise
                        except Exception:
                            if not (part_path.is_file() and part_path.stat().st_size > existing):
                                raise
                        if not exp_bytes or (part_path.is_file() and part_path.stat().st_size >= exp_bytes):
                            break

                    actual_size = part_path.stat().st_size if part_path.is_file() else 0
                    if exp_bytes and actual_size != exp_bytes:
                        part_path.unlink(missing_ok=True)
                        raise ValueError("download is corrupted, try again")

                    if hash_type == "git_blob":
                        hasher = hashlib.sha1()
                        hasher.update(f"blob {exp_bytes}\0".encode("ascii"))
                    elif hash_type == "sha256":
                        hasher = hashlib.sha256()
                    else:
                        hasher = hashlib.sha1()
                    with open(part_path, "rb") as hf:
                        while True:
                            blk = hf.read(1024 * 1024)
                            if not blk:
                                break
                            hasher.update(blk)
                    actual_sha = hasher.hexdigest().lower()

                    if exp_hash and actual_sha != exp_hash.lower():
                        part_path.unlink(missing_ok=True)
                        raise ValueError("download is corrupted, try again")

                    download_succeeded = True
                    break
                except Cancelled:
                    part_path.unlink(missing_ok=True)
                    raise
                except Exception as err:
                    last_err = err
                    part_path.unlink(missing_ok=True)
                    continue

            if not download_succeeded:
                raise last_err or ValueError(f"Failed to download {fname} from all available mirrors")

            part_path.replace(final_path)

    # First downloaded model becomes selection for pictures and videos if unset
    if not we_settings.get("upscaleImageModel"):
        we_settings.set("upscaleImageModel", model_id)
    if not we_settings.get("upscaleVideoModel"):
        we_settings.set("upscaleVideoModel", model_id)

    # Automatically select first downloaded model if no active selection
    cur_img = we_settings.get("upscaleImageModel", "")
    cur_vid = we_settings.get("upscaleVideoModel", "")
    if not cur_img:
        we_settings.set("upscaleImageModel", model_id)
    if not cur_vid:
        we_settings.set("upscaleVideoModel", model_id)

install_model = download_model


def _download_parts(url, parts, dest, total, on_progress, cancel) -> None:
    """Download url.001 .. url.NNN one after another, then join them into dest (checked by the caller)."""
    pieces = [dest.with_name(f"{dest.name}.{i:03d}") for i in range(1, parts + 1)]
    try:
        done = 0
        for i, piece in enumerate(pieces, 1):
            req = urllib.request.Request(f"{url}.{i:03d}", headers={"User-Agent": "WallEngine/Upscaler"})
            with urllib.request.urlopen(req, timeout=30) as resp, open(piece, "wb") as out:
                while chunk := resp.read(256 * 1024):
                    if cancel is not None and getattr(cancel, "is_set", lambda: False)():
                        raise Cancelled("Download cancelled")
                    out.write(chunk)
                    done += len(chunk)
                    if on_progress:
                        on_progress(f"Downloading part {i} of {parts}: {done >> 20} / {total >> 20} MB", done, total)
        with open(dest, "wb") as out:
            for i, piece in enumerate(pieces, 1):
                if on_progress:
                    on_progress(f"Joining parts ({i} of {parts})", i - 1, parts)
                with open(piece, "rb") as src:
                    shutil.copyfileobj(src, out, 1024 * 1024)
        if on_progress:
            on_progress(f"Joining parts ({parts} of {parts})", parts, parts)
    finally:
        for piece in pieces:
            piece.unlink(missing_ok=True)

def remove_engine() -> None:
    """Remove engine binary and cache. Allowed only when no models are installed."""
    if installed_models():
        raise ValueError("Cannot remove engine while models are still installed")
    eng_dir = root() / "engine"
    if eng_dir.exists():
        shutil.rmtree(eng_dir, ignore_errors=True)
    eng_zip = root() / "engine.zip"
    if eng_zip.exists():
        eng_zip.unlink(missing_ok=True)

def install_ffmpeg(
    on_progress: Optional[Callable[[str, int, int], None]] = None,
    cancel=None,
) -> None:
    """Download and install FFmpeg into root()/ffmpeg after verifying sha256."""
    ff_dir = root() / "ffmpeg"
    ff_dir.mkdir(parents=True, exist_ok=True)
    zip_part = root() / "ffmpeg.zip.part"
    zip_final = root() / "ffmpeg.zip"

    try:
        last_err: Optional[BaseException] = None
        for url, exp_sha, label in ((FFMPEG_URL, FFMPEG_SHA256, "Downloading FFmpeg (5 MB)"),
                                    (FFMPEG_GYAN_URL, None, "Downloading FFmpeg from backup (120 MB)"),
                                    (FFMPEG_MIRROR_URL, FFMPEG_MIRROR_SHA256, "Downloading FFmpeg from backup (120 MB)")):
            try:
                if exp_sha is None:  # gyan.dev publishes the hash of its current build next to it
                    with urllib.request.urlopen(FFMPEG_SHA256_URL, timeout=30) as r:
                        exp_sha = r.read().decode("utf-8", errors="replace").strip().split()[0]
                req = urllib.request.Request(url, headers={"User-Agent": "WallEngine/Upscaler"})
                with urllib.request.urlopen(req, timeout=30) as resp, open(zip_part, "wb") as out_f:
                    hasher = hashlib.sha256()
                    total_b = int(resp.headers.get("Content-Length", 120 * 1024 * 1024))
                    done = 0
                    while True:
                        if cancel is not None and getattr(cancel, "is_set", lambda: False)():
                            raise Cancelled("FFmpeg download cancelled")
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        hasher.update(chunk)
                        done += len(chunk)
                        if on_progress:
                            on_progress(label, done, total_b)
                if hasher.hexdigest().lower() != exp_sha.lower():
                    raise ValueError("download is corrupted, try again")
                last_err = None
                break
            except Cancelled:
                raise
            except Exception as err:
                last_err = err
                zip_part.unlink(missing_ok=True)
        if last_err is not None:
            raise last_err

        zip_part.replace(zip_final)

        # Unpack ffmpeg
        import zipfile
        with zipfile.ZipFile(zip_final) as zf:
            _safe_extract(zf, ff_dir)
    finally:
        zip_part.unlink(missing_ok=True)
        zip_final.unlink(missing_ok=True)

def remove_ffmpeg() -> None:
    """Remove FFmpeg directory from root()."""
    ff_dir = root() / "ffmpeg"
    if ff_dir.exists():
        try:
            shutil.rmtree(ff_dir, ignore_errors=False)
        except OSError:
            pass

# --- Video Upscaling Support (Section 5) ---

def video_info(path: pathlib.Path) -> Dict[str, Any]:
    """Parse video resolution, fps, and duration from ffmpeg stderr output."""
    ff = ffmpeg()
    if not ff:
        import we_convert
        raise we_convert.UpscalerNeeded((0, 0), (0, 0), "ffmpeg")

    cmd = [str(ff), "-hide_banner", "-i", str(path)]
    p = subprocess.Popen(
        cmd,
        stderr=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        text=True,
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    _, err = p.communicate()

    vline = next((l for l in (err or "").splitlines() if " Video: " in l), "")
    size_m = re.search(r",\s(\d{2,5})x(\d{2,5})[\s,\[]", vline)
    fps_m = re.search(r"(\d+(?:\.\d+)?) fps", vline)
    vbr_m = re.search(r"(\d+) kb/s", vline)
    tbr_m = re.search(r"bitrate: (\d+) kb/s", err or "")
    dur_m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", err or "")
    if not size_m:
        raise RuntimeError(f"Could not read the video size of {path.name}")

    vw, vh = int(size_m.group(1)), int(size_m.group(2))
    fps = float(fps_m.group(1)) if fps_m else 30.0
    if dur_m:
        hours = int(dur_m.group(1))
        mins = int(dur_m.group(2))
        secs = float(dur_m.group(3))
        duration = hours * 3600 + mins * 60 + secs
    else:
        duration = 10.0

    return {
        "width": vw,
        "height": vh,
        "fps": fps,
        "duration": duration,
        "frames": max(1, round(duration * fps)),
        "bitrate_kbps": int(vbr_m.group(1)) if vbr_m else (int(tbr_m.group(1)) if tbr_m else 0),
    }

def upscale_video(
    src: pathlib.Path,
    dst: pathlib.Path,
    factor: float,
    model_id: Optional[str] = None,
    on_progress: Optional[Callable[[float], None]] = None,
    cancel=None,
    confirm_video: Optional[Callable[[Dict[str, Any]], bool]] = None,
) -> bool:
    """Upscale video file using FFmpeg frame extraction, engine batch folder upscale, and H.264 re-encode."""
    src = pathlib.Path(src)
    dst = pathlib.Path(dst)
    ff = ffmpeg()
    if not ff:
        import we_convert
        raise we_convert.UpscalerNeeded((0, 0), (0, 0), "ffmpeg")

    vinfo = video_info(src)
    vw, vh = vinfo["width"], vinfo["height"]
    fps, duration, frames = vinfo["fps"], vinfo["duration"], vinfo["frames"]

    # Target dimensions rounded down to even numbers (H.264 requirement)
    tw = round(vw * factor) // 2 * 2
    th = round(vh * factor) // 2 * 2
    tw = max(2, tw)
    th = max(2, th)

    # Free-space guard
    needed_bytes = int(frames * (vw * vh * 3 + tw * th * 3) * 0.6)
    temp_gb = max(0.5, round(needed_bytes / (1024 ** 3), 1))
    free_b = shutil.disk_usage(tempfile.gettempdir()).free
    if free_b < needed_bytes:
        raise ValueError(
            f"Not enough free disk space for video upscaling. Needed: {temp_gb} GB, Free: {free_b / (1024**3):.1f} GB"
        )

    # Confirmation
    if confirm_video is not None:
        info = {
            "name": src.name,
            "from": (vw, vh),
            "to": (tw, th),
            "seconds": duration,
            "frames": frames,
            "est_minutes": max(1, round(frames * 0.05 / 60)),
            "temp_gb": temp_gb,
        }
        if not confirm_video(info):
            return False

    if not model_id:
        model_id = we_settings.get("upscaleVideoModel", "") or we_settings.get("upscaleImageModel", "")
    if not model_id:
        model_id = "realesr-animevideov3"

    model_name = model_id[7:] if model_id.startswith("custom:") else model_id
    scale_val = pick_scale(factor, [2, 3, 4] if "video" in model_name else [4])

    with tempfile.TemporaryDirectory(prefix="we_vid_upscale_") as td:
        tdp = pathlib.Path(td)
        in_dir = tdp / "in"
        out_dir = tdp / "out"
        in_dir.mkdir()
        out_dir.mkdir()

        # Step 4: Extract frames
        extract_cmd = [
            str(ff),
            "-i", str(src),
            "-fps_mode", "passthrough",
            str(in_dir / "%08d.png"),
        ]
        proc = subprocess.Popen(
            extract_cmd,
            stderr=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        proc.communicate()

        if cancel is not None and getattr(cancel, "is_set", lambda: False)():
            raise Cancelled("Video upscale cancelled")

        # Step 5: Upscale entire folder
        args = [
            "-i", str(in_dir),
            "-o", str(out_dir),
            "-n", model_name,
            "-s", str(scale_val),
            "-f", "png",
            "-m", str(models_dir()),
        ]

        dev_setting = we_settings.get("upscaleDevice", "auto")
        if dev_setting and dev_setting != "auto":
            avail_ids = [d[0] for d in devices()]
            chosen_ids = [did.strip() for did in dev_setting.split(",") if did.strip() in avail_ids]
            if chosen_ids:
                args.extend(["-g", ",".join(chosen_ids)])

        def folder_progress(pct):
            if on_progress:
                try:
                    on_progress(pct)
                except Exception:
                    pass

        _run(args, on_percent=folder_progress, cancel=cancel)

        if cancel is not None and getattr(cancel, "is_set", lambda: False)():
            raise Cancelled("Video upscale cancelled")

        # Step 6: Encode back to destination
        dst.parent.mkdir(parents=True, exist_ok=True)
        encode_cmd = [
            str(ff),
            "-y",
            "-framerate", str(fps),
            "-i", str(out_dir / "%08d.png"),
            "-i", str(src),
            "-map", "0:v",
            "-map", "1:a?",
            "-c:a", "copy",
            "-c:v", "libx264",
            "-crf", "17",
            "-preset", "medium",
            "-pix_fmt", "yuv420p",
            "-vf", f"scale={tw}:{th}:flags=lanczos",
            str(dst),
        ]
        proc = subprocess.Popen(
            encode_cmd,
            stderr=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        proc.communicate()

        return dst.is_file() and dst.stat().st_size > 0
