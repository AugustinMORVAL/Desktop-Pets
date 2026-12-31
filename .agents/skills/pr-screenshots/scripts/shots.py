"""Before/after pictures of what a branch changes on screen, shown in its pull request's description.

    python .agents/skills/pr-screenshots/scripts/shots.py take [scenes.py] [--base REF] [--out FOLDER]
    python .agents/skills/pr-screenshots/scripts/shots.py publish [NAME ...] [--out FOLDER] [--trailer LINE]

take: runs the app without a display from the base and from the working folder, with throwaway settings and a copy of the
bundled pets, and keeps the pictures that differ. It always looks at every page of the window, every section of Settings
and the pet shop; scenes.py adds what these don't show (see SKILL.md).
publish: puts the pictures (the named ones, in that order; else all) in one commit and takes them out in the next, so that the branch's files stay as they were and
links by commit go on working; pushes, and writes the section in the open pull request's description.
"""
import argparse
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FOLDER = ".pr-screenshots"  # in the commit that carries the pictures
START, END = "<!-- screenshots -->", "<!-- /screenshots -->"
PAGES = "pages"             # the job that looks at the whole window, beside one job for each scene
SAME = 0.0002               # less of the picture than this changed: the same picture


def git(*args, **kw):
    return subprocess.run(["git", *args], check=True, capture_output=True, encoding="utf-8", **kw).stdout.strip()


def gh(*args, **kw):
    return subprocess.run(["gh", *args], check=True, capture_output=True, encoding="utf-8", **kw).stdout.strip()


def load(path):
    spec = importlib.util.spec_from_file_location("scenes", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {n: f for n, f in vars(module).items()
            if callable(f) and not n.startswith("_") and getattr(f, "__module__", "") == "scenes"}


# ---------------------------------------------------------------- one tree, one job, in a process of its own
class Look:
    """What a scene gets: the running app, and ways to set it up. Nothing here reads the user's pets or settings."""

    def __init__(self, tree):
        sys.path.insert(0, str(tree / "src"))
        os.environ["PETS_MARKET_URL"] = "https://market.invalid"
        real = random.Random
        random.Random = lambda *seed: real(*(seed or (1,)))  # the same choices in both trees
        random.seed(1)
        from PySide6.QtCore import QCoreApplication, QSettings
        QSettings.setDefaultFormat(QSettings.IniFormat)
        QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, os.getcwd())
        QCoreApplication.setOrganizationName("DesktopPetsShots")
        import autostart
        import pets
        self.pets = pets
        self.app = pets.App(["shots"])
        self.app.setQuitOnLastWindowClosed(False)
        autostart.AGENT = Path("agent.plist")  # never the user's login items
        for name, fake in (("screen_hidden", lambda: False), ("activate_app", lambda: None), ("reduced", lambda *_: False)):
            if hasattr(pets, name):
                setattr(pets, name, fake)
        shutil.copytree(tree / "assets" / "pets", "pets")
        self.tray, self.panel = pets.build_tray(self.app, Path("pets"))  # relative: Settings shows this path
        self.hub, self.shop, self.stage = self.panel.hub, self.panel.shop, self.panel.shop.stage
        self.hub.updates.fetch = lambda url: b"{}"
        self.shop.set_pets(self.shop.names(), False)
        self.shop.set_pets(["honey", "mistigri"], True)

    def wait(self, ms=200):
        from PySide6.QtTest import QTest
        QTest.qWait(ms)

    def window(self, page="home", size=(940, 660)):
        """The Desktop Pets window at a page."""
        self.hub.resize(*size)
        self.hub.show()
        self.hub.go(page)
        self.wait(400)
        self.hub.timer.stop()
        self.hub.frame_i = 0
        self.hub.tick(advance=False)
        self.wait(30)
        return self.hub

    def pet(self, name, x, anim="idle", frame=0, facing=1):
        """A pet that is out, standing still at x in one frame of an animation; gives its window."""
        from pet_life import Pose
        if not self.shop.is_out(name):
            self.shop.toggle(name)
        w = self.stage.windows[name][0]
        life = w.life
        life.x, life.facing, life.airborne, life.vx, life.vy = x, facing, False, 0.0, 0.0
        life.y = life.ground_at(x)  # it may still be dropping in from the top
        posture = {"sit": "sit", "play": "sit", "sleep": "lie"}.get(anim, "stand")
        life.posture, life.step, life.queue = posture, None, [Pose(anim, (frame,), 7, hold=600, posture=posture)]
        self.wait(120)
        return w

    def desk(self, *widgets, margin=30, scale=2):
        """Widgets where they are on the screen, on a plain soft background: what is drawn over the user's desktop."""
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QRegion
        from PySide6.QtWidgets import QWidget
        rect = widgets[0].geometry()
        for w in widgets[1:]:
            rect = rect.united(w.geometry())
        rect = rect.adjusted(-margin, -margin, margin, margin)
        image = QImage(rect.size() * scale, QImage.Format_RGB32)
        image.setDevicePixelRatio(scale)
        image.fill(QColor("#cfdfe6"))
        qp = QPainter(image)
        for w in widgets:
            pm = QPixmap(w.size() * scale)
            pm.setDevicePixelRatio(scale)
            pm.fill(Qt.transparent)
            w.render(pm, QPoint(), QRegion(), QWidget.DrawChildren)
            qp.drawPixmap(w.pos() - rect.topLeft(), pm)
        qp.end()
        image.setText("scale", str(scale))  # so that the description shows it at its real size
        return image


