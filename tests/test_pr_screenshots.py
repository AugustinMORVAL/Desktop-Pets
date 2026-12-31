"""The pr-screenshots skill's script: the parts that write in a description and on a branch."""
import importlib.util
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "pr-screenshots" / "scripts" / "shots.py"
spec = importlib.util.spec_from_file_location("shots", SCRIPT)
shots = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shots)
FOOT = "🤖 Generated with [Claude Code](https://claude.com/claude-code)"


def part(name):
    return shots.section([{"name": name, "caption": name, "before": False}], "https://example.invalid")


def test_the_section_goes_before_the_attribution_and_is_replaced_the_next_time():
    once = shots.with_section(f"What it does.\n\n{FOOT}\n", part("one"))
    assert once.startswith("What it does.\n\n" + shots.START) and once.endswith(shots.END + f"\n\n{FOOT}\n")
    twice = shots.with_section(once, part("two"))
    assert "one.png" not in twice and twice.count("two.png") == twice.count(shots.START) == 1 and twice.endswith(FOOT + "\n")
    assert shots.with_section("", part("one")).startswith(shots.START)


def test_pictures_are_carried_by_a_commit_and_the_work_in_progress_stays(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def git(*args):
        return subprocess.run(["git", *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()
    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "T")
    git("config", "core.autocrlf", "false")
    Path("a.txt").write_text("a")
    git("add", ".")
    git("commit", "-qm", "one")
    Path("a.txt").write_text("in progress")
    Path("staged.txt").write_text("s")
    git("add", "staged.txt")
    before, tree = git("status", "--porcelain"), git("rev-parse", "HEAD^{tree}")
    picture = tmp_path / "p.png"
    picture.write_bytes(b"\x89PNG\r\n")
    picture = picture.rename(tmp_path / ".git" / "p.png")  # out of the way of git status
    first = shots.carry({"p.png": picture}, "Co-Authored-By: X <x@example.com>")
    assert git("ls-tree", "-r", "--name-only", first).splitlines() == [".pr-screenshots/p.png", "a.txt"]
    assert git("rev-parse", "HEAD^{tree}") == tree and git("rev-parse", "HEAD~1") == first
    assert git("status", "--porcelain") == before
