<p align="center">
  <img src="site/img/icon.png" width="96" height="96" alt="Desktop Pets icon">
</p>

<h1 align="center">Desktop Pets</h1>

<p align="center">
  Little pixel animals that live at the bottom of your screen.<br>
  They walk, play, nap and chase your mouse while you work.
</p>

<p align="center">
  <img src="site/img/honey.png" height="88" alt="Honey the golden retriever">
  <img src="site/img/mistigri.png" height="88" alt="Mistigri the cat">
  <img src="site/img/rascal.png" height="88" alt="Rascal the raccoon">
</p>

<p align="center">
  <a href="https://github.com/AugustinMORVAL/Desktop-Pets/releases/latest/download/DesktopPets-Setup.exe"><b>Download for Windows</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/AugustinMORVAL/Desktop-Pets/releases/latest/download/DesktopPets-mac.dmg"><b>Download for Mac</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/AugustinMORVAL/Desktop-Pets/releases">All versions</a>
</p>

---

## What it is

Desktop Pets is a small, free desktop companion for Windows and macOS. Your pets stroll along the
bottom of the screen, sit, stretch, do the zoomies and fall asleep when they're tired. They stay on
top of your windows but never get in the way: clicks pass through to whatever is behind them, and
they never steal keyboard focus. They try to make the day a little easier; nothing in the app is medical advice.

- **A little family to start with:** a cat, three dogs, a giraffe, a raccoon, a rabbit and a pony.
- **They react to you:** wave the mouse and they chase it, click them for a heart, rest the cursor
  on them and they purr, pick one up and throw it. Or throw them a ball: one brings it back.
- **They help you slow down:** right-click a pet to focus while they nap, or to take a break with it: breathe, stretch, or
  rest your eyes. On a rough day, they come and lie down close to you.
- **They help you start:** begin with just 5 minutes, hand a pet the thought that distracts you, and get it back afterwards.
  Now and then they bring you a little treasure.
- **They remember for you:** three things for today, the rest out of sight. Can't choose? A pet picks one. It comes and
  tells you when it is time for something, and small notes stay in sight on your screen.
- **Families:** group pets however you like and let a whole family out in one click.
- **Share them:** put your pets and families on the marketplace, and add other people's. No account.
- **Make your own pet:** describe an animal or character (or add a photo), and the app hands a
  ready-made prompt to ChatGPT, Gemini or Copilot. Drop in the image it draws and your new pet
  starts walking.
- **Easy updates:** the app tells you when a new version is out, and installs it in one click.

## Install

1. Download the installer for your system from the links above (or from
   [Releases](https://github.com/AugustinMORVAL/Desktop-Pets/releases)).
2. Install it.
   - **Windows:** open `DesktopPets-Setup.exe`. If "Windows protected your PC" appears, click
     **More info → Run anyway**, then follow the installer. Or skip the warning: before opening the
     file, right-click it, choose **Properties**, tick **Unblock** and click **OK**.
   - **Mac:** open `DesktopPets-mac.dmg` and drag Desktop Pets into Applications. The first time you
     open it, macOS blocks it: go to **System Settings → Privacy & Security** and click
     **Open Anyway**. Or skip the warning: before opening it, run
     `xattr -dr com.apple.quarantine /Applications/DesktopPets.app` in Terminal.
3. Your pets appear on screen. Look for the paw icon in the tray (Windows) or menu bar (Mac).

The app is made by one person and isn't code-signed, which is why your computer asks you to confirm.

## Using it

There is no main window to keep open: just the pets, and a paw icon in your menu bar (Mac) or
system tray (Windows).

- **Windows:** click the tray icon to open the Desktop Pets window. Right-click it for quick
  actions (everyone out, focus, take a break, quit).
- **Mac:** click the menu-bar icon to open the pet shop.

From there you can let pets out or bring them home, build families, add new pets, play with
them (Call, Treat, Play, Nap) and change their size.

| You do | The pet does |
|---|---|
| Wave the mouse quickly near it | Gets curious and chases the cursor |
| Click it | A heart, then a hop or a happy pause |
| Click it 4 times fast | Gets annoyed and runs off |
| Right-click it | Opens its menu: focus, my list, take a break, play with it or throw a ball, rough day, go home |
| Rest the mouse on it | Purrs, with hearts floating up |
| Drag it | Picks it up by the scruff; let go and it falls (or flies, if you throw it) |

The [full guide](docs/GUIDE.md) covers every page, the pets folder, and the sprite sheet format.

## Add your own pets

A pet is a single image, a sprite sheet of **6 columns × 8 rows** (idle, walk, run, sit, sleep,
jump, play, stretch), facing right, on a transparent or plain background. Add one from
**Pets → Add a pet** in the app, or let **Make your own with AI** write the prompt for an AI image tool.

The same prompt is available as an agent skill in
[`.agents/skills/desktop-companion-sprite-sheet`](.agents/skills/desktop-companion-sprite-sheet/SKILL.md),
if you'd rather generate sheets with Claude Code or another coding agent. See the
[guide](docs/GUIDE.md#make-sprite-sheets-with-your-ai-agent) for how to install it.

## Run from source

You need Python 3.10 or newer.

```bash
git clone https://github.com/AugustinMORVAL/Desktop-Pets.git
cd Desktop-Pets
pip install -r requirements.txt
python src/pets.py
```

Or double-click `run_pets.command` (Mac) or `run_pets.bat` (Windows), which set up a private
environment on first run. `build_exe.bat` builds a standalone Windows folder in `dist\DesktopPets\`.

### Tests

```bash
pip install -r requirements-dev.txt
python -m pytest          # unit tests
python tools/smoke.py     # starts the whole app for a few seconds
```

CI runs both on Linux, macOS and Windows.

### Project layout

| Path | What's there |
|---|---|
| `src/pets.py` | Entry point: the pet windows, pet shop and tray (PySide6) |
| `src/pet_life.py`, `shop.py`, `catalogue.py` | Pet behaviour, shop rules and the pets folder, free of Qt ([ADR 0001](docs/adr/0001-qt-free-core-behind-qt-adapters.md)) |
| `src/hub.py`, `home_page.py`, `market_page.py`, `friends_page.py` | The Desktop Pets window and its pages |
| `assets/pets/<species>/<name>/` | The pets that ship with the app |
| `site/` | The download page |
| `server/` | The [marketplace server](server/README.md) (Cloudflare Worker) |
| `installer/`, `.github/workflows/` | Windows installer and the release, CI and page workflows |
| `docs/` | The [guide](docs/GUIDE.md), [releasing](docs/RELEASING.md), and design decisions in `docs/adr/` |

## Contributing

Bug reports and ideas are welcome in [Issues](https://github.com/AugustinMORVAL/Desktop-Pets/issues).
In the app, **Settings → About → Copy** gives you system information to paste into a report
(versions and pet counts only, no names or files).
