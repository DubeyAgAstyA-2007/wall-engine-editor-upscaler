"""Ultrawide scene widening for Wallpaper Editable.

Extends 16:9 / narrower scene wallpapers to ultrawide targets (e.g. 21:9)
by widening orthogonalprojection, centering top-level objects, extending the
lowest opaque full-screen background layer, and filling the new side strips
via edge-stretch+blur or the optional LaMa ONNX inpainting model.
"""
from __future__ import annotations

import io
import json
import math
import pathlib
import struct
import threading
from typing import Callable, Optional

import numpy as np
from PIL import Image, ImageFilter

import we_tex
import we_upscale

_LAMA_LOCK = threading.Lock()
_LAMA_SESSION = None
_LAMA_MODEL_PATH: Optional[str] = None


def _get_lama_session():
    """Load and cache the ONNX Runtime CPU session for LaMa."""
    global _LAMA_SESSION, _LAMA_MODEL_PATH
    try:
        import onnxruntime as ort
    except ImportError as e:
        raise RuntimeError(
            "AI fill requires onnxruntime, which is not available in this build."
        ) from e

    model_path = we_upscale.lama_model_path()
    if not model_path.is_file():
        raise RuntimeError(
            f"Ultrawide AI fill model is not installed ({model_path.name}). "
            "Download it first before converting with AI fill."
        )

    with _LAMA_LOCK:
        m_str = str(model_path)
        if _LAMA_SESSION is None or _LAMA_MODEL_PATH != m_str:
            opts = ort.SessionOptions()
            opts.log_severity_level = 3
            _LAMA_SESSION = ort.InferenceSession(
                m_str, sess_options=opts, providers=["CPUExecutionProvider"]
            )
            _LAMA_MODEL_PATH = m_str
        return _LAMA_SESSION


def _run_lama_tile(sess, rgb_tile: np.ndarray, mask_tile: np.ndarray) -> np.ndarray:
    """Run LaMa 512x512 inference on an RGB uint8 tile and binary float32 mask (1=fill)."""
    h, w = rgb_tile.shape[:2]
    im_512 = Image.fromarray(rgb_tile, mode="RGB").resize((512, 512), Image.LANCZOS)
    mk_512 = Image.fromarray((mask_tile * 255).astype(np.uint8), mode="L").resize(
        (512, 512), Image.NEAREST
    )

    img_arr = np.asarray(im_512, dtype=np.float32) / 255.0
    img_nchw = np.transpose(img_arr, (2, 0, 1))[None, ...]  # [1, 3, 512, 512]
    msk_arr = (np.asarray(mk_512, dtype=np.float32) > 127).astype(np.float32)
    msk_nchw = msk_arr[None, None, ...]  # [1, 1, 512, 512]

    inputs = sess.get_inputs()
    outputs = sess.get_outputs()
    feed = {}
    for inp in inputs:
        if inp.shape and len(inp.shape) == 4 and inp.shape[1] == 1:
            feed[inp.name] = msk_nchw
        elif "mask" in inp.name.lower():
            feed[inp.name] = msk_nchw
        else:
            feed[inp.name] = img_nchw

    out = sess.run([outputs[0].name], feed)[0]
    out = np.squeeze(out, axis=0)
    if out.shape[0] == 3:
        out = np.transpose(out, (1, 2, 0))
    # Auto-detect 0..1 vs 0..255 output range
    if float(np.max(out)) <= 1.5 and float(np.min(out)) >= -0.2:
        out = out * 255.0
    out_u8 = np.clip(np.rint(out), 0, 255).astype(np.uint8)
    if (w, h) != (512, 512):
        out_u8 = np.asarray(
            Image.fromarray(out_u8, mode="RGB").resize((w, h), Image.LANCZOS),
            dtype=np.uint8,
        )
    return out_u8


