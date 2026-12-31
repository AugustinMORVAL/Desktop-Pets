import os
import subprocess
import sys
from pathlib import Path

import pytest

import extract_frames

SRC = Path(__file__).resolve().parents[1] / "src"
LAST = f"{extract_frames.ROWS[-1]}_{extract_frames.COLS - 1}.png"


def fake_cut(pet):
    """Frames that are empty files, stamped as cut from the current sheet: any re-cut would fail or rewrite them."""
    (pet / "frames").mkdir(parents=True)
    for a in extract_frames.ROWS:
        for i in range(extract_frames.COLS):
            (pet / "frames" / extract_frames.frame_name(a, i)).write_bytes(b"")
    (pet / "frames" / extract_frames.STAMP).write_text(extract_frames.stamp(pet))


def test_ensure_on_up_to_date_pet_does_not_import_numpy_or_pil(tmp_path):
    pet = tmp_path / "pet"
    pet.mkdir()
    (pet / "sheet.png").write_bytes(b"not decoded")
    fake_cut(pet)
    code = (f"import sys; sys.path.insert(0, {str(SRC)!r}); import extract_frames; "
            f"extract_frames.ensure(__import__('pathlib').Path({str(pet)!r})); "
            "assert 'numpy' not in sys.modules and 'PIL' not in sys.modules, "
            "[m for m in ('numpy', 'PIL') if m in sys.modules]")
    subprocess.run([sys.executable, "-c", code], check=True)


def test_ensure_ignores_mtimes_when_the_stamp_matches(tmp_path):
    pet = tmp_path / "pet"
    pet.mkdir()
    (pet / "sheet.png").write_bytes(b"not decoded")
    fake_cut(pet)
    os.utime(pet / "sheet.png", (4_000_000_000, 4_000_000_000))  # sheet newer than its frames
    extract_frames.ensure(pet)  # a re-cut would choke on the fake sheet
    assert (pet / "frames" / LAST).read_bytes() == b""


def test_extract_cuts_48_frames_and_stamps_them(tmp_path, sheet):
    pet = tmp_path / "pet"
    sheet(pet / "sheet.png")
    extract_frames.extract(pet)
    assert len(list((pet / "frames").glob("*.png"))) == len(extract_frames.ROWS) * extract_frames.COLS
    assert extract_frames.up_to_date(pet)


def test_ensure_recuts_when_sheet_content_changes(tmp_path, sheet):
    pet = tmp_path / "pet"
    sheet(pet / "sheet.png")
    extract_frames.ensure(pet)
    before = (pet / "frames" / "idle_0.png").read_bytes()
    sheet(pet / "sheet.png", hue=40)
    assert not extract_frames.up_to_date(pet)
    extract_frames.ensure(pet)
    assert (pet / "frames" / "idle_0.png").read_bytes() != before
    assert extract_frames.up_to_date(pet)


def test_flip_change_recuts_but_species_change_does_not(tmp_path, sheet):
    pet = tmp_path / "pet"
    sheet(pet / "sheet.png")
    extract_frames.ensure(pet)
    (pet / "pet.json").write_text('{"family": "dog"}')
    assert extract_frames.up_to_date(pet)
    (pet / "pet.json").write_text('{"family": "dog", "flip": "all"}')
    assert not extract_frames.up_to_date(pet)


def test_ensure_recuts_when_a_frame_is_missing(tmp_path, sheet):
    pet = tmp_path / "pet"
    sheet(pet / "sheet.png")
    extract_frames.ensure(pet)
    (pet / "frames" / LAST).unlink()
    extract_frames.ensure(pet)
    assert (pet / "frames" / LAST).exists()



@pytest.mark.parametrize("cols, shown", [(3, [0, 0, 1, 1, 2, 2]), (4, [0, 0, 1, 2, 2, 3]), (5, [0, 0, 1, 2, 3, 4]),
                                         (6, [0, 1, 2, 3, 4, 5]), (8, [0, 1, 2, 4, 5, 6])])
def test_a_sheet_of_any_column_count_fills_every_place(tmp_path, sheet, cols, shown):
    from PIL import Image
    sheet(tmp_path / "sheet.png", cols=cols)
    extract_frames.extract(tmp_path)
    for r, anim in enumerate(extract_frames.ROWS):
        for i, c in enumerate(shown):
            im = Image.open(tmp_path / "frames" / extract_frames.frame_name(anim, i))
            colours = {px[:3] for _, px in im.getcolors() if px[3]}
            assert colours == {(40 * r % 256, 40 * c % 256, 200)}, (anim, i)  # that drawing, whole and alone


@pytest.mark.parametrize("counts, expected", [([4] * 4 + [3, 1, 5, 2], 4), ([1] * 8, 6), ([0] * 8, 6),
                                              ([4, 4, 4, 5, 5, 3, 2, 1], 6), ([4] * 4 + [6] * 4, 6)])
def test_rows_vote_on_the_columns(counts, expected):
    import numpy as np
    fg = np.zeros((8, 240), bool)
    for r, n in enumerate(counts):
        for k in range(n):
            fg[r, k * 240 // n + 8:(k + 1) * 240 // n - 8] = True
    assert extract_frames.columns(fg, range(9)) == expected
