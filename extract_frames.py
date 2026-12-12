"""Cut each pet's sprite sheet into aligned, transparent PNG frames.

    pets/<name>/sheet.webp (or .png)  ->  pets/<name>/frames/<anim>_<i>.png

A sheet is 6 columns x 8 rows on a transparent or plain (white, black...) background, rows top to bottom:
idle, walk, run, sit, sleep, jump, play, stretch. Pets should face right; rows drawn
facing left are mirrored via an optional pets/<name>/pet.json:
    {"flip": ["idle"]}   or   {"flip": "all"}

Every frame of a pet lands on the same canvas. Within a row, frames share the row's
ground line, so a jump keeps its height and the pet does not bob between frames.
Run: python extract_frames.py   (pets.py also runs it for any pet whose frames are missing)
"""
import json
from pathlib import Path

# numpy and Pillow are imported where used: launching with frames already cut needs neither.
PETS = Path(__file__).parent / "pets"
ROWS = ["idle", "walk", "run", "sit", "sleep", "jump", "play", "stretch"]
COLS = 6
ALPHA_CUT = 110  # pixels fainter than this are halo, not pet


def sheet_of(pet):
    return next(iter(sorted(pet.glob("sheet.*"))), None)


def clear_background(im):
    """Plain backdrop (white, black...): make the backdrop connected to the edges transparent."""
    import numpy as np
    from PIL import Image, ImageDraw
    rgba = im.convert("RGBA")
    a = np.asarray(rgba).copy()
    if (a[..., 3] < 255).any():
        return rgba  # already transparent
    rgb = rgba.convert("RGB")
    mark = (255, 0, 254)
    w, h = rgb.size
    for xy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if rgb.getpixel(xy) != mark:
            ImageDraw.floodfill(rgb, xy, mark, thresh=40)
    a[(np.asarray(rgb) == mark).all(axis=2), 3] = 0
    return Image.fromarray(a)


def cuts(occupied, n):
    """n+1 cell edges: near each even split, the emptiest line closest to it.
    Robust to touching tails, motion marks and uneven margins."""
    size = len(occupied)
    r = size // (2 * n)
    edges = [0]
    for k in range(1, n):
        t = k * size // n
        win = occupied[t - r:t + r]
        best = min(range(len(win)), key=lambda i: (win[i], abs(i - r)))
        edges.append(t - r + best)
    edges.append(size)
    return edges


def extract(pet):
    import numpy as np
    from PIL import Image
    img = np.asarray(clear_background(Image.open(sheet_of(pet)))).copy()
    alpha = img[..., 3]
    # Hard alpha: crisp pixel-art edges, no fringe on any wallpaper.
    alpha[alpha < ALPHA_CUT] = 0
    alpha[alpha >= ALPHA_CUT] = 255
    img[..., 3] = alpha
    fg = alpha > 0

    cfg = pet / "pet.json"
    flip = json.loads(cfg.read_text()).get("flip", []) if cfg.exists() else []

    row_edges = cuts(fg.sum(axis=1), len(ROWS))
    col_edges = [cuts(fg[r0:r1].sum(axis=0), COLS) for r0, r1 in zip(row_edges, row_edges[1:])]
    canvas_w = max(c1 - c0 for ce in col_edges for c0, c1 in zip(ce, ce[1:])) + 8
    canvas_h = max(r1 - r0 for r0, r1 in zip(row_edges, row_edges[1:])) + 8

    out = pet / "frames"
    out.mkdir(exist_ok=True)
    for r, name in enumerate(ROWS):
        r0, r1 = row_edges[r], row_edges[r + 1]
        baseline = np.where(fg[r0:r1].any(axis=1))[0].max() + 1  # lowest opaque line in the row
        for c in range(COLS):
            c0, c1 = col_edges[r][c], col_edges[r][c + 1]
            frame = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
            # the row's ground line goes to the canvas bottom
            frame.alpha_composite(Image.fromarray(img[r0:r1, c0:c1]),
                                  ((canvas_w - (c1 - c0)) // 2, canvas_h - baseline - 2))
            if flip == "all" or name in flip:
                frame = frame.transpose(Image.FLIP_LEFT_RIGHT)
            frame.save(out / f"{name}_{c}.png")
    return canvas_w, canvas_h


def ensure(pet):
    """Cut frames if they are missing or older than the sheet / pet.json."""
    newest = max(p.stat().st_mtime for p in [sheet_of(pet), pet / "pet.json"] if p.exists())
    last = pet / "frames" / f"{ROWS[-1]}_{COLS - 1}.png"
    if not last.exists() or last.stat().st_mtime < newest:
        extract(pet)


if __name__ == "__main__":
    for pet in sorted(p for p in PETS.iterdir() if sheet_of(p)):
        w, h = extract(pet)
        print(f"{pet.name}: {len(ROWS) * COLS} frames, canvas {w}x{h}")