def job(tree, scenes, name, out):
    """Runs in its own process, inside an empty folder."""
    look = Look(tree)
    if name != PAGES:
        shown = load(scenes)[name](look)
        shown = look.desk(*shown) if isinstance(shown, (tuple, list)) else shown
        (shown.grab() if hasattr(shown, "grab") else shown).save(str(out / f"{name}.png"))
        return
    for page in look.hub.page:
        if page != "settings":
            look.window(page).grab().save(str(out / f"window-{page}.png"))
    look.window("settings")
    settings = look.hub.page["settings"]
    for key, _ in settings.SECTIONS:
        settings.show_section(key)
        look.wait(100)
        look.hub.grab().save(str(out / f"settings-{key}.png"))
    look.panel.show()
    look.panel.adjustSize()
    look.wait(100)
    look.panel.grab().save(str(out / "pet-shop.png"))


# ---------------------------------------------------------------- take
def changed(a, b):
    """How much of the picture differs, 0 to 1."""
    from PIL import Image, ImageChops
    a, b = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    if a.size != b.size:
        return 1.0
    grey = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 12 else 0)
    return grey.histogram()[255] / (a.width * a.height)


def usual(name):
    """The caption of a picture that is always looked at."""
    where, _, what = name.partition("-")
    return {"window": f"The window: {what}", "settings": f"Settings: {what}"}.get(where, "The pet shop")


def shown_width(path):
    """How wide the picture is on a screen."""
    from PIL import Image
    with Image.open(path) as im:
        return round(im.width / float(im.info.get("scale", 1)))


def default_base():
    try:
        return "origin/" + gh("pr", "view", "--json", "baseRefName", "--jq", ".baseRefName")
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "origin/main"


