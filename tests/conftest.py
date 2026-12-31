import sys
from pathlib import Path

import pytest

# make the app's modules in src/ (extract_frames...) importable
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def paint_sheet(path, hue=200, cell=24, cols=None):
    """A tiny 6x8 sprite sheet on white (or `cols` columns): one dot per cell, coloured by row and column."""
    from PIL import Image, ImageDraw
    import extract_frames
    rows, cols = len(extract_frames.ROWS), cols or extract_frames.COLS
    im = Image.new("RGB", (cols * cell, rows * cell), "white")
    d = ImageDraw.Draw(im)
    for r in range(rows):
        for c in range(cols):
            x, y = c * cell, r * cell
            d.ellipse((x + 6, y + 6, x + 18, y + 18), fill=(40 * r % 256, 40 * c % 256, hue))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


@pytest.fixture
def sheet():
    return paint_sheet
