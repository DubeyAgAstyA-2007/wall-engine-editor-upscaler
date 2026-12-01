"""fit_mb: with tex_copy every loose PNG/JPG counts twice (the editor writes a .tex next to it on apply)."""
import pathlib, sys, tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "core"))
import we_convert

with tempfile.TemporaryDirectory() as td:
    d = pathlib.Path(td)
    (d / "a.png").write_bytes(b"x" * 1_000_000)
    (d / "b.jpg").write_bytes(b"x" * 500_000)
    (d / "c.mp4").write_bytes(b"x" * 2_000_000)
    assert abs(we_convert.fit_mb(d) - 3.5) < 1e-6
    assert abs(we_convert.fit_mb(d, True) - 5.0) < 1e-6      # pictures counted again, video not
print("OK")