def fill_sides_stretch(im: Image.Image, pad_l: int, pad_r: int) -> Image.Image:
    """Extend `im` horizontally by repeating the outermost ~2% strip with progressive blur + 16px seam feather."""
    if pad_l <= 0 and pad_r <= 0:
        return im.copy()

    mode = im.mode
    work_mode = "RGBA" if "A" in mode else "RGB"
    src = im.convert(work_mode) if mode != work_mode else im
    arr = np.asarray(src, dtype=np.uint8)
    h, w, c = arr.shape
    new_w = w + pad_l + pad_r

    strip_w = max(2, min(w, round(w * 0.02)))
    out = np.zeros((h, new_w, c), dtype=np.uint8)
    out[:, pad_l : pad_l + w] = arr

    def _make_side(strip: np.ndarray, pad: int, is_left: bool) -> np.ndarray:
        if pad <= 0:
            return np.zeros((h, 0, c), dtype=np.uint8)
        # Mirror-tile the outermost strip outward so repeated edges stay continuous
        mirrored = np.concatenate([strip[:, ::-1], strip], axis=1)
        reps = math.ceil(pad / mirrored.shape[1]) + 1
        tiled = np.tile(mirrored, (1, reps, 1)) if c > 1 else np.tile(mirrored, (1, reps))
        if is_left:
            # Nearest column to original left edge is strip[:, 0]
            raw_side = tiled[:, :pad][:, ::-1]
        else:
            # Nearest column to original right edge is strip[:, -1]
            raw_side = tiled[:, :pad]

        pil_side = Image.fromarray(raw_side, mode=work_mode)
        # Progressive blur increasing with distance from the seam
        b_near = np.asarray(pil_side.filter(ImageFilter.GaussianBlur(radius=3)), dtype=np.float32)
        b_mid = np.asarray(pil_side.filter(ImageFilter.GaussianBlur(radius=10)), dtype=np.float32)
        b_far = np.asarray(pil_side.filter(ImageFilter.GaussianBlur(radius=22)), dtype=np.float32)

        xs = np.linspace(1.0, 0.0, pad, dtype=np.float32) if is_left else np.linspace(0.0, 1.0, pad, dtype=np.float32)
        xs = xs[None, :, None]
        # Smooth blend: near seam -> mid -> far
        w_mid = np.clip(xs * 2.0, 0.0, 1.0)
        w_far = np.clip((xs - 0.35) / 0.65, 0.0, 1.0)
        blended = b_near * (1.0 - w_mid) + b_mid * w_mid
        blended = blended * (1.0 - w_far) + b_far * w_far

        # 16 px feathered seam against the outermost edge column
        seam = min(16, pad)
        if seam > 0:
            edge_col = strip[:, :1].astype(np.float32) if is_left else strip[:, -1:].astype(np.float32)
            ramp = np.linspace(0.0, 1.0, seam, dtype=np.float32)[None, :, None]
            if is_left:
                blended[:, -seam:] = blended[:, -seam:] * (1.0 - ramp) + edge_col * ramp
            else:
                blended[:, :seam] = edge_col * (1.0 - ramp) + blended[:, :seam] * ramp

        return np.clip(np.rint(blended), 0, 255).astype(np.uint8)

    if pad_l > 0:
        out[:, :pad_l] = _make_side(arr[:, :strip_w], pad_l, is_left=True)
    if pad_r > 0:
        out[:, pad_l + w :] = _make_side(arr[:, w - strip_w :], pad_r, is_left=False)

    # Guarantee original pixels remain byte-identical
    out[:, pad_l : pad_l + w] = arr
    res = Image.fromarray(out, mode=work_mode)
    if mode not in ("RGB", "RGBA"):
        res = res.convert(mode)
    return res


