"""Makes the installer pictures from the app logo: dialog.bmp (493x312, welcome/finish pages) and banner.bmp (493x58, top of the other pages).
Run once after changing the logo:  python source/build/installer/make_art.py"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
logo = Image.open(HERE.parents[1] / "assets" / "logo.png").convert("RGBA")
fonts = HERE.parents[1] / "assets" / "fonts"
TOP, BOTTOM = (16, 74, 214), (6, 28, 110)          # logo blue, darkened downwards


def font(size):
    ttf = next(iter(sorted(fonts.rglob("*Bold*.ttf"))), None) or next(iter(sorted(fonts.rglob("*.ttf"))), None)
    return ImageFont.truetype(str(ttf), size) if ttf else ImageFont.load_default()


# Welcome / finish pages: Windows draws the text on the right 329 px, so only the left 164 px panel is ours.
dlg = Image.new("RGB", (493, 312), "white")
d = ImageDraw.Draw(dlg)
for y in range(312):
    t = y / 311
    d.line([(0, y), (163, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)))
mark = logo.resize((112, 112), Image.LANCZOS)
dlg.paste(mark, ((164 - 112) // 2, 70), mark)
f = font(17)
w = d.textlength("Wall Engine", font=f)
d.text(((164 - w) / 2, 196), "Wall Engine", font=f, fill="white")
dlg.save(HERE / "dialog.bmp")

# Other pages: white strip with the page title on the left, logo on the right.
ban = Image.new("RGB", (493, 58), "white")
small = logo.resize((44, 44), Image.LANCZOS)
ban.paste(small, (493 - 44 - 10, 7), small)
ban.save(HERE / "banner.bmp")
print("ok", dlg.size, ban.size)
