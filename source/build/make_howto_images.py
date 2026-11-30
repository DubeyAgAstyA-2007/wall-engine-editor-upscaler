"""Draws the four "how to find the wallpaper app folder" step pictures into assets/howto/.

These are simple illustrations (no third-party logos or screenshots), so the repo stays trademark-clean.
Run:  python source/build/make_howto_images.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QImage, QPainter, QPen

OUT = Path(__file__).resolve().parents[1] / "assets" / "howto"
W, H = 560, 280
FAMILY = "Rajdhani"
BG, PANEL, LINE, TEXT, DIM, ACCENT = "#14181f", "#1f2530", "#323b4a", "#e6e9ef", "#8b95a7", "#2f9bff"


def _canvas():
    img = QImage(W, H, QImage.Format_ARGB32)
    img.fill(QColor(BG))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    return img, p


def _box(p, x, y, w, h, fill=PANEL, line=LINE, r=6):
    p.setPen(QPen(QColor(line), 1))
    p.setBrush(QColor(fill))
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def _text(p, x, y, s, color=TEXT, size=11, bold=False):
    f = QFont(FAMILY, size + 1)
    f.setBold(bold)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(int(x), int(y), s)


def _badge(p, n):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(ACCENT))
    p.drawEllipse(10, 10, 26, 26)
    _text(p, 19, 29, str(n), "#ffffff", 12, True)


def _arrow(p, x, y):
    p.setPen(QPen(QColor(ACCENT), 3))
    p.drawLine(x + 40, y + 28, x + 6, y + 4)
    p.drawLine(x + 6, y + 4, x + 6, y + 18)
    p.drawLine(x + 6, y + 4, x + 20, y + 5)


def step1():
    img, p = _canvas(); _badge(p, 1)
    _box(p, 50, 14, 460, 252)
    _text(p, 66, 40, "Steam   >   LIBRARY", DIM, 10, True)
    _box(p, 62, 54, 150, 200, BG)
    for i, name in enumerate(["Game one", "Game two", "The wallpaper app", "Game four"]):
        hit = i == 2
        if hit:
            p.setPen(Qt.NoPen); p.setBrush(QColor(ACCENT)); p.drawRect(63, 74 + i * 28 - 18, 148, 26)
        _text(p, 72, 74 + i * 28, name, "#ffffff" if hit else TEXT, 10, hit)
    _text(p, 232, 100, "Open your Steam Library and", TEXT, 11)
    _text(p, 232, 120, "find the wallpaper app in the", TEXT, 11)
    _text(p, 232, 140, "list on the left.", TEXT, 11)
    _arrow(p, 150, 128)
    p.end(); return img


def step2():
    img, p = _canvas(); _badge(p, 2)
    _text(p, 60, 40, "Right-click the app", TEXT, 12, True)
    _box(p, 60, 56, 200, 28, ACCENT, ACCENT)
    _text(p, 70, 75, "The wallpaper app", "#ffffff", 10, True)
    _box(p, 150, 90, 190, 150)
    for i, it in enumerate(["Play", "Add to favorites", "Manage        >", "Properties..."]):
        hit = it.startswith("Manage")
        if hit:
            p.setPen(Qt.NoPen); p.setBrush(QColor(ACCENT)); p.drawRect(151, 108 + i * 28 - 18, 188, 26)
        _text(p, 162, 108 + i * 28, it, "#ffffff" if hit else TEXT, 10, hit)
    _box(p, 345, 112, 190, 54)
    _box(p, 349, 116, 182, 22, ACCENT, ACCENT, 3)
    _text(p, 356, 132, "Browse local files", "#ffffff", 10, True)
    _text(p, 356, 158, "Add desktop shortcut", TEXT, 9)
    _text(p, 60, 262, "Right-click  >  Manage  >  Browse local files", DIM, 10)
    p.end(); return img


def step3():
    img, p = _canvas(); _badge(p, 3)
    _box(p, 40, 14, 480, 252)
    _text(p, 56, 38, "File Explorer opened", DIM, 10, True)
    _box(p, 56, 50, 448, 30, BG, ACCENT)
    _text(p, 66, 70, r"C:\Program Files (x86)\Steam\steamapps\common\...", TEXT, 10)
    _text(p, 56, 112, "Click the address bar once, then", TEXT, 11)
    _text(p, 56, 132, "press Ctrl + C to copy the path.", TEXT, 11)
    for i in range(3):
        _box(p, 56 + i * 150, 160, 136, 70, BG)
        _text(p, 66 + i * 150, 200, ["files", "projects", "bin"][i], DIM, 10)
    p.end(); return img


def step4():
    img, p = _canvas(); _badge(p, 4)
    _box(p, 40, 14, 480, 252)
    _text(p, 56, 40, "Back in this app", DIM, 10, True)
    _text(p, 56, 70, "Wallpaper app folder", TEXT, 10, True)
    _box(p, 56, 80, 300, 30, BG, ACCENT)
    _text(p, 66, 100, "Ctrl + V to paste the path", DIM, 10)
    _box(p, 364, 80, 70, 30, PANEL); _text(p, 372, 100, "Browse...", TEXT, 10)
    _box(p, 440, 80, 64, 30, PANEL); _text(p, 446, 100, "Auto", TEXT, 10)
    _text(p, 56, 150, "Or press Browse and pick that folder.", TEXT, 11)
    _text(p, 56, 176, "A green OK message means it was found.", TEXT, 11)
    _box(p, 56, 200, 120, 34, "#1f8a4c", "#1f8a4c"); _text(p, 70, 222, "Save", "#ffffff", 11, True)
    p.end(); return img


if __name__ == "__main__":
    QGuiApplication(sys.argv)
    QFontDatabase.addApplicationFont(str(OUT.parent / "fonts" / "Rajdhani-600.ttf"))
    OUT.mkdir(parents=True, exist_ok=True)
    for i, fn in enumerate((step1, step2, step3, step4), 1):
        fn().save(str(OUT / f"step{i}.png"))
        print("wrote", OUT / f"step{i}.png")
