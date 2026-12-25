"""Builds every logo and icon file from assets/logo-source.png (the logo on a transparent background).

    python3 assets/make_icons.py      (needs Pillow; run it after changing the logo, then commit what it writes)

Writes:
  static/logo.png    256 px, transparent: the logo in the page headers and sidebar, and the pages' favicon
  assets/logo.png    512 px, transparent: for the README and anywhere else outside the app
  assets/icon.png    1024 px app icon: the logo on a light rounded tile on the macOS icon grid (install.sh makes
                     AppIcon.icns from it; Linux uses it for the menu entry)
  assets/icon.ico    the same tile for Windows shortcuts, 16 to 256 px
"""
import os

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def trimmed(src):
    """The logo cut to its visible part and centred on a square, transparent canvas."""
    box = src.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    im = src.crop(box)
    side = max(im.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2), im)
    return sq


def tile(logo, size=1024):
    """macOS icon grid: an 824 px rounded square in the 1024 canvas, with a soft shadow; the logo fills most of it."""
    s = size / 1024
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    x0, x1, radius = round(100 * s), round(924 * s), round(185 * s)
    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((x0, x0 + round(12 * s), x1, x1 + round(12 * s)), radius, fill=(0, 0, 0, 110))
    canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(round(24 * s))))
    # a light tile, white at the top fading to a pale blue, like the logo's own glass
    grad = Image.new("RGBA", (size, size))
    top, bottom = (255, 255, 255), (226, 238, 252)
    for y in range(size):
        t = min(1, max(0, (y - x0) / (x1 - x0)))
        grad.paste(tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)) + (255,), (0, y, size, y + 1))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((x0, x0, x1, x1), radius, fill=255)
    canvas.paste(grad, (0, 0), mask)
    ImageDraw.Draw(canvas).rounded_rectangle((x0, x0, x1, x1), radius, outline=(0, 0, 0, 22), width=max(1, round(3 * s)))
    inner = round(680 * s)
    canvas.alpha_composite(logo.resize((inner, inner), Image.LANCZOS), ((size - inner) // 2, (size - inner) // 2))
    return canvas


def main():
    logo = trimmed(Image.open(os.path.join(HERE, "logo-source.png")).convert("RGBA"))
    logo.resize((256, 256), Image.LANCZOS).save(os.path.join(ROOT, "static", "logo.png"), optimize=True)
    logo.resize((512, 512), Image.LANCZOS).save(os.path.join(HERE, "logo.png"), optimize=True)
    icon = tile(logo)
    icon.save(os.path.join(HERE, "icon.png"), optimize=True)
    icon.save(os.path.join(HERE, "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("wrote static/logo.png, assets/logo.png, assets/icon.png, assets/icon.ico")


if __name__ == "__main__":
    main()
