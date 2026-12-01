"""Turn a Steam Workshop wallpaper folder into an editor-ready wallpaper project.

scene  : scene.pkg is unpacked and every .tex is turned back into what the editor itself keeps:
         a source image (PNG/JPG) + <name>.tex-json compile options. No .tex is left, no norecompile hack.
video/web/application : files are copied unchanged, only the Workshop link is removed so "Open in Editor" shows.
Usage: python we_convert.py <workshop_id | folder> [out_root] [--resize WxH] [--upscale]
"""
import hashlib, json, os, pathlib, shutil, struct, subprocess, sys, tempfile, time
import re
import we_tex, we_unpack, we_upscale

_EDITABLE_TAIL = re.compile(r" \(editable(?: \d+)?\)$")      # tag added to every converted wallpaper's name

class UpscalerNeeded(Exception):
    """Raised when the chosen size is larger than the wallpaper and no upscaler was given. args: (native_wh, target_wh, [missing])"""
    pass

class FileLockedError(Exception):
    """The finished result is ready in `stage`, but files in `final` are open in another program."""
    def __init__(self, stage, final, locked):
        super().__init__(f"{len(locked)} file(s) are in use: " + ", ".join(p.name for p in locked[:3]))
        self.stage, self.final, self.locked = pathlib.Path(stage), pathlib.Path(final), list(locked)


STAGING_DIR = "_wallpaper_editable_staging"


def _staging_root(out_root):
    p = pathlib.Path(out_root) / STAGING_DIR
    p.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(p), 0x2)   # hidden
    return p


def _retry(fn, tries=10, wait=0.3):
    for i in range(tries):
        try:
            return fn()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(wait)
        except OSError as e:
            if getattr(e, "winerror", None) not in (5, 32, 33) or i == tries - 1:
                raise
            time.sleep(wait)


def publish_staged(stage, final, log=print):
    """Move the finished `stage` folder to `final`. Raises FileLockedError (stage kept) if files stay locked."""
    stage, final = pathlib.Path(stage), pathlib.Path(final)
    if not final.exists():
        _retry(lambda: os.replace(stage, final))
        return final
    backup = final.with_name(final.name + f".old-{int(time.time())}")
    try:
        _retry(lambda: os.replace(final, backup))          # whole-folder swap: fails if any file inside is open
        _retry(lambda: os.replace(stage, final))
        shutil.rmtree(backup, ignore_errors=True)
        return final
    except OSError:
        if backup.exists() and not final.exists():
            os.replace(backup, final)                       # put the old folder back before trying per file
    manifest = stage / "_files.json"
    if manifest.exists():
        new_rel = {pathlib.Path(x) for x in json.loads(manifest.read_text(encoding="utf-8"))}
    else:
        new_rel = {p.relative_to(stage) for p in stage.rglob("*") if p.is_file()}
        manifest.write_text(json.dumps([str(x) for x in new_rel]), encoding="utf-8")
    locked = []
    for rel in sorted(new_rel):
        f, dest = stage / rel, final / rel
        if not f.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            _retry(lambda: os.replace(f, dest), tries=5)
        except OSError:
            locked.append(dest)
    if locked:
        raise FileLockedError(stage, final, locked)          # moved files stay moved; retry moves only the rest
    for old in list(final.rglob("*")):                      # remove files the new result no longer has
        if old.is_file() and old.relative_to(final) not in new_rel:
            try: old.unlink()
            except OSError: pass
    shutil.rmtree(stage, ignore_errors=True)
    return final

def get_workshop_dir() -> pathlib.Path:
    try:
        import we_settings
        ws = we_settings.get("workshopDir")
        if ws: return pathlib.Path(ws)
        det = we_settings.autodetect().get("workshopDir")
        if det: return pathlib.Path(det)
    except Exception: pass
    return we_unpack.WORKSHOP


def get_projects_dir() -> pathlib.Path:
    try:
        import we_settings
        pr = we_settings.get("projectsDir")
        if pr: return pathlib.Path(pr)
        det = we_settings.autodetect().get("projectsDir")
        if det: return pathlib.Path(det)
    except Exception: pass
    return pathlib.Path(r"C:\Program Files (x86)\Steam\steamapps\common\wallpaper_engine\projects\myprojects")


def get_we_dir(projects_dir=None) -> pathlib.Path:
    if projects_dir:
        return pathlib.Path(projects_dir).parent.parent
    return get_projects_dir().parent.parent


def __getattr__(name):
    if name == "WORKSHOP": return get_workshop_dir()
    if name == "OUT_ROOT": return get_projects_dir()
    if name == "WE": return get_we_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


FMT = {0: "rgba8888", 4: "dxt5", 6: "dxt3", 7: "dxt1", 8: "rg88", 9: "r8", 12: "bc7"}   # resourcecompiler64 names


