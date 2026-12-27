"""Pack the download page's pets into one sheet each, so the page can animate them like the app does.

    assets/pets/<species>/<name>/frames/<anim>_<i>.png  ->  site/img/<name>.webp

A packed sheet is the app's frames as they are cut (one shared canvas per pet, mirrored rows already
facing right), 6 columns x 8 rows in extract_frames.ROWS order. Cut the frames first (run the app once,
or python src/extract_frames.py).
Run: python tools/site_sheets.py
"""
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import extract_frames  # noqa: E402

SITE_PETS = ["dog/honey", "cat/mistigri", "raccoon/rascal"]  # the pets in the page's yard


def pack(pet: Path, out: Path):
    frames = pet / "frames"
    first = Image.open(frames / extract_frames.frame_name(extract_frames.ROWS[0], 0))
    w, h = first.size
    sheet = Image.new("RGBA", (w * extract_frames.COLS, h * len(extract_frames.ROWS)))
    for r, anim in enumerate(extract_frames.ROWS):
        for c in range(extract_frames.COLS):
            sheet.paste(Image.open(frames / extract_frames.frame_name(anim, c)).convert("RGBA"), (c * w, r * h))
    sheet.save(out, "WEBP", quality=82, alpha_quality=90, method=6)  # lossy: a page, not the app
    print(f"{out.relative_to(ROOT)}: {w}x{h} frames, {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    for rel in SITE_PETS:
        pet = ROOT / "assets" / "pets" / rel
        pack(pet, ROOT / "site" / "img" / f"{pet.name}.webp")
