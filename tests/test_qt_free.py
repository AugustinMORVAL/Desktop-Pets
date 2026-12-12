import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_core_modules_never_import_qt():
    """docs/adr/0001: the shop and the catalogue stay Qt-free."""
    code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); import shop, catalogue, extract_frames; "
            "assert not [m for m in sys.modules if m.startswith('PySide6')]")
    subprocess.run([sys.executable, "-c", code], check=True)
