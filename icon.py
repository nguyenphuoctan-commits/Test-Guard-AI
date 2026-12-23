"""Generates the app icon (assets/icon.png + icon.ico) once, using Pillow."""
from PIL import Image, ImageDraw
import config as C


def ensure_icon():
    C.ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    png, ico = C.ASSETS_DIR / "icon.png", C.ASSETS_DIR / "icon.ico"
    if png.exists() and ico.exists():
        return png, ico
    s = 256
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, 255, 255), radius=58, fill="#08796F")
    d.polygon([(36,65),(128,32),(220,65),(210,158),(128,229),(46,158)], fill="#FFFFFF")
    d.polygon([(60,86),(120,105),(120,178),(60,155)], fill="#193552")
    d.polygon([(136,105),(196,86),(196,155),(136,178)], fill="#19A793")
    d.polygon([(157,98),(174,93),(174,130),(165,124),(157,135)], fill="#FFBC55")
    img.save(png)
    img.save(ico, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return png, ico
