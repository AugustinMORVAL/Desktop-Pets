"""Cut each pet's sprite sheet into aligned, transparent PNG frames.

    assets/pets/<species>/<name>/sheet.webp (or .png)  ->  .../<name>/frames/<anim>_<i>.png

A sheet is 6 columns x 8 rows on a transparent or plain (white, black...) background, rows top to bottom:
idle, walk, run, sit, sleep, jump, play, stretch. One drawn with another number of columns still fills the 6
places of each row: with fewer some drawings show twice, with more some are left out (see columns()). Pets should face right; rows drawn
facing left are mirrored via an optional pet.json next to the sheet:
    {"flip": ["idle"]}   or   {"flip": "all"}
The user's frame edits are kept there too; the sheet itself never changes. "frames" holds, for each edited
animation, the sheet cell each of its 6 places shows (row, column, mirrored), and "boxes" the cells whose crop
the user changed, in sheet pixels:
    {"frames": {"walk": [["run", 0, false], ["walk", 1, true], ...]}, "boxes": {"walk:2": [412, 190, 640, 380]}}

Every frame of a pet lands on the same canvas. Within a row, frames share the row's
ground line, so a jump keeps its height and the pet does not bob between frames.
frames/stamp fingerprints the sheet, flip setting and the user's edits the frames were cut from: frames are
re-cut only when it no longer matches (content, not mtimes: a fresh checkout dates every file alike).
Run: python src/extract_frames.py   (pets.py also runs it for any pet whose frames are missing or stale)
"""
import hashlib
import json
from pathlib import Path

# numpy and Pillow are imported where used: launching with frames already cut needs neither.
PETS = Path(__file__).resolve().parents[1] / "assets" / "pets"
ROWS = ["idle", "walk", "run", "sit", "sleep", "jump", "play", "stretch"]
COLS = 6
ALPHA_CUT = 110  # pixels fainter than this are halo, not pet
STAMP = "stamp"  # in frames/: what the frames were cut from
CUT = b"2"  # change it when the same sheet gets cut differently: every pet is then cut again, once


def sheet_of(pet):
    return next(iter(sorted(pet.glob("sheet.*"))), None)


def subdirs(d):
    """Visible subfolders, sorted ("." ones like .incoming are the app's own)."""
    return [c for c in sorted(d.iterdir()) if c.is_dir() and not c.name.startswith(".")] if d.is_dir() else []


def pet_folders(root):
    """Every pet under a pets root: root/<species>/<name>/ holding a sheet."""
    return [p for f in subdirs(root) for p in subdirs(f) if sheet_of(p)]


def frame_name(anim, i):
    return f"{anim}_{i}.png"


def config(pet):
    cfg = pet / "pet.json"
    return json.loads(cfg.read_text()) if cfg.exists() else {}


def flip_of(pet):
    return config(pet).get("flip", [])


def default_layout():
    """anim -> the (sheet row, column, mirrored) each of its places shows, as drawn on the sheet."""
    return {a: [(a, c, False) for c in range(COLS)] for a in ROWS}


def layout_of(pet):
    """default_layout() with the user's edits; entries that make no sense are dropped."""
    out, raw = default_layout(), config(pet).get("frames")
    for anim, slots in raw.items() if isinstance(raw, dict) else ():
        if (anim in ROWS and isinstance(slots, list) and len(slots) == COLS
                and all(isinstance(f, list) and len(f) == 3 and f[0] in ROWS and f[1] in range(COLS) for f in slots)):
            out[anim] = [(row, int(col), bool(mirrored)) for row, col, mirrored in slots]
    return out


def boxes_of(pet, width, height):
    """(row, column) -> (x0, y0, x1, y1) for each crop the user changed that fits this sheet."""
    out, raw = {}, config(pet).get("boxes")
    for key, box in raw.items() if isinstance(raw, dict) else ():
        row, _, col = key.partition(":")
        if (row in ROWS and col.isdigit() and int(col) < COLS and isinstance(box, list) and len(box) == 4
                and all(type(v) is int for v in box)
                and 0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height):
            out[row, int(col)] = tuple(box)
    return out


def save_edits(pet, layout, boxes):
    """Write what differs from the sheet to pet.json; with nothing left to say, the file goes."""
    conf, default = config(pet), default_layout()
    edits = {"frames": {a: slots for a, slots in layout.items() if slots != default[a]},
             "boxes": {f"{row}:{col}": list(box) for (row, col), box in sorted(boxes.items())}}
    for key, value in edits.items():
        conf.pop(key, None)
        if value:
            conf[key] = value
    if conf:
        (pet / "pet.json").write_text(json.dumps(conf))
    else:
        (pet / "pet.json").unlink(missing_ok=True)


def stamp(pet):
    """Fingerprint of everything cutting reads: the sheet's bytes, the rows to mirror and the frame edits
    (not the species)."""
    h = hashlib.sha256(CUT + sheet_of(pet).read_bytes())
    h.update(json.dumps(flip_of(pet)).encode())
    for key in ("frames", "boxes"):  # only when there: pets cut before frame edits existed keep their stamp
        if edit := config(pet).get(key):
            h.update(json.dumps(edit, sort_keys=True).encode())
    return h.hexdigest()


def up_to_date(pet):
    frames = pet / "frames"
    f = frames / STAMP
    return (f.exists() and f.read_text().strip() == stamp(pet)
            and all((frames / frame_name(a, i)).exists() for a in ROWS for i in range(COLS)))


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


