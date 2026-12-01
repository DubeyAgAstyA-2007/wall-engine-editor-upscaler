"""Queue shows the exact resolution of a packed scene (scene.pkg) without unpacking it."""
import os, sys, pathlib, struct, json, tempfile
sys.dont_write_bytecode = True
SRC = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC / "app"), str(SRC / "core")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["WE_SETTINGS_PATH"] = str(pathlib.Path(__import__("tempfile").gettempdir()) / "pkgres_settings.json")
import weq  # noqa
from weq.queue_model import _pkg_scene_wh


def s(t):
    b = t.encode(); return struct.pack("<I", len(b)) + b


def make_pkg(path, w, h):
    sj = json.dumps({"general": {"orthogonalprojection": {"width": w, "height": h}}}).encode()
    other = b"x" * 5
    table = s("a.bin") + struct.pack("<II", 0, len(other)) + s("scene.json") + struct.pack("<II", len(other), len(sj))
    path.write_bytes(s("PKGV0023") + struct.pack("<I", 2) + table + other + sj)


d = pathlib.Path(tempfile.mkdtemp())
make_pkg(d / "scene.pkg", 3440, 1440)
(d / "bad.pkg").write_bytes(b"nonsense")
ok = _pkg_scene_wh(d / "scene.pkg") == (3440, 1440) and _pkg_scene_wh(d / "bad.pkg") is None
print("PASS pkg resolution" if ok else f"FAIL {_pkg_scene_wh(d / 'scene.pkg')}")
sys.exit(0 if ok else 1)
