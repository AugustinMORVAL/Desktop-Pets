# AI tools signal through small files, never through their content

A connected AI tool tells Desktop Pets what it is doing through hooks: shell commands the tool runs itself. Each hook writes one file per session, `<app data>/signals/<tool>-<session>`, holding two lines: a state word (`working`, `needs`, `failed`, `done`) and the project folder. The app looks at that folder once a second (`src/ai_tools.py`).

We chose files over the usual local server (HTTP or a socket with a relay program, as similar apps do) because:

- **Nothing to run.** A hook is one line for the shell the system already has. A relay would be a second program to build, sign and ship; starting our own app for each event would load Qt every time.
- **Nothing to break.** With the app closed or uninstalled, the hook does nothing and the tool never waits.
- **Nothing to leak.** Hooks are handed prompts, commands and code. Ours throw that away unread, so it can't end up in a file, a log or a bubble. Reading the tools' own transcripts instead would mean opening all of it.

What this gives up: the app can't answer a tool (approve a permission from a bubble), since nothing listens for a reply. That would need a real channel, and a security review of its own. On Windows, sessions in the same folder count as one, because finding a hook's parent process from PowerShell is slow. A tool that is killed says nothing, so each state is forgotten after a while (`KEEP`).

The hooks go into the tool's own user settings file, only when the user turns a tool on. We add to it and take out only what carries our mark, keep a copy of the file as it was, and refuse to touch a file we can't parse.
