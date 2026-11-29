"""Exact reader for Wallpaper Engine .tex (TEXV0004/5 + TEXI0001 + TEXB0001-4), from the engine's own loader.

Layout (little-endian, derived from Ghidra of wallpaper64.exe FUN_14015c8d0 / resourcecompiler64.exe):
  "TEXV000n\\0" "TEXI0001\\0"  format, flags, texW, texH, imgW, imgH, unk
  "TEXB000v\\0" imageCount, [imageFormat if v>=3], [variantCount + variants if v>=4]
     variant = u32 1, u32 slot, u32 0, NUL-terminated {"condition":{...}}
  per image: mipCount; per mip: w, h, [lz4 flag, decompressed size if v>=2], size, data
  v4: after each mip's data, variant groups: groupCount; per group n; per entry 7 u32 (id,x,y,w,h,flags,size) + blob
Texture format codes: 0 RGBA8888, 4 DXT5, 6 DXT3, 7 DXT1, 8 RG88, 9 R8, 12 BC7.
imageFormat != -1 means payload is a native image (FreeImage fif 2 = JPEG, 13 = PNG).
"""
import io, json, struct
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
FORMAT_NAMES = {0: "RGBA8888", 4: "DXT5", 6: "DXT3", 7: "DXT1", 8: "RG88", 9: "R8", 12: "BC7"}


def lz4_block(src, out_size):
    """Pure-python LZ4 block decompression (the engine stores each mip as one raw block)."""
    out, i, n = bytearray(), 0, len(src)
    while i < n:
        tok = src[i]; i += 1
        lit = tok >> 4
        if lit == 15:
            while True:
                b = src[i]; i += 1; lit += b
                if b != 255: break
        out += src[i:i + lit]; i += lit
        if i >= n: break
        off = src[i] | src[i + 1] << 8; i += 2
        ml = tok & 15
        if ml == 15:
            while True:
                b = src[i]; i += 1; ml += b
                if b != 255: break
        ml += 4
        for _ in range(ml):                      # byte-wise: matches may overlap their own output
            out.append(out[-off])
    assert len(out) == out_size, f"lz4 size {len(out)} != {out_size}"
    return bytes(out)


class Tex:
    pass


def _str(b, p):
    e = b.index(b"\0", p)
    return b[p:e].decode("latin1"), e + 1


def parse(b):
    t = Tex()
    magic, p = _str(b, 0)
    assert magic in ("TEXV0005", "TEXV0004"), f"unsupported magic {magic}"
    t.magic = magic
    m, p = _str(b, p)
    assert m == "TEXI0001", m
    t.format, t.flags, t.tex_w, t.tex_h, t.img_w, t.img_h, t.unk = struct.unpack_from("<7I", b, p); p += 28
    m, p = _str(b, p)
    assert m.startswith("TEXB000"), m
    v = int(m[-1])
    t.texb_version = v
    u = lambda: struct.unpack_from("<I", b, u.p)[0]
    u.p = p
    def rd():
        x = struct.unpack_from("<I", b, u.p)[0]; u.p += 4; return x
    t.image_count = rd()
    t.image_format = struct.unpack("<i", struct.pack("<I", rd()))[0] if v >= 3 else -1
    t.variants = []                                  # [(slot, condition-dict)]
    if v >= 4:
        for _ in range(rd()):
            rd(); slot = rd(); rd()
            s, u.p = _str(b, u.p)
            t.variants.append((slot, json.loads(s)["condition"]))
    t.images = []                                    # images[i] = mips[j] = dict(w,h,lz4,dsize,data,variants=[(slot,w,h,data)])
    for _ in range(t.image_count):
        mips = []
        for _ in range(rd()):
            mip = {"w": rd(), "h": rd()}
            if t.flags & 0x40: rd()                  # depth
            if v >= 2: mip["lz4"], mip["dsize"] = rd() & 1, rd()
            else: mip["lz4"], mip["dsize"] = 0, 0
            n = rd(); mip["data"] = b[u.p:u.p + n]; u.p += n
            mip["variants"] = []
            if v >= 4 and t.variants:
                for _ in range(rd()):                # groups
                    for _ in range(rd()):            # entries
                        eid, slot, x, y, w, h, fl, sz = struct.unpack_from("<8I", b, u.p); u.p += 32
                        mip["variants"].append((slot, w, h, fl, b[u.p:u.p + sz], (x, y))); u.p += sz
            mips.append(mip)
        t.images.append(mips)
    d0 = t.images[0][0]["data"] if t.images and t.images[0] else b""
    t.is_video = d0[4:8] == b"ftyp"                   # video texture: the single mip payload is an MP4 file
    t.tail = b[u.p:]                                  # TEXS sprite-frame section if any
    return t


def _decode_payload(t, w, h, data, lz4, dsize):
    if lz4: data = lz4_block(data, dsize)
    if t.image_format != -1:                          # native JPEG/PNG
        return Image.open(io.BytesIO(data)).convert("RGBA")
    f = t.format
    if f == 0: return Image.frombytes("RGBA", (w, h), data[:w * h * 4])
    if f == 9: return Image.frombytes("L", (w, h), data[:w * h]).convert("RGBA")
    if f == 8:
        rg = Image.frombytes("LA", (w, h), data[:w * h * 2]).split()
        return Image.merge("RGBA", (rg[0], rg[1], Image.new("L", (w, h), 0), Image.new("L", (w, h), 255)))
    if f in (4, 6, 7, 12):                            # block-compressed: wrap in a DDS container for Pillow
        fourcc = {4: b"DXT5", 6: b"DXT3", 7: b"DXT1"}.get(f)
        hdr = bytearray(128)
        hdr[0:4] = b"DDS "
        struct.pack_into("<7I", hdr, 4, 124, 0x1007, h, w, 0, 0, 1)
        struct.pack_into("<2I", hdr, 76, 32, 4)       # pixel format size, FOURCC flag
        hdr[84:88] = fourcc or b"DX10"
        hdr[108:112] = (0x1000).to_bytes(4, "little")
        body = data
        if f == 12:
            hdr += struct.pack("<5I", 98, 3, 0, 1, 0)  # DXGI_FORMAT_BC7_UNORM, 2D texture
        return Image.open(io.BytesIO(bytes(hdr) + body)).convert("RGBA")
    raise ValueError(f"unsupported texture format {f}")


def decode(t, image=0, mip=0, variant_slot=None):
    """RGBA PIL image of image[image] at mip level, cropped to the logical image size at mip 0."""
    m = t.images[image][mip]
    if t.is_video: raise ValueError("video texture: use t.images[0][0]['data'] as .mp4")
    if variant_slot is None:
        im = _decode_payload(t, m["w"], m["h"], m["data"], m["lz4"], m["dsize"])
    else:
        slot, w, h, fl, data, _xy = next(v for v in m["variants"] if v[0] == variant_slot)
        sv = t.image_format; t.image_format = fl   # entry flags = native image format (2 JPEG, 13 PNG)
        try: im = _decode_payload(t, w, h, data, 0, 0)
        finally: t.image_format = sv
    if mip == 0 and variant_slot is None and (im.width, im.height) != (t.img_w, t.img_h) and t.image_format == -1:
        im = im.crop((0, 0, min(im.width, t.img_w), min(im.height, t.img_h)))
    return im


if __name__ == "__main__":
    import sys
    t = parse(open(sys.argv[1], "rb").read())
    print({k: v for k, v in vars(t).items() if k not in ("images", "tail")}, "images", len(t.images),
          "mips", [len(i) for i in t.images], "tail", len(t.tail))
    print(decode(t).size)