def drawings(occupied):
    """How many separate drawings a row holds; specks and hairline gaps don't count."""
    import numpy as np
    size = len(occupied)
    at = np.flatnonzero(occupied)
    if not at.size:
        return 0
    breaks = np.flatnonzero(np.diff(at) > max(1, size // 200)) + 1
    return sum(int(run[-1] - run[0]) >= size // 40 for run in np.split(at, breaks))


def columns(fg, rows):
    """How many columns the sheet was drawn with: what at least half its rows agree on, else COLS.
    ponytail: drawings that touch in most rows can fool it; let the user set the count if that happens."""
    counts = [drawings(fg[y0:y1].any(axis=0)) for y0, y1 in zip(rows, rows[1:])]
    n = max(set(counts), key=lambda c: (counts.count(c), c == COLS))
    return n if 2 <= n <= 2 * COLS and 2 * counts.count(n) >= len(counts) else COLS


def read_sheet(pet):
    """The sheet's pixels, backdrop cleared. Raises ValueError, in words for the user."""
    import numpy as np
    from PIL import Image
    try:
        with Image.open(sheet_of(pet)) as im:  # closed even when cut short: Windows can't delete an open file
            img = np.asarray(clear_background(im)).copy()
    except Image.DecompressionBombError as e:
        raise ValueError("it is too large.") from e
    except OSError as e:  # not an image, or cut short
        raise ValueError("it can't be read as an image.") from e
    if img.shape[1] < 4 * COLS or img.shape[0] < 2 * len(ROWS):  # cuts() needs 2 pixels a cell, of up to 2 * COLS columns
        raise ValueError("it is too small.")
    alpha = img[..., 3]
    # Hard alpha: crisp pixel-art edges, no fringe on any wallpaper.
    alpha[alpha < ALPHA_CUT] = 0
    alpha[alpha >= ALPHA_CUT] = 255
    img[..., 3] = alpha
    if not alpha.any():
        raise ValueError("there is nothing drawn on it.")
    return img


def auto_boxes(img):
    """(row, column) -> (x0, y0, x1, y1) of every cell, cut where the sheet is emptiest. Always COLS cells a row:
    a sheet of 4 columns gives its drawings as 1 1 2 3 3 4, one of 8 as 1 2 3 5 6 7."""
    fg = img[..., 3] > 0
    rows = cuts(fg.sum(axis=1), len(ROWS))
    n = columns(fg, rows)
    boxes = {}
    for name, y0, y1 in zip(ROWS, rows, rows[1:]):
        cols = cuts(fg[y0:y1].sum(axis=0), n)
        boxes.update({(name, c): (cols[c * n // COLS], y0, cols[c * n // COLS + 1], y1) for c in range(COLS)})
    return boxes


def extract(pet, img=None, auto=None):
    """Cut every frame. img and auto spare a caller that already read the sheet from doing it again."""
    import numpy as np
    from PIL import Image
    img = read_sheet(pet) if img is None else img
    auto = auto_boxes(img) if auto is None else auto
    fg = img[..., 3] > 0
    height, width = fg.shape
    flip, layout = flip_of(pet), layout_of(pet)
    boxes = {**auto, **boxes_of(pet, width, height)}

    def lowest(box):
        x0, y0, x1, y1 = box
        ys = np.where(fg[y0:y1, x0:x1].any(axis=1))[0]
        return y0 + int(ys.max()) + 1 if ys.size else None

    # the frames of a row of the sheet share its ground line
    ground = {row: max((g for c in range(COLS) if (g := lowest(boxes[row, c])) is not None),
                       default=auto[row, 0][3]) for row in ROWS}
    cell_w = max(x1 - x0 for x0, _, x1, _ in auto.values())
    cell_h = max(y1 - y0 for _, y0, _, y1 in auto.values())
    # a crop widened past its cell makes room on both sides, so the drawing stays centred
    beyond = max(max(auto[k][0] - b[0], b[2] - auto[k][2], 0) for k, b in boxes.items())
    canvas_w = cell_w + 2 * beyond + 8
    canvas_h = max(cell_h, max(ground[k[0]] - b[1] for k, b in boxes.items())) + 8

    out = pet / "frames"
    out.mkdir(exist_ok=True)
    for name in ROWS:
        for place, (row, col, mirrored) in enumerate(layout[name]):
            x0, y0, x1, y1 = boxes[row, col]
            ax0, _, ax1, _ = auto[row, col]
            frame = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
            if lowest(boxes[row, col]) is not None:
                # placed from its cell, so changing the crop never moves the drawing; ground to the canvas bottom
                frame.alpha_composite(Image.fromarray(img[y0:y1, x0:x1]),
                                      ((canvas_w - (ax1 - ax0)) // 2 + x0 - ax0, canvas_h - 2 - (ground[row] - y0)))
            if (flip == "all" or row in flip) != mirrored:
                frame = frame.transpose(Image.FLIP_LEFT_RIGHT)
            frame.save(out / frame_name(name, place))
    (out / STAMP).write_text(stamp(pet) + "\n")
    return canvas_w, canvas_h


def ensure(pet):
    """Cut frames if any is missing or they were cut from another sheet / flip setting."""
    if not up_to_date(pet):
        extract(pet)


if __name__ == "__main__":
    for pet in pet_folders(PETS):
        w, h = extract(pet)
        print(f"{pet.parent.name}/{pet.name}: {len(ROWS) * COLS} frames, canvas {w}x{h}")
