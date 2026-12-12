# Desktop Pets

Little animals that live on your screen: a cat, three dogs, a giraffe, a raccoon and a
pony, or any pet you add. Each one wanders along the bottom of the screen, sits, plays,
stretches, does the zoomies, hops, naps when it gets tired, and chases your mouse when
you wave it around. Everything is managed from a small pet shop under the menu-bar icon.

## Start it

**Mac:** double-click **`run_pets.command`**. The first run sets up a private Python
environment (Python 3.10 or newer must be installed, from python.org); later runs start
instantly. If macOS says it can't open the file, right-click it and choose **Open** once.

**Windows:** double-click **`run_pets.bat`** (Python 3.10+ installed, with "Add to PATH"
ticked). Want an `.exe` with no Python? Double-click **`build_exe.bat`**, then run
`dist\DesktopPets\DesktopPets.exe`. Keep the whole `DesktopPets` folder together (zip it
to share it); it can live anywhere, even in Program Files.

## Your pets

The pets that come with the app (`assets/pets/`) are never changed. On first launch the app
copies them into your own pets folder, and pets you add, rename or remove stay there, across
restarts, updates and rebuilds:

- Windows: `%APPDATA%\DesktopPets\DesktopPets\pets`
- Mac: `~/Library/Application Support/DesktopPets/DesktopPets/pets`
- Linux: `~/.local/share/DesktopPets/DesktopPets/pets`

**Settings → General → Open folder** opens it. A pet that a newer version brings along joins yours; one
you removed doesn't come back. (To work on the bundled pets themselves, start the app with
`PETS_DIR=assets/pets`.)

There is no window: just the pets, and a paw icon in the menu bar (tray on Windows).
The pets never take keyboard focus, clicks around them go through to the window
behind, and they stay on top of other apps.

## The Desktop Pets window

On **Windows**, click the tray icon: the Desktop Pets window opens, an ordinary window that
stays until you close it. Right-click the icon for **Everyone out**, **All home**, **Let a family
out** and **Quit**.
On a Mac, the **Window ↗** link at the bottom of the pet shop opens it.

- **Home:** where the window opens. A greeting with the pets that are out walking by;
  **Everyone out** / **All home**; a box to describe your next pet (or roll a **Random idea**)
  that takes you to *Make your own*; your families, to let one out in a click; Call, Treat,
  Play, Nap.
- **Pets:** every pet, grouped by species. A switch lets it out or brings it home;
  **Rename** edits its name in place; 🗑 removes it (click twice).
- **Families:** build your own families from any pets, the ones that came with the app or
  your own, as many as you like. A new family starts with the pets out on screen; **Pets**
  picks the rest. **Let out** brings exactly that family onto the screen and sends the
  others home. A pet can be in several families.
- **Add a pet:** choose a sprite sheet, watch it walk, name it, optionally pick a species.
  No sheet? **Make your own**: name or describe an animal or a character, and add a reference
  photo if you have one (without, the AI draws from your words). Then **Copy** the ready-made
  prompt or click **ChatGPT ↗** (opens with the prompt typed in, the photo ready to paste),
  **Gemini ↗** or **Copilot ↗** (prompt copied to paste, then **Copy the photo**), and choose
  the image the AI makes.
- **Play:** Call, Treat, Play, Nap for every pet that is out; Chase on/off; Size.
- **Settings:** the sidebar turns into its sections (**Back** returns to where you were):
  - **General:** start with Windows; open the pets folder; **Quit**.
  - **Appearance:** the window's palette, picked from previews (Neutral, Warm, High contrast), and zoom
    (also **Ctrl +**, **Ctrl −**, **Ctrl 0**).
  - **About:** links to the project, reporting an issue and the changelog; **Copy** system
    information for a bug report (versions and pet counts, no names or files).

## The pet shop

Click the menu-bar icon (Mac). The shop stays open until you press Esc or click outside it.

- **Families** (top shelf): click one to let that family out and send the others home;
  click it again to bring it home. **+ Family**, or right-click a family, opens the
  window's Families page to build or change one.
- **Pets:** one spot per pet, grouped by species. Click a pet to let it out on your screen
  or bring it home; pets that are out walk and glow, pets at home sit faded.
  **Everyone out · All home** under the shelves does it for all of them.