def fill_sides_ai(
    im: Image.Image,
    pad_l: int,
    pad_r: int,
    cancel=None,
    on_pct: Optional[Callable[[float], None]] = None,
) -> Image.Image:
    """Extend `im` horizontally using tiled LaMa ONNX inpainting. Original pixels stay byte-identical."""
    if pad_l <= 0 and pad_r <= 0:
        return im.copy()

    sess = _get_lama_session()
    orig_mode = im.mode
    has_alpha = "A" in orig_mode
    src_rgba = im.convert("RGBA") if has_alpha else im.convert("RGB")
    src_arr = np.asarray(src_rgba, dtype=np.uint8)
    h, w, _ = src_arr.shape
    src_rgb = src_arr[:, :, :3]

    # Pre-seed extended canvas with stretch so context outside original edge is reasonable
    seeded = fill_sides_stretch(Image.fromarray(src_rgb, mode="RGB"), pad_l, pad_r)
    canvas_rgb = np.asarray(seeded, dtype=np.uint8).copy()

    def _tile_positions(total_h: int, tile_size: int) -> list[int]:
        if total_h <= tile_size:
            return [0]
        step = max(1, int(tile_size * 0.75))
        ys = list(range(0, total_h - tile_size + 1, step))
        if ys[-1] != total_h - tile_size:
            ys.append(total_h - tile_size)
        return ys

    sides = []
    if pad_l > 0:
        sides.append(("left", pad_l))
    if pad_r > 0:
        sides.append(("right", pad_r))

    total_tiles = 0
    side_plans = []
    for side_name, pad in sides:
        tile_s = min(h, max(256, 2 * pad))
        ys = _tile_positions(h, tile_s)
        total_tiles += len(ys)
        side_plans.append((side_name, pad, tile_s, ys))

    done_tiles = 0
    for side_name, pad, tile_s, ys in side_plans:
        # Accumulate weighted predictions over the side strip (h x pad x 3)
        acc = np.zeros((h, pad, 3), dtype=np.float32)
        w_acc = np.zeros((h, pad, 1), dtype=np.float32)

        for y0 in ys:
            if cancel is not None and getattr(cancel, "is_set", lambda: False)():
                raise we_upscale.Cancelled("Ultrawide AI fill cancelled")

            y1 = min(h, y0 + tile_s)
            th = y1 - y0
            ctx_w = min(w, max(1, tile_s - min(pad, tile_s // 2)))

            if side_name == "left":
                # Tile spans [pad_l - pad_slice .. pad_l + ctx_w]
                # If pad > tile_s // 2, cover the entire pad width if possible, else clamp
                tw = min(pad + ctx_w, max(tile_s, pad + 64))
                x_end = pad_l + min(w, max(64, tw - pad))
                x_start = max(0, pad_l - pad)
                tile_rgb = canvas_rgb[y0:y1, x_start:x_end]
                mask = np.zeros((th, tile_rgb.shape[1]), dtype=np.float32)
                mask[:, : pad_l - x_start] = 1.0
                pred = _run_lama_tile(sess, tile_rgb, mask)
                pred_side = pred[:, : pad_l - x_start].astype(np.float32)
            else:
                x_start = pad_l + w - min(w, max(64, tile_s - min(pad, tile_s // 2)))
                x_end = pad_l + w + pad
                tile_rgb = canvas_rgb[y0:y1, x_start:x_end]
                orig_ctx_cols = (pad_l + w) - x_start
                mask = np.zeros((th, tile_rgb.shape[1]), dtype=np.float32)
                mask[:, orig_ctx_cols:] = 1.0
                pred = _run_lama_tile(sess, tile_rgb, mask)
                pred_side = pred[:, orig_ctx_cols:].astype(np.float32)

            # Vertical linear blend weights for 25% overlaps
            wy = np.ones((th, 1, 1), dtype=np.float32)
            ov = max(1, int(th * 0.25))
            if y0 > 0:
                wy[:ov, 0, 0] = np.linspace(0.05, 1.0, ov, dtype=np.float32)
            if y1 < h:
                wy[-ov:, 0, 0] = np.linspace(1.0, 0.05, ov, dtype=np.float32)

            acc[y0:y1] += pred_side * wy
            w_acc[y0:y1] += wy

            done_tiles += 1
            if on_pct:
                on_pct(100.0 * done_tiles / max(1, total_tiles))

        filled = acc / np.maximum(w_acc, 1e-6)
        # 16 px feathered seam against the stretch-seeded/original boundary
        seam = min(16, pad)
        if side_name == "left":
            if seam > 0:
                ramp = np.linspace(0.0, 1.0, seam, dtype=np.float32)[None, :, None]
                orig_edge = src_rgb[:, :1].astype(np.float32)
                filled[:, -seam:] = filled[:, -seam:] * (1.0 - ramp) + orig_edge * ramp
            canvas_rgb[:, :pad_l] = np.clip(np.rint(filled), 0, 255).astype(np.uint8)
        else:
            if seam > 0:
                ramp = np.linspace(0.0, 1.0, seam, dtype=np.float32)[None, :, None]
                orig_edge = src_rgb[:, -1:].astype(np.float32)
                filled[:, :seam] = orig_edge * (1.0 - ramp) + filled[:, :seam] * ramp
            canvas_rgb[:, pad_l + w :] = np.clip(np.rint(filled), 0, 255).astype(np.uint8)

    # Guarantee original RGB pixels stay byte-identical
    canvas_rgb[:, pad_l : pad_l + w] = src_rgb

    if has_alpha:
        alpha = src_arr[:, :, 3]
        new_alpha = np.full((h, pad_l + w + pad_r), 255, dtype=np.uint8)
        new_alpha[:, pad_l : pad_l + w] = alpha
        out_rgba = np.dstack([canvas_rgb, new_alpha])
        res = Image.fromarray(out_rgba, mode="RGBA")
        if orig_mode != "RGBA":
            res = res.convert(orig_mode)
        return res

    res = Image.fromarray(canvas_rgb, mode="RGB")
    if orig_mode != "RGB":
        res = res.convert(orig_mode)
    return res


def _parse_floats(val, default):
    if isinstance(val, str):
        parts = val.split()
        try:
            return [float(x) for x in parts]
        except ValueError:
            return list(default)
    return list(default)


def _resolve_tex_file(out: pathlib.Path, tex_ref: str) -> Optional[pathlib.Path]:
    """Resolve a material texture reference (e.g. 'bgpeak') to a .tex or loose image file."""
    mat_dir = out / "materials"
    if not mat_dir.is_dir():
        return None
    p = mat_dir / tex_ref
    if p.is_file():
        return p
    for ext in (".tex", ".png", ".jpg", ".jpeg"):
        cand = p.with_name(p.name + ext)
        if cand.is_file():
            return cand
    return None


def _load_texture_image(path: pathlib.Path) -> tuple[Image.Image, Optional[we_tex.Tex]]:
    if path.suffix.lower() == ".tex":
        t = we_tex.parse(path.read_bytes())
        im = we_tex.decode(t, 0, 0)
        return im, t
    with Image.open(path) as im0:
        im0.load()
        return im0.copy(), None


def _save_texture_image(path: pathlib.Path, im: Image.Image, parsed_tex: Optional[we_tex.Tex]) -> None:
    if path.suffix.lower() == ".tex":
        buf = io.BytesIO()
        save_im = im.convert("RGBA") if im.mode not in ("RGB", "RGBA") else im
        save_im.save(buf, format="PNG")
        png_bytes = buf.getvalue()
        fmt = parsed_tex.format if parsed_tex is not None else 0
        flags = parsed_tex.flags if parsed_tex is not None else 0
        unk = parsed_tex.unk if parsed_tex is not None else 0
        w, h = save_im.size
        blob = bytearray()
        blob += b"TEXV0005\0"
        blob += b"TEXI0001\0"
        blob += struct.pack("<7I", fmt, flags, w, h, w, h, unk)
        blob += b"TEXB0003\0"
        blob += struct.pack("<Ii", 1, 13)  # imageCount=1, imageFormat=13 (PNG)
        blob += struct.pack("<I", 1)       # mipCount=1
        blob += struct.pack("<5I", w, h, 0, len(png_bytes), len(png_bytes))
        blob += png_bytes
        path.write_bytes(bytes(blob))
    else:
        ext = path.suffix.lower()
        if ext in (".jpg", ".jpeg") and "A" not in im.mode:
            im.save(path, format="JPEG", quality=95)
        else:
            dest = path.with_suffix(".png")
            im.save(dest, format="PNG")


def _alpha_mean(im: Image.Image) -> float:
    if "A" not in im.mode:
        return 1.0
    a = np.asarray(im.getchannel("A"), dtype=np.float32)
    return float(a.mean()) / 255.0


def widen_scene(
    out: pathlib.Path | str,
    target_w: int,
    target_h: int,
    mode: str,
    log: Callable[[str], None] = print,
    cancel=None,
    on_pct: Optional[Callable[[float], None]] = None,
) -> Optional[dict]:
    """Widen a scene wallpaper in `out` for target resolution `(target_w, target_h)`."""
    if mode not in ("stretch", "ai"):
        return None
    out = pathlib.Path(out)
    scene_path = out / "scene.json"
    if not scene_path.is_file():
        return None

    try:
        scene = json.loads(scene_path.read_text(encoding="utf-8-sig"))
        op = scene["general"]["orthogonalprojection"]
        width = int(op["width"])
        height = int(op["height"])
    except (OSError, ValueError, KeyError, TypeError):
        return None

    if target_h <= 0 or target_w <= 0 or height <= 0:
        return None

    new_w = round(height * target_w / target_h)
    if new_w <= width * 1.02:
        log(f"Kept {width}x{height}: target {target_w}x{target_h} is not wider")
        return None

    # 1. Find the lowest opaque full-screen non-puppet image layer BEFORE modifying anything
    bg_obj = None
    bg_model_path = None
    bg_model = None
    bg_mat_path = None
    bg_mat = None
    bg_tex_path = None
    bg_im = None
    bg_parsed_tex = None
    bg_size = (0.0, 0.0)
    bg_scale_x = 1.0

    for obj in scene.get("objects", []):
        if not isinstance(obj, dict) or "sound" in obj:
            continue
        img_rel = obj.get("image")
        if not img_rel or not obj.get("size") or not obj.get("origin"):
            continue
        sz = _parse_floats(obj.get("size"), [])
        if len(sz) < 2 or sz[0] <= 0 or sz[1] <= 0:
            continue
        sc = _parse_floats(obj.get("scale"), [1.0, 1.0, 1.0])
        sx = sc[0] if len(sc) >= 1 else 1.0
        sy = sc[1] if len(sc) >= 2 else 1.0
        if sz[0] * sx < 0.98 * width or sz[1] * sy < 0.98 * height:
            continue

        m_path = out / img_rel
        if not m_path.is_file():
            continue
        try:
            md = json.loads(m_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if not isinstance(md, dict) or md.get("puppet") or not md.get("material"):
            continue

        mat_path = out / md["material"]
        if not mat_path.is_file():
            continue
        try:
            mat = json.loads(mat_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        passes = mat.get("passes") or []
        texs = passes[0].get("textures", []) if passes else []
        if not texs or not texs[0]:
            continue
        tex_path = _resolve_tex_file(out, texs[0])
        if tex_path is None:
            continue
        try:
            im, parsed_t = _load_texture_image(tex_path)
        except Exception:
            continue
        if _alpha_mean(im) <= 0.95:
            continue

        bg_obj = obj
        bg_model_path = m_path
        bg_model = md
        bg_mat_path = mat_path
        bg_mat = mat
        bg_tex_path = tex_path
        bg_im = im
        bg_parsed_tex = parsed_t
        bg_size = (sz[0], sz[1])
        bg_scale_x = sx if sx > 0 else 1.0
        break

    if bg_obj is None:
        log(f"Kept {width}x{height}: no full-screen background layer to extend")
        return None

    # 2. Shift top-level object origins and widen orthogonalprojection
    dx = (new_w - width) / 2.0
    for obj in scene.get("objects", []):
        if not isinstance(obj, dict):
            continue
        if obj.get("parent") is not None:
            continue
        orig_str = obj.get("origin")
        if not isinstance(orig_str, str):
            continue
        parts = orig_str.split()
        if len(parts) < 2:
            continue
        try:
            ox = float(parts[0])
        except ValueError:
            continue
        new_ox = round(ox + dx, 5)
        parts[0] = f"{new_ox:g}"
        obj["origin"] = " ".join(parts)

    op["width"] = new_w

    # 3. Extend background layer size & texture
    size_w, size_h = bg_size
    nw = math.ceil(new_w / bg_scale_x)
    size_parts = str(bg_obj["size"]).split()
    h_tok = size_parts[1] if len(size_parts) > 1 else f"{size_h:g}"
    bg_obj["size"] = f"{nw} {h_tok}"

    tex_w, tex_h = bg_im.size
    px_per_unit = tex_w / size_w
    pad_each = max(1, round((nw - size_w) / 2.0 * px_per_unit))
    pad_l = pad_r = pad_each

    if mode == "ai":
        widened_im = fill_sides_ai(bg_im, pad_l, pad_r, cancel=cancel, on_pct=on_pct)
    else:
        widened_im = fill_sides_stretch(bg_im, pad_l, pad_r)

    _save_texture_image(bg_tex_path, widened_im, bg_parsed_tex)

    # Pad any other effect textures on the same layer that match the main texture's size (always stretch)
    seen_tex = {bg_tex_path.resolve()}
    for ps in bg_mat.get("passes", []):
        for ref in ps.get("textures", []):
            if not ref:
                continue
            extra_p = _resolve_tex_file(out, ref)
            if extra_p is None or extra_p.resolve() in seen_tex:
                continue
            seen_tex.add(extra_p.resolve())
            try:
                ex_im, ex_parsed = _load_texture_image(extra_p)
                if ex_im.size == (tex_w, tex_h):
                    ex_widened = fill_sides_stretch(ex_im, pad_l, pad_r)
                    _save_texture_image(extra_p, ex_widened, ex_parsed)
            except Exception:
                pass

    # Update model/material json if they store width/height, and release autosize
    model_changed = False
    if bg_model.get("autosize"):
        del bg_model["autosize"]
        model_changed = True
    if "width" in bg_model and isinstance(bg_model["width"], (int, float)):
        bg_model["width"] = widened_im.width
        model_changed = True
    if model_changed:
        bg_model_path.write_text(json.dumps(bg_model, indent=1) + "\n", encoding="utf-8")

    if "width" in bg_mat and isinstance(bg_mat["width"], (int, float)):
        bg_mat["width"] = widened_im.width
        bg_mat_path.write_text(json.dumps(bg_mat, indent=1) + "\n", encoding="utf-8")

    scene_path.write_text(json.dumps(scene, indent=1) + "\n", encoding="utf-8")

    layer_name = bg_obj.get("name") or bg_obj.get("image") or "background"
    mode_lbl = "AI fill" if mode == "ai" else "stretch"
    log(f"  widened {width}x{height} -> {new_w}x{height} (layer '{layer_name}', {mode_lbl}, +{pad_l}px each side)")

    return {
        "old_w": width,
        "old_h": height,
        "new_w": new_w,
        "new_h": height,
        "layer": layer_name,
        "mode": mode,
        "pad_l": pad_l,
        "pad_r": pad_r,
    }