def take(args):
    out = Path(args.out).resolve()
    head = Path(git("rev-parse", "--show-toplevel"))
    ref = args.base or default_base()
    try:
        base = git("merge-base", ref, "HEAD")
    except subprocess.CalledProcessError:
        sys.exit(f"Can't compare with {ref}: git fetch, or name another --base (its branch may be merged and gone).")
    scenes = Path(args.scenes).resolve() if args.scenes else None
    captions = {}
    if scenes:
        captions = {n: " ".join((f.__doc__ or n.replace("_", " ")).split()) for n, f in load(scenes).items()}
    if out.exists() and any(out.iterdir()) and not (out / "shots.json").exists():
        sys.exit(f"{out} holds other files: choose another --out")
    kept = {}
    if (out / "shots.json").exists():  # taken again: the captions written by hand stay
        kept = {s["name"]: s["caption"] for s in json.loads((out / "shots.json").read_text(encoding="utf-8"))}
    shutil.rmtree(out, ignore_errors=True)
    failed, wanted = [], []
    with tempfile.TemporaryDirectory(prefix="pr-shots-") as tmp:
        tmp = Path(tmp)
        (tmp / "base").mkdir()
        archive = subprocess.run(["git", "archive", base], check=True, capture_output=True, cwd=head).stdout
        subprocess.run(["tar", "-x", "-C", str(tmp / "base")], input=archive, check=True)

        def run(work):
            side, tree, name = work
            into, cwd = out / side, tmp / f"{side}-{name}"
            into.mkdir(parents=True, exist_ok=True)
            cwd.mkdir()
            cmd = [sys.executable, __file__, "job", str(tree), str(scenes or "-"), name, str(into)]
            env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONDONTWRITEBYTECODE": "1"}
            try:
                r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
                return side, name, r.returncode, r.stderr
            except subprocess.TimeoutExpired:
                return side, name, 1, "took more than 2 minutes"
        jobs = [(side, tree, n) for side, tree in (("before", tmp / "base"), ("after", head)) for n in (PAGES, *captions)]
        with ThreadPoolExecutor(4) as pool:
            for side, name, code, err in pool.map(run, jobs):
                if code and (side == "after" or name == PAGES):  # a scene may well not exist yet in the base
                    failed.append(f"{side} {name}:\n" + "\n".join(err.strip().splitlines()[-6:]))
    for after in sorted((out / "after").glob("*.png"), key=lambda p: (p.stem not in captions, p.stem)):
        before = out / "before" / after.name
        if before.exists() and changed(before, after) < SAME:
            before.unlink()
            after.unlink()
            continue
        caption = captions.get(after.stem) or kept.get(after.stem) or usual(after.stem)
        wanted.append({"name": after.stem, "caption": caption, "before": before.exists(), "width": shown_width(after)})
    gone = sorted(p.stem for p in (out / "before").glob("*.png") if not (out / "after" / p.name).exists())
    (out / "shots.json").write_text(json.dumps(wanted, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Base {base[:8]}. {len(wanted)} picture(s) to show, in {out}:")
    for w in wanted:
        print(f"  {w['name']:24} {'changed' if w['before'] else 'new':8} {w['caption']}")
    if gone:
        print("Only in the base (removed, or renamed):", ", ".join(gone))
    if not wanted and not failed:
        print("Nothing visible changed in the window or the pet shop.")
    for f in failed:
        print("FAILED", f, file=sys.stderr)
    return bool(failed)


# ---------------------------------------------------------------- publish
def section(shots, link):
    """The description's part, between its two markers so that it can be replaced."""
    lines = [START, "## Screenshots", ""]
    for s in shots:
        alt = s["caption"].replace('"', "'").replace("<", "").replace(">", "")
        wide = min(s.get("width", 640), 420 if s["before"] else 640)
        after = f'<img src="{link}/{s["name"]}.png" alt="{alt}" width="{wide}">'
        lines += [f"**{s['caption']}**", ""]
        if s["before"]:
            before = f'<img src="{link}/{s["name"]}-before.png" alt="Before: {alt}" width="{wide}">'
            lines += ["| Before | After |", "|---|---|", f"| {before} | {after} |", ""]
        else:
            lines += [after, ""]
    return "\n".join([*lines, END])


def with_section(body, part):
    """The description with this part in the place of the last one, else before the closing attribution, else at the end."""
    if START in body and END in body:
        return body[:body.index(START)] + part + body[body.index(END) + len(END):]
    foot = re.search(r"\n*^🤖 Generated with .*\Z", body, re.M | re.S)
    top, bottom = (body[:foot.start()], body[foot.start():].strip()) if foot else (body.rstrip(), "")
    return "\n\n".join(t for t in (top, part, bottom) if t) + "\n"


def carry(files, trailer):
    """Commits the files on the branch, then their removal; the folder and what is staged aren't touched. Gives the first
    commit's id."""
    branch, head = git("symbolic-ref", "HEAD"), git("rev-parse", "HEAD")
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git("read-tree", head, env=env)
        for name, path in files.items():
            blob = git("hash-object", "-w", "--no-filters", str(path))
            git("update-index", "--add", "--cacheinfo", f"100644,{blob},{FOLDER}/{name}", env=env)
        tree = git("write-tree", env=env)
    end = f"\n\n{trailer}" if trailer else ""
    first = git("commit-tree", tree, "-p", head, "-m", "docs: pictures for the pull request" + end)
    last = git("commit-tree", f"{head}^{{tree}}", "-p", first, "-m", "docs: take the pull request's pictures out again" + end)
    git("update-ref", branch, last, head)
    return first


def publish(args):
    out = Path(args.out).resolve()
    shots = json.loads((out / "shots.json").read_text(encoding="utf-8"))
    if args.names:
        by_name = {s["name"]: s for s in shots}
        if unknown := [n for n in args.names if n not in by_name]:
            sys.exit(f"No such picture: {', '.join(unknown)}. There are: {', '.join(by_name)}")
        shots = [by_name[n] for n in args.names]
    if not shots:
        sys.exit("No picture to show.")
    repo = json.loads(gh("repo", "view", "--json", "nameWithOwner,visibility"))
    if repo["visibility"] != "PUBLIC":
        sys.exit("The repository isn't public: GitHub wouldn't show pictures linked this way.")
    pr = json.loads(gh("pr", "view", "--json", "number,body,url,state,headRefName"))
    if pr["state"] != "OPEN" or pr["headRefName"] != git("branch", "--show-current"):
        sys.exit("This branch has no open pull request: open it first.")
    files = {}
    for s in shots:
        files[f"{s['name']}.png"] = out / "after" / f"{s['name']}.png"
        if s["before"]:
            files[f"{s['name']}-before.png"] = out / "before" / f"{s['name']}.png"
    sha = carry(files, args.trailer)
    git("push", "origin", "HEAD")
    link = f"https://raw.githubusercontent.com/{repo['nameWithOwner']}/{sha}/{FOLDER}"
    gh("pr", "edit", str(pr["number"]), "--body-file", "-", input=with_section(pr["body"], section(shots, link)))
    print(f"{len(files)} picture(s) in the description of {pr['url']}")
    print("\n".join(f"{link}/{f}" for f in files))


def main():
    if sys.argv[1:2] == ["job"]:
        tree, scenes, name, out = sys.argv[2:]
        job(Path(tree), scenes, name, Path(out))
        sys.stdout.flush()
        os._exit(0)  # Qt's own clean-up has nothing left to do here, and may crash
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="what", required=True)
    t = sub.add_parser("take")
    t.add_argument("scenes", nargs="?")
    t.add_argument("--base", help="what to compare with; else the open pull request's base, else origin/main")
    t.set_defaults(run=take)
    s = sub.add_parser("publish")
    s.add_argument("names", nargs="*", help="the pictures to show, in this order; else all of them")
    s.add_argument("--trailer", help="a last line for the two commits, such as Co-Authored-By: ...")
    s.set_defaults(run=publish)
    for q in (t, s):
        q.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "pr-screenshots"))
    args = p.parse_args()
    sys.exit(args.run(args))


if __name__ == "__main__":
    main()
