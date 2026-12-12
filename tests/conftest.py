import sys
from pathlib import Path

# make the repo root's modules (extract_frames...) importable
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