def saved_values(wid, projects_dir=None):
    """User's non-default property values (config.json keys them by .../<id>/scene.pkg)."""
    found = {}
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(k, str) and k.endswith(f"/{wid}/scene.pkg") and isinstance(v, dict):
                    found.update(next(iter(v.values()), {}))   # shortcut: first monitor only
                else: walk(v)
        elif isinstance(o, list):
            for v in o: walk(v)
    try: walk(json.loads((get_we_dir(projects_dir) / "config.json").read_text(encoding="utf-8-sig")))
    except OSError: pass
    return found


Q = {"scale": 1.0, "q": None, "floor": False}      # size-target pass: extra scale factor and JPEG quality for opaque colour images


def _fit(im, size, like=None):
    """Shrink to just cover the display (and by the size-target factor); never enlarge.
    like: sizes of all frames of an image sequence; they share one factor so their sizes stay in proportion."""
    s = min(1.0, max(max(size[0] / w, size[1] / h) for w, h in (like or [im.size]))) if size else 1.0
    if not Q.get("floor"):
        s *= Q["scale"]
    if s >= 1: return im
    return im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), we_tex.Image.LANCZOS)


def _add(stem, ext):
    """stem + ext. Path.with_suffix would eat the end of a dotted name like "0.5 Lens Flare"."""
    return stem.with_name(stem.name + ext)


_IMG_EXT = (".png", ".jpg", ".jpeg", ".mp4", ".gif", ".webm", ".tex")


def _present(out, rel):
    """True if original file `rel` (posix, relative to out) still exists in out, as itself or as what a .tex becomes."""
    f = out / rel
    if f.exists():
        return True
    if rel.lower().endswith((".png", ".jpg", ".jpeg")):          # the converter may swap png <-> jpg
        return any(_add(out / rel.rsplit(".", 1)[0], e).exists() for e in (".png", ".jpg", ".jpeg"))
    if rel.lower().endswith(".tex"):
        base = out / rel[:-4]
        if any(_add(base, e).exists() for e in _IMG_EXT) or _add(base, ".tex-json").exists():
            return True
        return any(base.parent.glob(glob_escape(base.name) + "_0000.*"))
    return False


def glob_escape(n):
    import glob
    return glob.escape(n)


