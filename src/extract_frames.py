"""Cut each pet's sprite sheet into aligned, transparent PNG frames.

    assets/pets/<species>/<name>/sheet.webp (or .png)  ->  .../<name>/frames/<anim>_<i>.png

A sheet is 6 columns x 8 rows on a transparent or plain (white, black...) background, rows top to bottom:
idle, walk, run, sit, sleep, jump, play, stretch. Pets should face right; rows drawn
facing left are mirrored via an optional pet.json next to the sheet:
    {"flip": ["idle"]}   or   {"flip": "all"}
Its "order" key holds the user's frame edits: for an animation, which cut frame each of its 6 places shows, and
whether it is mirrored. The sheet itself never changes:
    {"order": {"walk": [[0, false], [2, false], [1, true], [3, false], [4, false], [5, false]]}}
"rows" holds animations the user swapped, each naming the sheet row it is drawn from, and "cuts" the cut lines
the user moved, in sheet pixels (9 row edges, then 7 column edges for each row):
    {"rows": {"walk": "run", "run": "walk"}, "cuts": {"rows": [0, ...], "cols": [[0, ...], ...]}}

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


SHEET_ORDER = [(i, False) for i in range(COLS)]


def orders_of(pet):
    """anim -> [(cut frame, mirrored)] for each animation the user edited; entries that make no sense are dropped."""
    raw = config(pet).get("order")
    out = {}
    for anim, order in raw.items() if isinstance(raw, dict) else ():
        if (anim in ROWS and isinstance(order, list) and len(order) == COLS
                and all(isinstance(f, list) and len(f) == 2 and f[0] in range(COLS) for f in order)):
            out[anim] = [(int(i), bool(mirrored)) for i, mirrored in order]
    return out


def save_config(pet, key, value):
    """Set one key of pet.json; an empty value drops it, and an empty file goes."""
    conf = config(pet)
    conf.pop(key, None)
    if value:
        conf[key] = value
    if conf:
        (pet / "pet.json").write_text(json.dumps(conf))
    else:
        (pet / "pet.json").unlink(missing_ok=True)


def set_order(pet, anim, order):
    """Save an animation's frame edits; the sheet's own order is no edit at all."""
    orders = orders_of(pet)
    orders.pop(anim, None)
    if list(order) != SHEET_ORDER:
        orders[anim] = list(order)
    save_config(pet, "order", orders)


def rows_of(pet):
    """anim -> the sheet row it is drawn from, for each animation the user swapped."""
    raw = config(pet).get("rows")
    return {a: r for a, r in raw.items() if a in ROWS and r in ROWS and a != r} if isinstance(raw, dict) else {}


def swap(pet, a, b):
    """Two animations trade their drawings; frame edits go with the drawing they were made on."""
    rows, orders = rows_of(pet), orders_of(pet)
    for d, default in ((rows, lambda x: x), (orders, lambda x: SHEET_ORDER)):
        d[a], d[b] = d.get(b, default(b)), d.get(a, default(a))
    save_config(pet, "rows", {x: r for x, r in rows.items() if x != r})
    save_config(pet, "order", {x: o for x, o in orders.items() if o != SHEET_ORDER})


def reset(pet, anim):
    """An animation as it is on the sheet: its own row back (from whoever has it), in the sheet's order."""
    holder = next((a for a in ROWS if rows_of(pet).get(a, a) == anim), anim)
    if holder != anim:
        swap(pet, anim, holder)
    save_config(pet, "rows", {a: r for a, r in rows_of(pet).items() if a != anim})
    set_order(pet, anim, SHEET_ORDER)


def stamp(pet):
    """Fingerprint of everything cutting reads: the sheet's bytes, the rows to mirror and the user's edits
    (not the species)."""
    h = hashlib.sha256(sheet_of(pet).read_bytes())
    h.update(json.dumps(flip_of(pet)).encode())
    # only the edits there are: pets cut before an edit existed keep their stamp
    for edit in (orders_of(pet), rows_of(pet), config(pet).get("cuts")):
        if edit:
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


def read_sheet(pet):
    """The sheet's pixels, backdrop cleared."""
    import numpy as np
    from PIL import Image
    img = np.asarray(clear_background(Image.open(sheet_of(pet)))).copy()
    alpha = img[..., 3]
    # Hard alpha: crisp pixel-art edges, no fringe on any wallpaper.
    alpha[alpha < ALPHA_CUT] = 0
    alpha[alpha >= ALPHA_CUT] = 255
    img[..., 3] = alpha
    return img


def edges_ok(edges, n, size):
    return (isinstance(edges, list) and len(edges) == n + 1 and all(type(e) is int for e in edges)
            and edges[0] == 0 and edges[-1] == size and all(a < b for a, b in zip(edges, edges[1:])))


def cut_lines(pet, img=None):
    """(row edges, column edges of each row): the user's if they moved any and they fit this sheet, else found."""
    img = read_sheet(pet) if img is None else img
    h, w = img.shape[:2]
    saved = config(pet).get("cuts")
    if isinstance(saved, dict):
        rows, cols = saved.get("rows"), saved.get("cols")
        if (edges_ok(rows, len(ROWS), h) and isinstance(cols, list) and len(cols) == len(ROWS)
                and all(edges_ok(c, COLS, w) for c in cols)):
            return rows, cols
    fg = img[..., 3] > 0
    rows = cuts(fg.sum(axis=1), len(ROWS))
    return rows, [cuts(fg[r0:r1].sum(axis=0), COLS) for r0, r1 in zip(rows, rows[1:])]


def extract(pet):
    import numpy as np
    from PIL import Image
    img = read_sheet(pet)
    fg = img[..., 3] > 0

    flip, orders, sources = flip_of(pet), orders_of(pet), rows_of(pet)

    row_edges, col_edges = cut_lines(pet, img)
    canvas_w = max(c1 - c0 for ce in col_edges for c0, c1 in zip(ce, ce[1:])) + 8
    canvas_h = max(r1 - r0 for r0, r1 in zip(row_edges, row_edges[1:])) + 8

    out = pet / "frames"
    out.mkdir(exist_ok=True)
    for name in ROWS:
        source = sources.get(name, name)
        r = ROWS.index(source)
        r0, r1 = row_edges[r], row_edges[r + 1]
        opaque = np.where(fg[r0:r1].any(axis=1))[0]
        baseline = opaque.max() + 1 if opaque.size else r1 - r0  # lowest opaque line in the row
        for place, (c, mirrored) in enumerate(orders.get(name, SHEET_ORDER)):
            c0, c1 = col_edges[r][c], col_edges[r][c + 1]
            frame = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
            # the row's ground line goes to the canvas bottom
            frame.alpha_composite(Image.fromarray(img[r0:r1, c0:c1]),
                                  ((canvas_w - (c1 - c0)) // 2, canvas_h - baseline - 2))
            if (flip == "all" or source in flip) != mirrored:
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
