import os
import subprocess
import sys
from pathlib import Path

import extract_frames

ROOT = Path(__file__).resolve().parents[1]


def test_ensure_on_up_to_date_pet_does_not_import_numpy_or_pil(tmp_path):
    pet = tmp_path / "pet"
    (pet / "frames").mkdir(parents=True)
    (pet / "sheet.png").write_bytes(b"not decoded")
    last = pet / "frames" / f"{extract_frames.ROWS[-1]}_{extract_frames.COLS - 1}.png"
    last.write_bytes(b"")
    os.utime(pet / "sheet.png", (1_000_000, 1_000_000))  # sheet older than frames
    code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); import extract_frames; "
            f"extract_frames.ensure(__import__('pathlib').Path({str(pet)!r})); "
            "assert 'numpy' not in sys.modules and 'PIL' not in sys.modules, "
            "[m for m in ('numpy', 'PIL') if m in sys.modules]")
    subprocess.run([sys.executable, "-c", code], check=True)


def test_extract_cuts_48_frames(tmp_path):
    from PIL import Image, ImageDraw
    cell = 24
    rows, cols = len(extract_frames.ROWS), extract_frames.COLS
    im = Image.new("RGB", (cols * cell, rows * cell), "white")
    d = ImageDraw.Draw(im)
    for r in range(rows):
        for c in range(cols):
            x, y = c * cell, r * cell
            d.ellipse((x + 6, y + 6, x + 18, y + 18), fill=(40 * r % 256, 40 * c % 256, 200))
    pet = tmp_path / "pet"
    pet.mkdir()
    im.save(pet / "sheet.png")
    extract_frames.extract(pet)
    assert len(list((pet / "frames").glob("*.png"))) == rows * cols