def _safety_net(pkg, out, before, log, actions):
    """Nothing the wallpaper had may go missing: restore any original file the conversion lost (a texture, effect, shader, model...).
    before: set of posix paths that existed right after unpacking. Returns how many files were restored."""
    missing = [r for r in sorted(before) if not _present(out, r)]
    if not missing:
        return 0
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="we_restore_"))
    n = 0
    try:
        we_unpack.unpack(pkg, tmp)
        for r in missing:
            src, dst = tmp / r, out / r
            if src.is_file():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                n += 1
                log(f"  restored missing file: {r}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if n:
        actions.append(f"Safety net: restored {n} file(s) the conversion had lost, so no effect or texture is missing")
    return n


def _save(im, dest, fmt, lossy=True):
    if lossy and Q["q"] and fmt in (0, 4, 6, 7, 12) and im.getextrema()[3] == (255, 255):
        im.convert("RGB").save(dest.with_suffix(".jpg"), quality=Q["q"], subsampling=0)   # opaque colour map: JPEG
        dest.unlink(missing_ok=True); return
    if fmt == 9: im = im.convert("L")                  # R8 stays single channel
    elif fmt in (0, 4, 6, 7, 12, 8) and im.getextrema()[3] == (255, 255): im = im.convert("RGB")   # drop an unused alpha
    im.save(dest)


def _puppet_stems(out):
    """Texture stems used by puppet models: their mesh is laid out in the original pixel size, so they must never be resized."""
    keep = set()
    for m in (out / "models").rglob("*.json"):
        try: md = json.loads(m.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError): continue
        if not (isinstance(md, dict) and md.get("puppet") and md.get("material")): continue
        try: mat = json.loads((out / md["material"]).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError): continue
        for ps in mat.get("passes", []):
            keep.update(f"materials/{x}" for x in ps.get("textures", []) if x)
    return keep


def _layer_stems(out):
    """Main texture (first texture of each pass) of every model in models/*.json (top level only, not models/workshop)."""
    stems = set()
    mdir = out / "models"
    if not mdir.exists():
        return stems
    for m in mdir.glob("*.json"):
        try: md = json.loads(m.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError): continue
        if not (isinstance(md, dict) and md.get("material")): continue
        try: mat = json.loads((out / md["material"]).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError): continue
        for ps in mat.get("passes", []):
            texs = ps.get("textures", [])
            if texs and texs[0]:
                stems.add(f"materials/{texs[0]}")
    return stems


def apply_upscaled(out, entry, im):
    """Write im (PIL image) over entry["file"] in project folder `out`, then keep the layer's on-screen size.
    Used after a successful retry or a manual replacement."""
    out = pathlib.Path(out).resolve()
    dest = (out / entry["file"]).resolve()
    if out not in dest.parents and dest != out:
        raise ValueError("path is outside the project folder")
    fmt = entry.get("fmt", 0)
    _save(im, dest.with_suffix(".png"), fmt, lossy=False)     # same writer as the converter (keeps R8 / alpha rules)
    if dest.suffix.lower() != ".png" and dest.exists():
        dest.unlink()   # a .jpg original is replaced by the .png
    entry["file"] = dest.with_suffix(".png").relative_to(out).as_posix()
    stem = entry.get("stem") or dest.stem
    stem_rel = dest.relative_to(out).as_posix()
    orig = entry.get("orig", im.size)
    _release_autosize(out, {
        stem: tuple(orig),
        stem_rel: tuple(orig),
        f"materials/{dest.stem}": tuple(orig),
        f"materials/{dest.stem}.tex": tuple(orig),
    })


MAX_SIDE = we_upscale.MAX_SIDE      # hard 4K cap: remaking a 1440p copy used to stack another upscale on top (8K)


def _cap_up(up, w, h):
    """Upscale factor limited so the longest side stays within MAX_SIDE; None when there is no room left to grow."""
    if not up: return None
    up = min(up, MAX_SIDE / max(w, h, 1))
    return up if up > 1.02 else None


def _release_autosize(out, shrunk):
    """A model with autosize:true takes its layer size from the texture's pixels, so a shrunk texture would shrink the layer
    when the editor opens the project. Dropping the flag keeps the scene.json object size (the original size)."""
    n = 0
    for m in (out / "models").rglob("*.json"):
        try: md = json.loads(m.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError): continue
        if not (isinstance(md, dict) and md.get("autosize") and md.get("material")): continue
        try: mat = json.loads((out / md["material"]).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError): continue
        tex = [f"materials/{x}" for ps in mat.get("passes", []) for x in ps.get("textures", [])[:1] if x]
        if any((x in shrunk) or (pathlib.Path(x).stem in shrunk) or (x.rsplit(".", 1)[0] in shrunk if x.lower().endswith((".tex", ".png", ".jpg", ".jpeg")) else False) for x in tex):
            del md["autosize"]
            m.write_text(json.dumps(md, indent=1) + "\n", encoding="utf-8"); n += 1
    return n


def _resize_loose_images(out, size, up, keep, layer_stems, shrunk, image_model, cancel_evt, report):
    """Unpackaged scene: resize or upscale the plain .png/.jpg textures in materials/. Returns how many files changed.
    keep: stems that must never be resized (puppet textures). layer_stems: main layer textures, the only ones that are upscaled."""
    mat = out / "materials"
    if not mat.is_dir():
        return 0
    changed = 0
    for f in sorted(mat.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            continue
        rel_stem = f.with_suffix("").relative_to(out).as_posix()
        if rel_stem in keep:
            continue
        # shortcut: image-sequence frames (_0000) and variants (_v1) are left alone; handle them if users ask
        tail = f.stem.rsplit("_", 1)[-1]
        if "_" in f.stem and ((len(tail) == 4 and tail.isdigit()) or (tail[:1] == "v" and tail[1:].isdigit())):
            continue
        with we_tex.Image.open(f) as im0:
            im0.load()
            im = im0.copy()
        new = im
        up_i = _cap_up(up, im.width, im.height)
        if up_i and rel_stem in layer_stems:
            try:
                if up_i * Q["scale"] > 1:
                    new = we_upscale.upscale_image(im, up_i, model_id=image_model, cancel=cancel_evt)
                    if Q["scale"] < 1.0:
                        new = _fit(new, None)
                else:
                    new = _fit(im, None)
            except we_upscale.EngineFailed as e:
                reason = str(e).strip().splitlines()[-1][:200]
                if report is not None and "upscale_failed" in report:
                    report["upscale_failed"].append({
                        "kind": "image", "file": f.relative_to(out).as_posix(), "stem": rel_stem, "fmt": 0,
                        "orig": list(im.size), "want": [round(im.width * up_i), round(im.height * up_i)],
                        "factor": float(up_i), "reason": reason,
                    })
                new = im
        else:
            new = _fit(im, size)
        if new.size == im.size:
            continue
        shrunk[rel_stem] = im.size
        if f.suffix.lower() in (".jpg", ".jpeg"):
            new.convert("RGB").save(f, quality=95, subsampling=0)
        else:
            new.save(f)
        changed += 1
    return changed


def convert_tex(tex_path, mat, size=None, keep_size=False, shrunk=None,
                up=None, model_id=None, cancel=None, on_pct=None, rel_path="",
                cache_dir=None, report=None, parsed_tex=None):
    """Replace tex_path by source image(s) + .tex-json. Returns a short note.
    keep_size: never resize this texture. shrunk: dict that gets {stem: (orig_w, orig_h)} when the base image was resized."""
    t = parsed_tex if parsed_tex is not None else we_tex.parse(tex_path.read_bytes())
    if t.tail.startswith(b"TEXS"):      # sprite sheet: its frame table lives only inside the .tex, so plain pictures would lose it
        return "sprite sheet kept as is"
    if keep_size:
        size = None
        up = None
    lossy = not keep_size
    resized = None      # ((old_w, old_h), (new_w, new_h)) when the base image changed size
    stem = tex_path.with_suffix("")
    tj = {}
    if t.is_video:
        _add(stem, ".mp4").write_bytes(t.images[0][0]["data"])
        note = "video"
    else:
        raw = t.image_format != -1
        d0 = t.images[0][0]
        if raw and not d0["lz4"] and t.image_count == 1 and not size and not (lossy and (Q["q"] or Q["scale"] != 1)) and not up:
            ext = {2: ".jpg", 13: ".png"}[t.image_format]      # keep the original payload byte-for-byte
            _add(stem, ext).write_bytes(d0["data"])
        else:
            for i in range(t.image_count):
                dest = _add(stem, ".png") if t.image_count == 1 else stem.with_name(f"{stem.name}_{i:04d}.png")
                im = we_tex.decode(t, i, 0)
                if up:
                    cached_file = None
                    if cache_dir:
                        cache_key = hashlib.sha1(f"{rel_path}:{up}".encode("utf-8")).hexdigest() + ".png"
                        cached_file = cache_dir / cache_key

                    if cached_file and cached_file.is_file():
                        with we_tex.Image.open(cached_file) as c_im:
                            c_im.load()
                            fi = _fit(c_im, None) if Q["scale"] < 1.0 else c_im
                    else:
                        try:
                            if up * Q["scale"] > 1:
                                upscaled = we_upscale.upscale_image(im, up, model_id=model_id, on_percent=on_pct, cancel=cancel)
                                if cached_file:
                                    upscaled.save(cached_file, format="PNG")
                                fi = _fit(upscaled, None) if Q["scale"] < 1.0 else upscaled
                            else:
                                fi = _fit(im, None)
                        except we_upscale.EngineFailed as e:
                            reason = str(e).strip().splitlines()[-1][:200]
                            sys.stderr.write(f"  upscale failed for {rel_path}: {reason}, kept original size\n")
                            if report is not None and "upscale_failed" in report:
                                report["upscale_failed"].append({
                                    "kind": "image",
                                    "file": rel_path.replace(".tex", ".png"),
                                    "stem": stem.relative_to(mat.parent).as_posix(),
                                    "fmt": t.format,
                                    "orig": list(im.size),
                                    "want": [round(im.width * up), round(im.height * up)],
                                    "factor": float(up),
                                    "reason": reason,
                                })
                            fi = im
                else:
                    fi = _fit(im, size, [(f[0]["w"], f[0]["h"]) for f in t.images] if t.image_count > 1 else None) if lossy else im

                if i == 0 and fi.size != im.size:
                    resized = (im.size, fi.size)
                    if shrunk is not None:
                        shrunk[stem.relative_to(mat.parent).as_posix()] = im.size
                _save(fi, dest, t.format, lossy)
        nvar = 0
        if t.variants:
            opts = []
            for slot, cond in t.variants:
                if slot == 0 or not d0["variants"]: continue
                _s, _w, _h, vfl, vdata, _xy = next(v for v in d0["variants"] if v[0] == slot)
                if vfl in (2, 13) and not size and not (lossy and (Q["q"] or Q["scale"] != 1)) and not up:                 # keep the native JPEG/PNG payload untouched
                    f = stem.with_name(f"{stem.name}_v{slot}" + {2: ".jpg", 13: ".png"}[vfl]); f.write_bytes(vdata)
                else:
                    f = stem.with_name(f"{stem.name}_v{slot}.png")
                    _save(_fit(we_tex.decode(t, 0, 0, slot), size) if lossy else we_tex.decode(t, 0, 0, slot), f, t.format, lossy)
                f = f if f.exists() else f.with_suffix(".jpg")
                opts.append({"file": f.relative_to(mat).as_posix(), "variantcondition": cond})
            if opts: tj["variants"] = [{"options": opts}]; nvar = len(opts)
        note = f"fmt{t.format} x{t.image_count} variants={nvar}"
        if resized:
            (ow, oh), (nw, nh) = resized
            note = f"{'upscaled' if nw > ow else 'downscaled'} {ow}x{oh} -> {nw}x{nh}, " + note
        tj["format"] = FMT.get(t.format, "rgba8888")
        if (t.tex_w, t.tex_h) == (t.img_w, t.img_h) and (t.img_w & (t.img_w - 1) or t.img_h & (t.img_h - 1)):
            tj["nonpoweroftwo"] = True
        if t.flags & 1: tj["nointerpolation"] = True
        if t.flags & 2: tj["clampuvs"] = True
        if len(t.images[0]) == 1: tj["nomip"] = True
        if t.image_count > 1: tj["imagesequence"] = True
    if tj: _add(stem, ".tex-json").write_text(json.dumps(tj, indent="\t") + "\n")
    tex_path.unlink()
    return note


VIDEO_CRF_LADDER = (23, 26, 29, 32)


def _encode_video(ff, src, dest, w, h, info, max_bytes, log):
    """Re-encode src to w x h. Keep the first try that is under max_bytes. Returns (ok, out_bytes, crf)."""
    src_px = info["width"] * info["height"]
    cap = max(1500, int((info.get("bitrate_kbps") or 8000) * (w * h) / src_px))      # kb/s scaled by pixel count
    if max_bytes and info.get("duration"):
        cap = min(cap, max(300, int(max_bytes * 8 / 1000 / info["duration"] * 0.92)))   # leave room for audio
    best = None
    for crf in VIDEO_CRF_LADDER:
        tmp = dest.with_name(dest.stem + f"_crf{crf}.mp4")
        cmd = [str(ff), "-y", "-loglevel", "error", "-i", str(src),
               "-vf", f"scale={w}:{h}:flags=lanczos", "-c:v", "libx264", "-preset", "medium",
               "-crf", str(crf), "-maxrate", f"{cap}k", "-bufsize", f"{cap * 2}k",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:a", "copy", str(tmp)]
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                           creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        if r.returncode != 0 or not tmp.is_file():
            log(f"  video encode failed (crf {crf}): {(r.stderr or '')[-300:]}")
            continue
        size = tmp.stat().st_size
        if best is None or size < best[1]:
            if best: best[0].unlink(missing_ok=True)
            best = (tmp, size, crf)
        else:
            tmp.unlink(missing_ok=True)
        if size < max_bytes:
            break
    if best is None:
        return False, 0, None
    os.replace(best[0], dest)
    return best[1] < max_bytes, best[1], best[2]


LADDER = [(None, 1.0), (92, 1.0), (88, .9), (84, .8), (80, .7), (76, .6), (72, .5), (68, .4), (64, .3)]


def folder_mb(p): return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1e6


def fit_mb(p, tex_copy=False):
    """Folder size for the size-limit check. tex_copy adds each loose picture again: the editor writes a .tex next to every PNG/JPG on apply."""
    fs = [f for f in p.rglob("*") if f.is_file()]
    extra = sum(f.stat().st_size for f in fs if f.suffix.lower() in (".png", ".jpg", ".jpeg")) if tex_copy else 0
    return (sum(f.stat().st_size for f in fs) + extra) / 1e6


def convert(src, out_root=None, size=None, log=print, target_mb=None, progress=None, upscaler=False, report=None, wide_fill=None, tex_copy=False, floor=False):
    """size=(w,h): shrink to cover that resolution. target_mb: keep lowering quality/scale until the folder fits (tex_copy: also leave room for the editor's .tex copies)."""
    out_root = out_root or get_projects_dir()

    # Cleanup leftovers older than 1 day
    try:
        staging_dir = pathlib.Path(out_root) / STAGING_DIR
        if staging_dir.is_dir():
            for p in staging_dir.iterdir():
                try:
                    if time.time() - p.stat().st_mtime > 86400:
                        shutil.rmtree(p, ignore_errors=True)
                except Exception: pass
            if not any(staging_dir.iterdir()):
                try: staging_dir.rmdir()
                except Exception: pass
        for p in pathlib.Path(out_root).glob("*.old-*"):
            try:
                if time.time() - p.stat().st_mtime > 86400:
                    shutil.rmtree(p, ignore_errors=True)
            except Exception: pass
    except Exception: pass

    p = pathlib.Path(src)
    if not p.exists(): p = get_workshop_dir() / str(src)
    try:
        is_video = str(json.loads((p / "project.json").read_text(encoding="utf-8-sig")).get("type", "")).lower() == "video"
    except Exception:
        is_video = False
    ladder = LADDER[:1] if is_video else (LADDER if target_mb else LADDER[:1])

    stage = final = None
    try:
        with tempfile.TemporaryDirectory(prefix="we_ai_cache_") as cache_td:
            cache_dir = pathlib.Path(cache_td)
            Q["floor"] = bool(floor)
            for idx, (q, sc) in enumerate(ladder, 1):
                if stage: shutil.rmtree(stage, ignore_errors=True)
                Q.update(q=q, scale=1.0 if floor else sc)
                attempt_note = f" (attempt {idx})" if target_mb and len(ladder) > 1 else ""
                stage, final = _convert(
                    src, out_root, size, log, progress=progress, attempt_note=attempt_note,
                    upscaler=upscaler, report=report, cache_dir=cache_dir, target_mb=target_mb,
                    wide_fill=wide_fill,
                )
                if not target_mb or fit_mb(stage, tex_copy) <= target_mb: break
                if idx == len(ladder):
                    if Q.get("floor"):
                        res = f"{size[0]}x{size[1]}" if size else "original"
                        log(f"Could not reach {target_mb:g} MB while keeping the minimum resolution {res}: final size is {fit_mb(stage, tex_copy):.0f} MB")
                    else:
                        log(f"Could not reach {target_mb:g} MB: final size is {fit_mb(stage, tex_copy):.0f} MB at the lowest quality")
                else:
                    log(f"{fit_mb(stage, tex_copy):.0f} MB > {target_mb:g} MB, retrying smaller")
        Q.update(q=None, scale=1.0, floor=False)
        out = publish_staged(stage, final, log)        # may raise FileLockedError; the stage is kept for a retry
        log(f"done -> {out}")
        return out
    except FileLockedError:
        raise
    except BaseException:
        if stage: shutil.rmtree(stage, ignore_errors=True)
        try:
            stg = pathlib.Path(out_root) / STAGING_DIR
            if stg.is_dir() and not any(stg.iterdir()):
                stg.rmdir()
        except Exception: pass
        raise
    finally:
        Q.update(q=None, scale=1.0, floor=False)


def _convert(src, out_root, size, log, progress=None, attempt_note="", upscaler=False, report=None, cache_dir=None, target_mb=None, wide_fill=None):
    if report is not None:
        report["upscale_failed"] = []

    src = pathlib.Path(src)
    if not src.exists(): src = get_workshop_dir() / str(src)
    pj = json.loads((src / "project.json").read_text(encoding="utf-8-sig"))
    kind = str(pj.get("type", "")).lower()
    if (src / "assets.json").exists() and kind not in ("scene", "video", "web", "application"):
        raise SystemExit("asset pack: nothing to convert")
    name = "".join(c for c in pj.get("title", src.name) if c not in '<>:"/\\|?*').strip() or src.name
    base = _EDITABLE_TAIL.sub("", name) or name
    final = pathlib.Path(out_root) / f"{base} (editable)"
    n_copy = 2
    while final.exists():                      # never overwrite an earlier result: "(editable 2)", "(editable 3)" ...
        final = pathlib.Path(out_root) / f"{base} (editable {n_copy})"
        n_copy += 1
    out = _staging_root(out_root) / f"{base}-{os.getpid()}-{int(time.time()*1000)}"
    if out.exists(): shutil.rmtree(out)
    actions = report.setdefault("actions", []) if report is not None else []
    scene_wh = None     # the wallpaper's own resolution, for the log

    shape_mode = (upscaler.get("shape_mode", "cover") if isinstance(upscaler, dict) else "cover")
    image_model = (upscaler.get("image_model") if isinstance(upscaler, dict) else None)
    video_model = (upscaler.get("video_model") if isinstance(upscaler, dict) else None)
    cancel_evt = (upscaler.get("cancel") if isinstance(upscaler, dict) else None)
    confirm_vid = (upscaler.get("confirm_video") if isinstance(upscaler, dict) else None)
    # beta: puppet meshes are in layer pixels with 0..1 UVs, so a sharper texture is safe if the layer keeps its size
    puppets_beta = bool(upscaler.get("puppets_beta")) if isinstance(upscaler, dict) else False

    pkg = src / "scene.pkg"
    loose_scene = (not pkg.exists()) and kind in ("scene", "") and (src / "scene.json").exists()
    if pkg.exists() or loose_scene:
        if pkg.exists():
            if progress: progress(0, 3, f"Unpacking scene.pkg{attempt_note}")
            n = we_unpack.unpack(pkg, out)
            for f in src.iterdir():                                  # preview, project.json, anything beside the pkg
                if f.is_file() and f.name != "scene.pkg": shutil.copy(f, out / f.name)
            log(f"unpacked {n} files")
            actions.append(f"Unpacked scene.pkg ({n} files)")
            before_files = {f.relative_to(out).as_posix() for f in out.rglob("*") if f.is_file()}
        else:                                                        # already unpackaged: work on a copy
            if progress: progress(0, 3, f"Copying files{attempt_note}")
            shutil.copytree(src, out)
            n = sum(1 for f in out.rglob("*") if f.is_file())
            log(f"copied {n} files (already unpackaged)")
            actions.append(f"Copied unpackaged scene ({n} files)")

        if wide_fill in ("stretch", "ai") and size:
            import we_widen
            w_rep = we_widen.widen_scene(out, size[0], size[1], wide_fill, log, cancel=cancel_evt)
            if w_rep:
                mode_lbl = "AI fill" if wide_fill == "ai" else "stretch"
                actions.append(
                    f"Made ultrawide {w_rep['old_w']}x{w_rep['old_h']} -> {w_rep['new_w']}x{w_rep['new_h']} "
                    f"({mode_lbl}, {w_rep['pad_l']} px each side)"
                )

        # Determine upscale factor
        factor = 1.0
        if size:
            try:
                op = json.loads((out / "scene.json").read_text(encoding="utf-8-sig"))["general"]["orthogonalprojection"]
                pick = max if shape_mode == "cover" else min
                scene_wh = f"{op['width']}x{op['height']}"
                factor = pick(size[0] / op["width"], size[1] / op["height"])
            except (OSError, ValueError, KeyError, TypeError):
                factor = 1.0
        if factor > 1.02 and upscaler is None:
            shutil.rmtree(out, ignore_errors=True)
            raise UpscalerNeeded((op["width"], op["height"]), tuple(size))
        up = factor if (factor > 1.02 and upscaler) else None

        tex_files = sorted(out.rglob("*.tex"))
        keep, shrunk = _puppet_stems(out), {}
        layer_stems = _layer_stems(out)
        up_block = set() if (puppets_beta and up) else keep     # puppets may be upscaled (beta), never shrunk

        # Plan units
        tex_plan = []
        for t in tex_files:
            rel_stem = t.with_suffix("").relative_to(out).as_posix()
            parsed = we_tex.parse(t.read_bytes())
            can_up = bool(up and (rel_stem in layer_stems) and (rel_stem not in up_block)
                          and not parsed.is_video and parsed.image_count == 1 and parsed.format in (0, 4, 6, 7, 12))
            tex_plan.append((t, can_up, rel_stem, parsed))

        total = 2 + sum(10 if p[1] else 1 for p in tex_plan) + 1
        done = 2
        if progress: progress(done, total, f"Unpacked {n} files{attempt_note}")

        n_up = n_down = 0
        for i, (t, can_up, rel_stem, parsed_t) in enumerate(tex_plan, 1):
            rel = t.relative_to(out).as_posix()
            tex_up = _cap_up(up, parsed_t.img_w, parsed_t.img_h) if can_up else None
            weight = 10 if can_up else 1

            last_prog_time = [0.0]
            def on_tex_pct(pct):
                now = time.monotonic()
                if now - last_prog_time[0] >= 0.2:
                    last_prog_time[0] = now
                    if progress:
                        cur_done = done + int((pct / 100.0) * 10)
                        progress(cur_done, total, f"Upscaling {i}/{len(tex_files)}: {rel} ({pct:.0f}%){attempt_note}")

            if progress:
                action_verb = "Upscaling" if tex_up else "Converting"
                progress(done, total, f"{action_verb} texture {i}/{len(tex_files)}: {rel}{attempt_note}")

            note = convert_tex(
                t, out / 'materials', size,
                keep_size=(rel_stem in keep and not tex_up),
                shrunk=shrunk,
                up=tex_up,
                model_id=image_model,
                cancel=cancel_evt,
                on_pct=on_tex_pct,
                rel_path=rel,
                cache_dir=cache_dir,
                report=report,
                parsed_tex=parsed_t
            )

            if tex_up and rel_stem in shrunk:
                n_up += 1
                if report is not None:
                    report["upscale_count"] = report.get("upscale_count", 0) + 1
                    report["upscale_model_label"] = image_model or "AI Upscaler"
                log(f"  upscaled {rel} {parsed_t.img_w}x{parsed_t.img_h} -> {round(parsed_t.img_w*tex_up)}x{round(parsed_t.img_h*tex_up)}"
                    + (" (puppet, beta)" if rel_stem in keep else ""))
            else:
                if rel_stem in shrunk: n_down += 1
                log(f"  {rel}: {note}")

            done += weight
            if progress: progress(done, total, f"Converted texture {i}/{len(tex_files)}: {rel}{attempt_note}")

        res_note = f"{scene_wh} -> {size[0]}x{size[1]}" if scene_wh else f"to fit {size[0]}x{size[1]}" if size else ""
        if loose_scene:
            n_loose = _resize_loose_images(out, size, up, up_block, layer_stems, shrunk, image_model, cancel_evt, report)
            log(f"  resized {n_loose} loose image(s)")
            if n_loose: actions.append(f"{'Upscaled' if up else 'Downscaled'} {n_loose} loose picture(s): {res_note}")
        if n_up: actions.append(f"Upscaled {n_up} picture(s) with AI ({image_model or 'AI upscaler'}): {res_note}")
        if n_down: actions.append(f"Downscaled {n_down} picture(s): {res_note}")
        if pkg.exists():
            _safety_net(pkg, out, before_files, log, actions)
        if shrunk: log(f"  kept original layer size for {_release_autosize(out, shrunk)} resized layer(s)")
        if report is not None and report.get("upscale_failed"):
            failed_count = len([x for x in report["upscale_failed"] if x.get("kind") == "image"])
            if failed_count:
                log(f"{failed_count} picture(s) could not be upscaled and were left at their original size")
    else:
        total = 2
        if progress: progress(0, total, f"Copying files{attempt_note}")
        shutil.copytree(src, out)
        if progress: progress(1, total, f"Copied files{attempt_note}")
        if kind != "video":
            actions.append(f"Copied {kind or 'wallpaper'} files")
        if wide_fill in ("stretch", "ai"):
            log("Ultrawide fill only works on scene wallpapers")

        # Video wallpaper upscaling (Section 5)
        if kind == "video" and (size or target_mb):
            vid_file = pj.get("file", "")
            vid_src = out / vid_file
            if vid_src.is_file():
                ff = we_upscale.ffmpeg()
                if not ff:
                    if upscaler is None:
                        shutil.rmtree(out, ignore_errors=True)
                        raise UpscalerNeeded((0, 0), tuple(size) if size else (0, 0), "ffmpeg")
                    actions.append("Video not resized: ffmpeg is not installed")
                else:
                    try:
                        vinfo = we_upscale.video_info(vid_src)
                    except RuntimeError:
                        actions.append("Video not resized: could not read its size")
                        vinfo = None
                    if vinfo:
                        vw, vh = vinfo["width"], vinfo["height"]
                        scene_wh = f"{vw}x{vh}"
                        v_factor = min(size[0] / vw, size[1] / vh) if size else 1.0
                        if v_factor > 1.02: v_factor = max(1.0, min(v_factor, MAX_SIDE / max(vw, vh)))      # 4K cap
                        if v_factor > 1.02:
                            if upscaler is None:
                                shutil.rmtree(out, ignore_errors=True)
                                raise UpscalerNeeded((vw, vh), tuple(size), "video")
                            elif upscaler:
                                dest_vid = out / (vid_src.stem + ".mp4")
                                try:
                                    ok = we_upscale.upscale_video(
                                        vid_src, dest_vid, v_factor,
                                        model_id=video_model or image_model,
                                        cancel=cancel_evt,
                                        confirm_video=confirm_vid
                                    )
                                    if ok and dest_vid != vid_src and vid_src.exists():
                                        vid_src.unlink()
                                        pj["file"] = dest_vid.name
                                        (out / "project.json").write_text(json.dumps(pj, indent=1), encoding="utf-8")
                                        actions.append(f"Upscaled video {vw}x{vh} -> {round(vw*v_factor)}x{round(vh*v_factor)} with AI")
                                except Exception as e:
                                    log(f"  video upscale failed for {vid_file}: {e}")
                                    if report is not None and "upscale_failed" in report:
                                        report["upscale_failed"].append({
                                            "kind": "video",
                                            "file": vid_file,
                                            "reason": str(e)[:200],
                                        })
                        else:
                            src_bytes = vid_src.stat().st_size
                            other_bytes = sum(f.stat().st_size for f in out.rglob("*") if f.is_file() and f != vid_src)
                            limit = int(target_mb * 1e6) - other_bytes if target_mb else None
                            need_shrink = v_factor < 0.98
                            need_fit = bool(limit) and src_bytes > limit
                            if v_factor <= 1.02 and (need_shrink or need_fit):
                                nw, nh = (max(2, round(vw * v_factor) // 2 * 2), max(2, round(vh * v_factor) // 2 * 2)) if need_shrink else (vw, vh)
                                max_bytes = min(src_bytes, limit) if limit else src_bytes
                                tmp_dest = out / (vid_src.stem + "_new.mp4")
                                ok, nbytes, crf = _encode_video(ff, vid_src, tmp_dest, nw, nh, vinfo, max_bytes, log)
                                if ok:
                                    vid_final = out / (vid_src.stem + ".mp4")
                                    vid_src.unlink()
                                    os.replace(tmp_dest, vid_final)
                                    pj["file"] = vid_final.name
                                    (out / "project.json").write_text(json.dumps(pj, ensure_ascii=False, indent=1), encoding="utf-8")
                                    what = f"{vw}x{vh} -> {nw}x{nh}" if need_shrink else f"kept {vw}x{vh}"
                                    actions.append(f"Downscaled video {what} ({src_bytes/1e6:.1f} MB -> {nbytes/1e6:.1f} MB)")
                                else:
                                    tmp_dest.unlink(missing_ok=True)
                                    why = (f"the other files already use more than {target_mb:g} MB" if max_bytes <= 0
                                           else f"could not make it smaller than {max_bytes/1e6:.1f} MB")
                                    actions.append(f"Video kept as is: {why}")
                            elif v_factor <= 1.02:
                                actions.append(f"No resize: video is already {vw}x{vh}")

    p = json.loads((out / "project.json").read_text(encoding="utf-8-sig"))
    p.pop("workshopid", None); p.pop("workshopurl", None)
    title = p.get("title", name)
    p["title"] = (_EDITABLE_TAIL.sub("", title) or title) + final.name[len(base):]      # same tag as the folder name
    props = p.get("general", {}).get("properties", {})
    for k, v in saved_values(src.name, out_root).items():
        if k in props: props[k]["value"] = v
    (out / "project.json").write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    if progress: progress(total, total, f"Done: {final.name}{attempt_note}")
    if not any(a.startswith(("Upscaled", "Downscaled")) for a in actions):
        actions.append(f"No resize: wallpaper is {scene_wh}, already fits {size[0]}x{size[1]}" if size and scene_wh
                       else "No resize: unpack only")
    return out, final


if __name__ == "__main__":
    a = [x for x in sys.argv[1:]]
    size = None
    if "--resize" in a:
        i = a.index("--resize"); size = tuple(int(v) for v in a[i + 1].split("x")); del a[i:i + 2]
    if "--upscale" in a:
        a.remove("--upscale")
        import we_settings
        upscaler = {
            "image_model": we_settings.get("upscaleImageModel", ""),
            "video_model": we_settings.get("upscaleVideoModel", ""),
            "shape_mode": we_settings.get("upscaleShapeMode", "cover"),
            "cancel": None,
            "confirm_video": None,
        }
    else:
        upscaler = False
    convert(a[0], a[1] if len(a) > 1 else None, size, upscaler=upscaler)