- **Right-click a pet** to rename it or remove it from the shop (it asks twice, and the
  pet's folder goes to the Trash).
- **The cardboard box (+ New pet):** pick a sprite sheet, give the pet a name and,
  optionally, a species: one you have (Dog, Cat…), or a new one (e.g. Pokémon).
- **Interactions** (for every pet that is out): **Call** them over, give a **Treat**,
  **Play**, **Nap**, and **Chase** on/off (they run after a waving mouse).
- **Size:** from one paw (Tiny) to four paws (Large).

## Playing with a pet on screen

| You do | The pet does |
|---|---|
| Wave the mouse quickly near it | Gets curious ("!"), runs after the cursor, swats at it, or jumps at it if it's above |
| Click it | A heart, then a hop, a swat or a happy pause |
| Click it while it sleeps | Wakes up startled and stretches |
| Click it 4 times fast | Gets annoyed and runs off |
| Rest the mouse on it | Purrs: hearts float up, eyes close |
| Drag it | Picks it up by the scruff; let go and it falls (or flies, if you throw it) |

## Sprite sheets

A pet is one image of **6 columns × 8 rows**, rows from top to bottom: idle, walk, run,
sit, sleep, jump, play, stretch, with the pet facing right. The background can be
transparent or a plain colour (white, black…): it is removed automatically.

Adding one through the cardboard box or the Add a pet page is easiest. By hand: make a folder
`<species>/<name>/` in your pets folder (see *Your pets*), put the image in it as `sheet.png`
(or `.webp` / `.jpg`), and restart.
The species folder groups pets of a kind (`assets/pets/dog/puppy/`); a pet with no species
gets a folder of its own (`assets/pets/cat/cat/`). Pet names must be unique across species.
Families are not folders: they live in the app's settings.
Optional `pet.json` next to the sheet: `{"flip": ["idle"]}` or `{"flip": "all"}` mirrors rows
drawn facing left.

## Make sprite sheets with your AI agent

The prompt behind **Make your own** is also an agent skill:
`.agents/skills/desktop-companion-sprite-sheet/SKILL.md`, linked from `.claude/skills/` for Claude Code.
Edit that one file: the app and the agents both use it.

- **In this repo:** agents that read `.agents/skills/` or `.claude/skills/` pick it up on their own.
- **Everywhere on your computer:** link it into your agent's own skills folder, e.g. for Claude Code
  `ln -s "$PWD/.agents/skills/desktop-companion-sprite-sheet" ~/.claude/skills/` (Mac, Linux), or
  `mklink /J "%USERPROFILE%\.claude\skills\desktop-companion-sprite-sheet" .agents\skills\desktop-companion-sprite-sheet`
  (Windows, from the repo folder). Copy the folder instead if you prefer it frozen.
- **Claude.ai, ChatGPT, Gemini:** no install needed: **Make your own** sends it as the prompt.

On Windows, git checks the `.claude/skills/` link out as a small text file unless symlinks are on
(`git config core.symlinks true`, with Developer Mode); `.agents/skills/` always works.

## Files

- `src/`: the app's code
  - `pets.py`: the app's windows, pet shop and tray (Python + PySide6); start it with
    `python src/pets.py`
  - `pet_life.py`, `shop.py`, `catalogue.py`: what a pet does on screen, the shop's rules,
    and the pets folder, all without Qt (see `docs/adr/0001-qt-free-core-behind-qt-adapters.md`)
  - `hub.py`: the Desktop Pets window (sidebar and pages), on the same shop as the pop-up
  - `extract_frames.py`: cuts a sheet into frames (runs by itself for new or changed sheets)
  - `sheet_prompt.py`: the prompt that asks an AI image tool for a sprite sheet: the skill below,
    under one line naming the pet
- `tests/`, `tools/smoke.py`: `pip install -r requirements-dev.txt`, then `python -m pytest`;
  `python tools/smoke.py` starts the whole app for a few seconds (CI runs both on Linux,
  macOS and Windows)
- `assets/pets/<species>/<name>/`: the pets that come with the app, each a sheet and an
  optional `pet.json`, copied into your pets folder (see *Your pets*), where `frames/` are cut
  from the sheet; `assets/chevron.svg`: the shop's drop-down arrow
- `assets/icon.ico`: the app's icon (the `.exe`, window, taskbar and tray), drawn by
  `python src/make_icon.py`: re-run it after changing the drawing
- `run_pets.command`, `run_pets.bat`, `build_exe.bat`: launchers and the Windows build
  (`dist\DesktopPets\`: the built app folder, with `DesktopPets.exe` inside)
