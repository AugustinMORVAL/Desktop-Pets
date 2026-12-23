"""AI coding tools (Claude Code, Codex, Copilot, Cursor, Gemini): connecting them, and what each is doing now.
No Qt here (docs/adr/0001); why it works through files is docs/adr/0002.

Connecting a tool adds a few hooks to its own settings file. When something happens in a session, a hook writes two
lines to <signals folder>/<tool>-<session>: a state word and the project folder. Nothing else ever leaves the tool:
no prompt, no code, no command. Any other tool can take part by writing such a file itself.
"""
import base64
import json
import os
import re
import shlex
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

MARK = "desktop-pets-signal"  # in every command we add: how ours are told from the user's own hooks
NEEDS, FAILED, DONE, WORKING = "needs", "failed", "done", "working"
STATES = (NEEDS, FAILED, DONE, WORKING)  # most pressing first
ENDED = "ended"  # never written: the session's file is removed
# A tool that is killed says nothing: a state is forgotten this long after its last sign (s).
KEEP = {NEEDS: 2 * 3600, FAILED: 1800, DONE: 600, WORKING: 1800}


class ToolError(Exception):
    """What to tell the user, as the message."""


@dataclass(frozen=True)
class Tool:
    key: str
    name: str
    home: str                               # folder in the user's home that shows the tool is there
    config: str                             # its settings file, in the user's home
    events: tuple[tuple[str, str, str], ...]  # (event, matcher or "", state)
    shape: str = "nested"                   # nested | cursor | copilot: how the file lists a hook
    note: str = ""                          # what the user should know once it is connected
    windows: bool = True                    # its docs say how a hook runs there


TOOLS = (
    Tool("claude", "Claude Code", ".claude", ".claude/settings.json", (
        ("UserPromptSubmit", "", WORKING), ("PostToolUse", "", WORKING), ("PreToolUse", "AskUserQuestion", NEEDS),
        ("Notification", "permission_prompt|elicitation_dialog|elicitation_url_dialog|agent_needs_input", NEEDS),
        ("Stop", "", DONE), ("StopFailure", "", FAILED), ("Interrupt", "", ENDED), ("SessionEnd", "", ENDED))),
    Tool("codex", "Codex", ".codex", ".codex/hooks.json", (
        ("UserPromptSubmit", "", WORKING), ("PostToolUse", "", WORKING), ("PermissionRequest", "", NEEDS),
        ("Stop", "", DONE), ("Interrupt", "", ENDED), ("SessionEnd", "", ENDED)),
        note="Codex asks before it runs new hooks: type /hooks in it once and trust them."),
    Tool("copilot", "Copilot CLI", ".copilot", ".copilot/hooks/desktop-pets.json", (
        ("userPromptSubmitted", "", WORKING), ("postToolUse", "", WORKING),
        ("notification", "permission_prompt|elicitation_dialog", NEEDS),
        ("agentStop", "", DONE), ("errorOccurred", "", FAILED), ("sessionEnd", "", ENDED)), "copilot",
        note="Copilot reads its hooks when it starts: restart the ones already open."),
    Tool("cursor", "Cursor", ".cursor", ".cursor/hooks.json", (
        ("beforeSubmitPrompt", "", WORKING), ("postToolUse", "", WORKING), ("stop", "", DONE),
        ("sessionEnd", "", ENDED)), "cursor",
        note="Cursor doesn't say when it waits for you, only when it works and finishes.", windows=False),
    Tool("gemini", "Gemini CLI", ".gemini", ".gemini/settings.json", (
        ("BeforeAgent", "", WORKING), ("AfterTool", "", WORKING), ("Notification", "ToolPermission", NEEDS),
        ("AfterAgent", "", DONE), ("SessionEnd", "", ENDED)), windows=False),
)
TOOL = {t.key: t for t in TOOLS}


def name_of(key):
    """A tool's name; one that writes its own signals goes by its key."""
    return TOOL[key].name if key in TOOL else key.replace("_", " ").title()


