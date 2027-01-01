---
name: pr-screenshots
description: Take before/after screenshots of everything a branch changes on screen in Desktop Pets and show them directly in the pull request's description. Use for every pull request in this repo, right after opening it and again after each push that changes what people see, even if nobody asked for pictures; also when asked for screenshots, a before/after, or "what does it look like" on a branch. It finds out by itself whether anything visible changed.
---

# Desktop Pets: screenshots in the pull request

A reviewer should see what changed without running the app. The pictures go in the description itself. Never make a separate
branch or pull request for them: the maintainer asked for neither.

`scripts/shots.py` does the mechanical part. `$PY` is the project's Python with its requirements (in a worktree, the main
checkout's `.venv/bin/python`). Run it from the branch's own folder.

## Steps
1. **Does it apply?** A change only in `server/`, `tests/`, `docs/`, workflows or skills shows nothing: stop here, and leave the
   description alone. In doubt, take the pictures: no difference means no picture.
2. **Write scenes for what the usual pictures don't show.** Every page of the window, every section of Settings and the pet
   shop are always compared, at rest. A menu, a bubble, the cushion, the game, an open choice or a state "while it goes on"
   needs a scene (below), in a file in your temporary folder, not in the repo.
3. **Open the pull request** as usual, if it isn't yet.
4. **Take them:** `git fetch`, then
   `$PY .agents/skills/pr-screenshots/scripts/shots.py take scenes.py --out <temp folder>/shots`
   It compares with the pull request's base (`--base` for another), keeps what differs, and lists it as changed or new.
   Without scenes, leave `scenes.py` out.
5. **Look at each picture** with Read, before and after. Fix the code if something is clipped, overlaps or is hard to read:
   that is half the point. Nothing personal may be in one: no real name, path or desktop.
6. **Choose** the one to six pictures that tell the change, the most telling first. A change to the sidebar alters every page: one
   is enough. A caption says what the user gets ("The menu now has Throw a ball"): a scene's is its docstring, a page's is in
   `<out>/shots.json`, and stays when the pictures are taken again.
7. **Publish:** `$PY .agents/skills/pr-screenshots/scripts/shots.py publish NAME NAME ... --out <temp folder>/shots --trailer "<attribution line>"`
   It adds two commits, pushes, and writes the "Screenshots" section, replacing the one it wrote before. Then check that a
   printed link answers 200, and look at the description once.

After a rebase or a later visible change, do steps 4 to 7 again: old links die with rewritten commits.

If the description already shows pictures placed by hand, don't show them twice: replace them, or leave them if they are still true.

## Scenes
Each function is a picture: its name is the file's, its docstring the caption. It runs in a fresh app, once from the base and
once from the branch, so it may use what only the branch has: failing in the base makes it "new". It gives a widget, a
picture, or several widgets to paint where they are on the screen.

```python
import time

def pet_menu(look):
    """A pet's menu"""
    from PySide6.QtCore import QPoint
    honey = look.pet("honey", 200, "sit", 5)            # out, still, at x = 200, in that frame
    look.pets.show_pet_menu(look.panel, "honey", QPoint(300, honey.y()))
    look.wait(100)
    menu = look.panel.on_pet
    menu.move(300, honey.geometry().bottom() - menu.height())
    return honey, menu

def bubble(look):
    """A pet asks, with two answers"""
    honey = look.pet("honey", 300, "sit", 5)
    look.stage.say("honey", "Keep going?", (("15 more", print), ("Break time", print)))
    look.wait(150)
    return honey, look.stage.bubble

def focusing(look):
    """Home while a focus is going on"""
    look.hub.focus.start(time.time())
    return look.window("home")
```

`look` has `.hub`, `.panel`, `.shop`, `.stage`, `.app`, `.pets` (the module), `.wait(ms)`, `.window(page, size)`,
`.pet(name, x, anim, frame, facing)` and `.desk(*widgets)`. Two pets are out: honey and mistigri. Set the moment by hand (a fixed
frame, a fixed time left) rather than waiting for it: what moves by itself would differ on each side. A failed scene is printed
as FAILED with the end of its error.

## The download page (`site/`)
The script doesn't cover it. Open `site/index.html` in a browser at 1200 and 400 px wide, on the base and on the branch, save the
pictures in `<out>/before` and `<out>/after` under the same name, list them in `<out>/shots.json`
(`[{"name": "site", "caption": "...", "before": true}]`), and publish.

## How it works, and why
- The app runs without a display, with settings of its own, a copy of the bundled pets and no marketplace. Never take pictures
  of the installed app: it shows the user's own pets.
- `gh` can't upload pictures. So one commit on the branch carries them in `.pr-screenshots/` and the next takes them out: the
  links point at the first by its id and keep working, while the branch's files end up unchanged. Uncommitted work isn't touched.
- The links need a public repository, which this one is.
