"""Personal-use unpacker for Wallpaper Engine scene.pkg (format PKGV00xx, unencrypted).

Layout (little-endian): str(u32 len + bytes) magic, u32 count,
count x [str name, u32 offset, u32 size]; data starts right after the table, offsets are relative to it.
Usage: python we_unpack.py <workshop_id_or_folder> [out_dir]
"""
import struct, sys, pathlib

WORKSHOP = pathlib.Path(r"C:\Program Files (x86)\Steam\steamapps\workshop\content\431960")


def read_str(b, p):
    n = struct.unpack_from("<I", b, p)[0]
    return b[p + 4:p + 4 + n].decode("utf-8", "replace"), p + 4 + n


def unpack(pkg, out):
    b = pkg.read_bytes()
    magic, p = read_str(b, 0)
    assert magic.startswith("PKGV"), f"not a pkg: {magic!r}"
    count = struct.unpack_from("<I", b, p)[0]; p += 4
    entries = []
    for _ in range(count):
        name, p = read_str(b, p)
        off, size = struct.unpack_from("<II", b, p); p += 8
        entries.append((name, off, size))
    for name, off, size in entries:
        dest = out / name
        assert out.resolve() in dest.resolve().parents, f"unsafe path {name}"  # no ../ escapes
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b[p + off:p + off + size])
    return len(entries)


def tex_to_image(tex):
    """Extract the embedded JPEG/PNG from a TEXV .tex (FreeImage-format textures).
    shortcut: raw/LZ4 DXT textures are not decoded (reported as skipped); use RePKG for those."""
    b = tex.read_bytes()
    for sig, ext in ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n", ".png")):
        i = b.find(sig, 40)
        if i >= 4:
            size = struct.unpack_from("<I", b, i - 4)[0]  # byte length stored just before the payload
            if 0 < size <= len(b) - i:
                tex.with_suffix(ext).write_bytes(b[i:i + size])
                return True
    return False


if __name__ == "__main__":
    src = pathlib.Path(sys.argv[1])
    if not src.exists():
        src = WORKSHOP / sys.argv[1]
    pkg = src / "scene.pkg" if src.is_dir() else src
    out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pkg.parent.name and pathlib.Path.cwd() / "unpacked" / pkg.parent.name
    n = unpack(pkg, out)
    imgs = [(t, tex_to_image(t)) for t in out.rglob("*.tex")]
    print(f"{n} files -> {out}; images extracted {sum(ok for _, ok in imgs)}/{len(imgs)}")
    for t, ok in imgs:
        if not ok:
            print("  skipped (unsupported tex):", t.name)