# ---------------------------------------------------------------- the hook commands
def sh_command(tool, state, signals):
    """For sh (macOS, Linux). Quick, silent and harmless when the app is gone; $PPID is the tool's own process, so
    each session has its file. What the tool sends (prompts, code) is thrown away unread: `cat` only keeps it from
    writing to a closed pipe. Cursor runs Claude Code's hooks too, and has its own: skipped there."""
    drain = "cat > /dev/null"
    file = f'{shlex.quote(str(signals))}/{tool.key}-"$PPID"'
    act = f"rm -f {file}" if state == ENDED else f"printf '%s\\n%s\\n' {state} \"${{CLAUDE_PROJECT_DIR:-$PWD}}\" > {file}"
    if tool.key == "claude":
        return f': {MARK}; [ -z "$CURSOR_VERSION" ] && [ -d {shlex.quote(str(signals))} ] && {act}; {drain}; true'
    return f": {MARK}; [ -d {shlex.quote(str(signals))} ] && {act}; {drain}; echo '{{}}'"  # they read JSON: nothing to add


def ps_command(tool, state, signals):
    """For PowerShell (Windows). Finding the tool's process there is slow, so sessions go by project folder."""
    quoted = str(signals).replace("'", "''")
    act = "Remove-Item -LiteralPath $f -ErrorAction SilentlyContinue" if state == ENDED else \
        f"[IO.File]::WriteAllText($f, '{state}' + [char]10 + $p + [char]10)"
    skip = "-not $env:CURSOR_VERSION -and " if tool.key == "claude" else ""
    reply = "" if tool.key == "claude" else "; '{}'"
    # its "preparing modules" notice would land on stderr
    return (f"<# {MARK} #> $ProgressPreference = 'SilentlyContinue'; $d = '{quoted}'; $p = if ($env:CLAUDE_PROJECT_DIR) {{ $env:CLAUDE_PROJECT_DIR }} "
            f"else {{ (Get-Location).Path }}; $n = $p -replace '\\W', '_'; "
            f"$f = Join-Path $d ('{tool.key}-' + $n.Substring([Math]::Max(0, $n.Length - 80))); "
            f"if ({skip}(Test-Path -LiteralPath $d)) {{ {act} }}; "
            f"[void][Console]::In.ReadToEnd(){reply}")


def hook(tool, state, matcher, signals, windows):
    """One entry of the tool's list for an event."""
    command = (ps_command if windows else sh_command)(tool, state, signals)
    if tool.shape == "cursor":
        return {"command": command}
    match = {"matcher": matcher} if matcher else {}
    if tool.shape == "copilot":
        return {"type": "command", "powershell" if windows else "bash": command, **match}
    entry = {"type": "command", "command": command}
    if windows and tool.key == "claude":
        entry["shell"] = "powershell"
    elif windows:  # Codex: `command` is for sh, this one for Windows, encoded so that any shell passes it on whole
        entry.update(command=sh_command(tool, state, signals), commandWindows="powershell -NoProfile -OutputFormat Text -EncodedCommand "
                     + base64.b64encode(command.encode("utf-16-le")).decode())
    return {**match, "hooks": [entry]}


