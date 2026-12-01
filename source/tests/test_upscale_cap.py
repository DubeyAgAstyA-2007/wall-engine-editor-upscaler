"""Upscaling never goes past 4K, even when remaking an already upscaled (1440p) copy."""
import sys, pathlib
sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "core"))
import we_convert as c

cases = [
    ((2.0, 1920, 1080), 2.0),        # first upscale 1080p -> 4K: unchanged
    ((2.0, 2560, 1440), 1.5),        # remake of the 1440p copy: stops at 3840, not 5120 (and never 8K)
    ((2.0, 3840, 2160), None),       # already 4K: nothing more to do
    ((4.0, 1920, 1080), 2.0),        # a x4 request is still held to 4K
    ((None, 1920, 1080), None),
]
bad = [(a, want, c._cap_up(*a)) for a, want in cases
       if (c._cap_up(*a) is None) != (want is None) or (want and abs(c._cap_up(*a) - want) > 1e-6)]
import we_upscale
from PIL import Image
big = Image.new("RGB", (4000, 100))                 # already past 4K: the engine must not be called at all
if we_upscale.upscale_image(big, 2.0).size != big.size:
    bad.append("upscale_image grew a picture that is already past 4K")
frames = [(7800, 8112), (4800, 2028)]               # image sequence: frames must keep their proportions
a, b = (c._fit(Image.new("RGB", wh), (2560, 1440), frames) for wh in frames)
if abs(a.width / b.width - 7800 / 4800) > 0.01:
    bad.append(f"sequence frames changed proportion: {a.size} vs {b.size}")
print("PASS upscale cap" if not bad else f"FAIL {bad}")
sys.exit(1 if bad else 0)
