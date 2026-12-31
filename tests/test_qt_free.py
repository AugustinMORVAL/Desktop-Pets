import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"


def test_core_modules_never_import_qt():
    """docs/adr/0001: the shop and the catalogue stay Qt-free."""
    code = (f"import sys; sys.path.insert(0, {str(SRC)!r}); import autostart, exercises, notes, reminders, shop, catalogue, extract_frames, fetch, focus, frame_edits, jump_game, last_word, list_pet, market, pet_bio, pet_file, rough_day, sheet_prompt, thoughts, todo, treasures, updater; "
            "assert not [m for m in sys.modules if m.startswith('PySide6')]")
    subprocess.run([sys.executable, "-c", code], check=True)
