import json
import os
import subprocess
import sys
import time

import pytest

from ai_tools import DONE, ENDED, KEEP, MARK, NEEDS, TOOL, TOOLS, WORKING, Connections, Sessions, ToolError, hook

WIN = sys.platform == "win32"
SECRET = "my secret prompt"


@pytest.fixture
def conn(tmp_path):
    for t in TOOLS:
        (tmp_path / "home" / t.home).mkdir(parents=True)
    return Connections(tmp_path / "it's signals", tmp_path / "home", windows=WIN)


def command_of(entry):
    """The shell command in a tool's hook entry, as this computer's shell gets it."""
    inner = entry["hooks"][0] if "hooks" in entry else entry
    if not WIN:
        return ["sh", "-c", inner.get("bash") or inner["command"]]
    if "commandWindows" in inner:
        return inner["commandWindows"]
    return ["powershell", "-NoProfile", "-Command", inner.get("powershell") or inner["command"]]


def fire(conn, key, state, cwd, **env):
    entry = hook(TOOL[key], state, "", conn.signals, WIN)
    clean = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR", "CURSOR_VERSION")}
    big = json.dumps({"prompt": SECRET, "tool_output": "x" * 300_000})  # more than a pipe holds
    return subprocess.run(command_of(entry), input=big, cwd=cwd, env={**clean, **env}, capture_output=True, text=True,
                          check=True)


# ---------------------------------------------------------------- the hooks, run by the real shell
@pytest.mark.parametrize("key", [t.key for t in TOOLS if t.windows or not WIN])
def test_a_hook_leaves_the_state_and_folder_and_nothing_else(conn, key, tmp_path):
    project = tmp_path / "my project"
    project.mkdir()
    conn.signals.mkdir()
    r = fire(conn, key, NEEDS, project)
    assert r.stdout.strip() == ("" if key == "claude" else "{}") and not r.stderr
    f, = conn.signals.iterdir()
    assert SECRET not in f.read_text()
    s = Sessions(conn.signals)
    (before, after), = s.update(time.time())
    assert before is None and (after.tool, after.state, after.folder) == (key, NEEDS, "my project")
    fire(conn, key, ENDED, project)
    assert not list(conn.signals.iterdir())
    assert [a for _, a in s.update(time.time())] == [None]


def test_a_hook_is_harmless_once_the_app_is_gone(conn, tmp_path):
    fire(conn, "claude", WORKING, tmp_path)
    assert not conn.signals.exists()


def test_cursor_running_claude_codes_hooks_is_not_taken_for_claude_code(conn, tmp_path):
    conn.signals.mkdir()
    fire(conn, "claude", WORKING, tmp_path, CURSOR_VERSION="2")
    assert not list(conn.signals.iterdir())


# ---------------------------------------------------------------- the settings files
@pytest.mark.parametrize("key", [t.key for t in TOOLS if t.windows or not WIN])
def test_connecting_keeps_the_users_own_settings_and_disconnecting_gives_them_back(conn, key):
    event = TOOL[key].events[0][0]
    file = conn.home / TOOL[key].config
    file.parent.mkdir(parents=True, exist_ok=True)
    theirs = {"model": "é", "hooks": {event: [{"command": "mine.sh"}], "Other": []}}
    if TOOL[key].shape != "nested":
        theirs["version"] = 1
    file.write_text(json.dumps(theirs), encoding="utf-8")
    assert not conn.connected(key)
    conn.connect(key)
    conn.connect(key)  # twice is once
    data = json.loads(file.read_text(encoding="utf-8"))
    assert conn.connected(key) and data["model"] == "é" and data["hooks"][event][0] == {"command": "mine.sh"}
    assert json.dumps(data).count(f": {MARK};") + json.dumps(data).count(f"<# {MARK} #>") == len(TOOL[key].events)
    conn.disconnect(key)
    assert json.loads(file.read_text(encoding="utf-8")) == theirs and not conn.connected(key)


def test_a_copy_of_the_file_is_kept(conn):
    file = conn.home / ".claude" / "settings.json"
    file.write_text('{"a": 1}')
    conn.connect("claude")
    assert (conn.home / ".claude" / "settings.json.before-desktop-pets").read_text() == '{"a": 1}'


@pytest.mark.parametrize("text", ['{"a": 1, // a comment\n}', "[]", '{"hooks": []}'])
def test_a_file_we_dont_understand_is_left_alone(conn, text):
    file = conn.home / ".claude" / "settings.json"
    file.write_text(text)
    with pytest.raises(ToolError):
        conn.connect("claude")
    assert file.read_text() == text and not conn.connected("claude")


@pytest.mark.skipif(WIN, reason="links need rights on Windows")
def test_a_linked_settings_file_stays_a_link(conn, tmp_path):
    real = tmp_path / "dotfiles.json"
    real.write_text("{}")
    link = conn.home / ".claude" / "settings.json"
    link.symlink_to(real)
    conn.connect("claude")
    assert link.is_symlink() and MARK in real.read_text()


def test_ours_is_taken_out_from_beside_the_users_hook_in_one_group(conn):
    conn.connect("claude")
    file = conn.home / ".claude" / "settings.json"
    data = json.loads(file.read_text())
    data["hooks"]["Stop"][0]["hooks"].append({"type": "command", "command": "ding"})
    file.write_text(json.dumps(data))
    conn.disconnect("claude")
    assert json.loads(file.read_text()) == {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "ding"}]}]}}


# ---------------------------------------------------------------- sessions
def test_sessions_time_states_forget_old_ones_and_sort_by_need(tmp_path):
    def signal(name, state, at):
        f = tmp_path / name
        f.write_text(f"{state}\n/work/app/\n")
        os.utime(f, (at, at))
    s = Sessions(tmp_path)
    signal("claude-1", WORKING, 1000)
    signal("my_bot-7", WORKING, 1010)  # another tool, writing its own
    s.update(1011)
    signal("claude-1", WORKING, 1050)  # still at it
    assert s.update(1051) == [] and s.now["claude-1"].since == 1000 and s.now["my_bot-7"].folder == "app"
    signal("claude-1", NEEDS, 1060)
    (before, after), = s.update(1061)
    assert (before.state, after.state) == (WORKING, NEEDS)
    assert [x.id for x in s.all()] == ["claude-1", "my_bot-7"]
    (tmp_path / "claude-1").write_text("")  # caught while being written
    assert s.update(1062) == []
    signal("claude-1", DONE, 1070)
    s.update(1071)
    s.update(1070 + KEEP[DONE] + 1)
    assert "claude-1" not in s.now and not (tmp_path / "claude-1").exists()
