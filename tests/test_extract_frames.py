import os
import subprocess
import sys
from pathlib import Path

import pytest

import extract_frames

ROOT = Path(__file__).resolve().parents[1]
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
    code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); import extract_frames; "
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


def test_flip_change_recuts_but_family_change_does_not(tmp_path, sheet):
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


@pytest.mark.parametrize("pet", sorted(p.name for p in (ROOT / "pets").iterdir() if extract_frames.sheet_of(p)))
def test_bundled_pet_frames_are_stamped(pet):
    """A fresh clone must never re-cut (and so rewrite) the committed frames."""
    assert extract_frames.up_to_date(ROOT / "pets" / pet)
