"""The pets folder on disk: every pet's sprite sheet, frames and family. No Qt here (docs/adr/0001)."""
import shutil
from pathlib import Path

SEEDED = ".seeded"  # in the pets root: names already copied from the bundle, one per line


def seed(bundle: Path, target: Path) -> None:
    """Copy each pet bundled with the app into target once: a pet the user removed never comes back,
    a pet new to the bundle still shows up, and a pet the user already has is left alone."""
    target.mkdir(parents=True, exist_ok=True)
    marker = target / SEEDED
    done = set(marker.read_text().split()) if marker.exists() else set()
    new = [p for p in sorted(bundle.iterdir()) if p.is_dir() and not p.name.startswith(".")
           and p.name not in done] if bundle.is_dir() else []
    for p in new:
        if not (target / p.name).exists():
            shutil.copytree(p, target / p.name)
    if new:
        marker.write_text("".join(f"{n}\n" for n in sorted(done | {p.name for p in new})))
