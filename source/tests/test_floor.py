"""Floor: with floor on, the size-limit pass never shrinks pictures below the chosen resolution."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "core"))
import we_convert
from PIL import Image
im = Image.new("RGB", (4000, 2000))
we_convert.Q.update(q=None, scale=0.5, floor=False)
assert we_convert._fit(im, (1920, 1080)).width < 1920 * 1.01 and we_convert._fit(im, (1920, 1080)).width < 1500 + 500   # scaled below cover
w_off = we_convert._fit(im, (1920, 1080)).width
we_convert.Q.update(floor=True)
w_on = we_convert._fit(im, (1920, 1080)).width
assert w_on > w_off and w_on >= 2160, (w_off, w_on)       # cover of 1920x1080 for a 2:1 image is 2160 wide
we_convert.Q.update(q=None, scale=1.0, floor=False)
print("OK floor")