# ---------------------------------------------------------------- connecting a tool
class Connections:
    """Adds our hooks to a tool's settings file, and takes them out; everything else in the file stays."""

    def __init__(self, signals: Path, home: Path | None = None, windows=sys.platform == "win32"):
        self.signals, self.home, self.windows = Path(signals), Path(home or Path.home()), windows

    def available(self, key) -> bool:
        """The tool is on this computer, and we know how to connect it here."""
        return (self.home / TOOL[key].home).is_dir() and (TOOL[key].windows or not self.windows)

    def connected(self, key) -> bool:
        try:
            hooks = self._read(self._file(key)).get("hooks")
        except ToolError:
            return False
        return any(MARK in json.dumps(entry) for entries in self._lists(hooks).values() for entry in entries)

    def connect(self, key):
        """Raises ToolError, the file untouched. A copy of the file as it was is kept beside it."""
        tool, file = TOOL[key], self._file(key)
        data = self._without_ours(self._read(file))
        self.signals.mkdir(parents=True, exist_ok=True)
        if tool.shape != "nested":
            data.setdefault("version", 1)
        hooks = data.setdefault("hooks", {})
        for event, matcher, state in tool.events:
            hooks.setdefault(event, []).append(hook(tool, state, matcher, self.signals, self.windows))
        self._write(file, data, keep=True)

    def disconnect(self, key):
        """Raises ToolError, the file untouched."""
        file = self._file(key)
        if file.exists():
            self._write(file, self._without_ours(self._read(file)))
        for f in self.signals.glob(f"{key}-*"):
            f.unlink(missing_ok=True)

    def _file(self, key):
        return (self.home / TOOL[key].config).resolve()  # a link (dotfiles) stays one: its target is written

    @staticmethod
    def _lists(hooks):
        """The events that hold a list of hooks; anything else in there is not ours to judge."""
        return {e: v for e, v in hooks.items() if isinstance(v, list)} if isinstance(hooks, dict) else {}

    @staticmethod
    def _read(file):
        try:
            text = file.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            return {}
        except (OSError, UnicodeDecodeError) as e:
            raise ToolError(f"Couldn't read {file}. Nothing was changed.") from e
        try:
            data = json.loads(text) if text.strip() else {}
        except ValueError as e:
            raise ToolError(f"{file} isn't plain JSON, so it was left alone.") from e
        if not isinstance(data, dict) or not isinstance(data.get("hooks", {}), dict):
            raise ToolError(f"{file} isn't laid out as expected, so it was left alone.")
        return data

    def _without_ours(self, data):
        hooks = data.get("hooks", {})
        for event, entries in self._lists(hooks).items():
            left = []
            for entry in entries:
                inner = entry.get("hooks") if isinstance(entry, dict) else None
                if isinstance(inner, list):  # a group: ours may sit beside the user's in it
                    kept = [h for h in inner if MARK not in json.dumps(h)]
                    if kept or not inner:
                        left.append(entry if len(kept) == len(inner) else {**entry, "hooks": kept})
                elif MARK not in json.dumps(entry):
                    left.append(entry)
            if left or not entries:
                hooks[event] = left
            else:
                del hooks[event]
        if not hooks:
            data.pop("hooks", None)
        return data

    @staticmethod
    def _write(file, data, keep=False):
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            if keep and file.exists():
                shutil.copy2(file, file.with_name(file.name + ".before-desktop-pets"))
            new = file.with_name(file.name + ".desktop-pets-new")
            new.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            if file.exists():
                shutil.copymode(file, new)
            os.replace(new, file)  # whole or not at all: the tool may be reading it
        except OSError as e:
            raise ToolError(f"Couldn't write {file}.") from e


# ---------------------------------------------------------------- what they are doing
@dataclass(frozen=True)
class Session:
    id: str       # its file's name
    tool: str     # a TOOL key, or another tool's own word
    state: str    # one of STATES
    folder: str   # the project's folder name
    since: float  # when it started being in that state


class Sessions:
    """Every session heard from lately. update(now) reads the signals folder."""

    def __init__(self, signals: Path):
        self.signals = Path(signals)
        self.now = {}  # id -> Session

    def update(self, now) -> list[tuple[Session | None, Session | None]]:
        """What changed since last time: (before, after) for each session whose state did."""
        seen = {}
        for f in self.signals.glob("*-*") if self.signals.is_dir() else ():
            try:
                at = f.stat().st_mtime
                state, _, folder = f.read_text(encoding="utf-8", errors="replace").partition("\n")
            except OSError:  # gone, or being written: next time
                continue
            state = state.strip()
            old = self.now.get(f.name)
            if state not in STATES:  # caught half-written
                if old:
                    seen[f.name] = old
                continue
            if now - at > KEEP[state]:
                f.unlink(missing_ok=True)
                continue
            same = old and old.state == state
            seen[f.name] = Session(f.name, f.name.partition("-")[0], state,
                                   re.split(r"[\\/]", folder.strip().rstrip("\\/"))[-1][:40],
                                   old.since if same else at)
        before, self.now = self.now, seen
        return [(before.get(i), seen.get(i)) for i in {**before, **seen}
                if (before[i].state if i in before else None) != (seen[i].state if i in seen else None)]

    def all(self) -> list[Session]:
        """Most pressing first, then the latest."""
        return sorted(self.now.values(), key=lambda s: (STATES.index(s.state), -s.since))
