"""Draw the app's icon: an orange paw on a charcoal rounded tile, saved as assets/icon.ico.

    python src/make_icon.py     (then commit assets/icon.ico)

The .ico holds every size Windows asks for, each shrunk from a large drawing; it is the .exe's icon
(build_exe.bat) and the window, taskbar and tray icon (pets.APP_ICON), so the app looks the same everywhere.
"""
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "assets" / "icon.ico"
SIZES = [16, 24, 32, 48, 64, 128, 256]
N = 1024  # drawn this big, then shrunk

TILE = ((70, 70, 84), (24, 24, 33))  # top-left to bottom-right
PAW = ((255, 190, 90), (245, 100, 90))


def gradient(c1, c2):
    """Diagonal: c1 at the top-left corner, c2 at the bottom-right."""
    from PIL import Image, ImageChops
    down = Image.linear_gradient("L").resize((N, N))
    t = ImageChops.add(down, down.transpose(Image.Transpose.TRANSPOSE), scale=2)  # (x + y) / 2
    return Image.composite(Image.new("RGBA", (N, N), c2), Image.new("RGBA", (N, N), c1), t)


def paw_mask():
    from PIL import Image, ImageDraw, ImageFilter
    m = Image.new("L", (N, N))
    cx, cy, s = N / 2, N / 2 + 20, 0.95

    def blob(d, x, y, r):
        d.ellipse((cx + (x - r) * s, cy + (y - r) * s, cx + (x + r) * s, cy + (y + r) * s), fill=255)
    pad = Image.new("L", (N, N))  # the big pad: overlapping round blobs, smoothed into one rounded shape
    d = ImageDraw.Draw(pad)
    for x, y, r in [(0, 70, 120), (-125, 165, 105), (125, 165, 105), (0, 190, 120)]:
        blob(d, x, y, r)
    m.paste(255, (0, 0), pad.filter(ImageFilter.GaussianBlur(40 * s)).point(lambda v: 255 if v > 128 else 0))
    for x, y, rx, ry, rot in [(-250, -90, 78, 100, 25), (-95, -210, 82, 108, 8),
                              (95, -210, 82, 108, -8), (250, -90, 78, 100, -25)]:  # toes, leaning outwards
        toe = Image.new("L", (int(rx * 2 * s) + 4, int(ry * 2 * s) + 4))
        ImageDraw.Draw(toe).ellipse((2, 2, rx * 2 * s + 1, ry * 2 * s + 1), fill=255)
        toe = toe.rotate(rot, expand=True, resample=Image.BICUBIC)
        m.paste(255, (int(cx + x * s - toe.width / 2), int(cy + y * s - toe.height / 2)), toe)
    return m


def draw():
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    tile = Image.new("L", (N, N))
    ImageDraw.Draw(tile).rounded_rectangle((64, 64, N - 64, N - 64), 220, fill=255)
    im = Image.new("RGBA", (N, N))
    shadow = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    shadow.putalpha(ImageChops.offset(tile.filter(ImageFilter.GaussianBlur(30)).point(lambda v: v * 90 // 255), 0, 18))
    im.alpha_composite(shadow)
    bg = gradient(*TILE)
    bg.putalpha(tile)
    im.alpha_composite(bg)
    sheen = Image.new("RGBA", (N, N), (255, 255, 255, 0))  # light from above, fading out by the middle
    fade = Image.linear_gradient("L").resize((N, N)).point(lambda v: max(0, 46 - 46 * v * 2 // 255))
    sheen.putalpha(ImageChops.multiply(fade, tile))
    im.alpha_composite(sheen)
    paw = gradient(*PAW)
    paw.putalpha(paw_mask())
    im.alpha_composite(paw)
    return im


def make_icon(out: Path = OUT) -> Path:
    from PIL import Image
    out.parent.mkdir(parents=True, exist_ok=True)
    draw().resize((256, 256), Image.LANCZOS).save(out, sizes=[(s, s) for s in SIZES])
    return out


if __name__ == "__main__":
    print(make_icon())
