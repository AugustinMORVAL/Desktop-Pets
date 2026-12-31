"""Pixel art drawn by the app, to go with the pets: the bed of focus_timer.py and the room of game_window.py."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath

PX = 2  # everything is drawn on a grid of squares, this big unless told otherwise
LINE = QColor("#3d2620")  # the outline, as dark and warm as the pets' own
BED, BED_LIGHT, BED_DARK = QColor("#5f97a3"), QColor("#86bcc2"), QColor("#437582")
FLEECE, FLEECE_DARK, FLEECE_DEEP = QColor("#fff1d8"), QColor("#ecd3b0"), QColor("#cfae8b")
TODO, DONE = QColor("#3a6875"), QColor("#ffc35c")
PINK, PINK_LIGHT = QColor("#f0648c"), QColor("#ffb3c7")
SOFT = QColor("#7d6d5e")  # a treasure not found yet, on the window's dark cards

PAW = (".XX.XX.",
       ".XX.XX.",
       "X.....X",
       "X.XXX.X",
       ".XXXXX.",
       ".XXXXX.")
HEART = (".XX.XX.",
         "XooXXXX",
         "XoXXXXX",
         ".XXXXX.",
         "..XXX..",
         "...X...")

# What pets bring back (treasures.py): the rows, and the colour of each letter. The outline is added when drawn.
TREASURES = {
    "leaf": (("..........XXX",
              ".......XXXXoX",
              ".....XXXXXoXX",
              "....XXXoXoXXX",
              "...XXXXooXXXX",
              "..XXoXXoXXXX.",
              "..XXXooXXXXX.",
              "..XXXoooooX..",
              ".XXXoXXXXXX..",
              ".XXoXXXXXX...",
              ".XoXXXXX.....",
              ".dXXX........",
              "d............"), {"X": "#6fae5c", "o": "#b5dc8a", "d": "#8a5a34"}),
    "shell": (("....XXXXX....",
               "..XXXoXoXXX..",
               ".XXoXXoXXoXX.",
               ".XXoXXoXXoXX.",
               "XoXXoXoXoXXoX",
               "XXoXoXoXoXoXX",
               "XXoXoXoXoXoXX",
               ".XXoXoXoXoXX.",
               ".XXoXXoXXoXX.",
               "..XXoXoXoXX..",
               "...XXoooXX...",
               "...ddXXXdd...",
               "...ddddddd..."), {"X": "#f7a99a", "o": "#d9705f", "d": "#ffd9c4"}),
    "button": (("....XXXXX....",
                "..XXoooooXX..",
                ".XooXXXXXXXX.",
                ".XoXXXXXXXdX.",
                "XoXX##X##XXdX",
                "XoXX##X##XXdX",
                "XoXXXXXXXXXdX",
                "XoXX##X##XXdX",
                "XXXX##X##XXdX",
                ".XXXXXXXXXdX.",
                ".XXXXXXXXddX.",
                "..XXdddddXX..",
                "....XXXXX...."), {"X": "#5fa3c9", "o": "#b4def0", "d": "#3f7898", "#": "#3d2620"}),
    "acorn": ((".....dd......",
               ".....dd......",
               "...dddddd....",
               "..dpdpdpdpd..",
               ".dpdpdpdpdpd.",
               ".ddpdpdpdpdd.",
               ".ddddddddddd.",
               "..XoXXXXXXs..",
               "..XoXXXXXXs..",
               "..XoXXXXXss..",
               "...XXXXXXs...",
               "....XXXss....",
               "......s......"), {"d": "#8a5a34", "p": "#b98550", "X": "#d99a4e", "o": "#f6cf8c", "s": "#b8763a"}),
    "feather": (("..........XX.",
                 "........XXoXX",
                 "......XXXooXX",
                 ".....XXXooXXX",
                 "....XXXooXXX.",
                 "...XXXooXXXX.",
                 "...XXooXXX...",
                 "..XXXoXXXXX..",
                 "..XXooXXX....",
                 "..XooXXX.....",
                 "..ooXX.......",
                 ".d...........",
                 "d............"), {"X": "#8fb8e8", "o": "#eaf3ff", "d": "#c9b59a"}),
    "pebble": ((".....XXXXX...",
                "...XXoooXXXX.",
                "..XooooXXXXXX",
                ".XoooXXXXXXXX",
                ".XooXXXXXXXdX",
                "wwXXXXXXXXXdd",
                "XXwwwXXXXXwww",
                "XXXXXwwwwwwdd",
                ".XXXXXXXXdddd",
                "..dddddddddd."), {"X": "#a3a7ad", "o": "#d5d9dd", "d": "#777c85", "w": "#f2f0ea"}),
    "flower": (("....XXX......",
                "...XXoXX.....",
                ".XXXXoXXXX...",
                "XXXoXXXoXXX..",
                "XoXXyyyXXoX..",
                "XXXXyyyXXXX..",
                ".XXXyyyXXX...",
                "..XXXoXXX....",
                "..XXXoXXX....",
                "...XX.XX.....",
                ".....g...gg..",
                ".....g.ggg...",
                ".....ggg.....",
                ".....g......."), {"X": "#f48fb1", "o": "#ffd0de", "y": "#ffcb4d", "g": "#5f9e5a"}),
    "star": ((".....XX......",
              ".....XX......",
              "....oXXX.....",
              "....oXXX.....",
              "oooooXXXXXXXd",
              ".oooXXXXXXXd.",
              "..XXXXXXXXd..",
              "...XXXXXXd...",
              "...XXXXXXd...",
              "..oXXXXXXXd..",
              "..XXXXddXXd..",
              "..XXd...dXd..",
              ".XX.......dd."), {"X": "#ffcf4f", "o": "#fff0ae", "d": "#e59f35"}),
    "marble": (("....XXXXX....",
                "..XXXXXXXXX..",
                ".XXwwXXXooXX.",
                ".XwwXXXooccX.",
                "XXwXXXXoocXXd",
                "XXXXXXXoocXXd",
                "XXXXXXoocXXXd",
                "XXXXoooccXXdd",
                "XXoooccXXXXdd",
                ".XoccXXXXXdd.",
                ".XXXXXXXXddd.",
                "..XXXXddddd..",
                "....ddddd...."), {"X": "#8fd8cf", "w": "#ffffff", "o": "#f08a5d", "c": "#ffd36b", "d": "#5baba5"}),
    "key": (("..XXXXX......",
             ".XooXXXd.....",
             "XoX...XXd....",
             "XX.....Xd....",
             "XX.....Xd....",
             "XXX...XXd....",
             ".XXXXXXXd....",
             "..XXXXXXXd...",
             "......dXXXd..",
             ".......dXXXd.",
             "........XXXXd",
             ".......XX.XXX",
             "........X..Xd"), {"X": "#e0ac4c", "o": "#fbe3a0", "d": "#b07f30"}),
    "mushroom": (("....XXXXX....",
                  "..XXXXoooXX..",
                  ".XoooXoooXXX.",
                  ".XoooXXXXXoX.",
                  "XXoooXXXXooXX",
                  "XXXXXXooXooXX",
                  "XoXXXXooXXXXX",
                  "ddddddddddddd",
                  "...ssssssp...",
                  "....ssssp....",
                  "....ssssp....",
                  "....ssssp....",
                  "...sssssspp.."), {"X": "#e0584f", "o": "#fff3e2", "d": "#b23d3a", "s": "#fbe7c8", "p": "#d9bd92"}),
    "cherries": ((".......gg....",
                  "......gLLgg..",
                  ".....ggLLLLg.",
                  "....g.g.gggg.",
                  "...g..g......",
                  "...g...g.....",
                  "..g.....g....",
                  ".XXXX...g....",
                  "XooXXX.XXXX..",
                  "XoXXXXXooXXX.",
                  "XXXXXdXoXXXX.",
                  ".XXXd.XXXXXd.",
                  ".......XXXd.."), {"X": "#df4453", "o": "#ffb3b0", "d": "#a92a40", "g": "#5f9e5a", "L": "#8cc474"}),
}


def stamp(qp, art, x, y, color, light=None, columns=99):
    """Pixel art given as rows of text: X in color, o in light. Only its first columns."""
    for j, row in enumerate(art):
        for i, c in enumerate(row[:columns]):
            if c != ".":
                qp.fillRect(x + i, y + j, 1, 1, light if c == "o" and light else color)


def outlined(qp, art, x, y, color, light=None):
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        stamp(qp, art, x + dx, y + dy, LINE)
    stamp(qp, art, x, y, color, light)


def treasure(kind, found=True):
    """The treasure on its own, a square larger all around for the outline; not found yet: only a soft outline."""
    rows, colors = TREASURES[kind]
    im = grid_image(max(map(len, rows)) + 2, len(rows) + 2)
    qp = QPainter(im)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        stamp(qp, rows, 1 + dx, 1 + dy, LINE if found else SOFT)
    if not found:
        qp.setCompositionMode(QPainter.CompositionMode_Clear)
        stamp(qp, rows, 1, 1, LINE)
        qp.setCompositionMode(QPainter.CompositionMode_SourceOver)
    for j, row in enumerate(rows if found else ()):
        for i, c in enumerate(row):
            if c != ".":
                qp.fillRect(1 + i, 1 + j, 1, 1, QColor(colors[c]))
    qp.end()
    return im


def oval(cx, cy, rx, ry):
    p = QPainterPath()
    p.addEllipse(QPointF(cx, cy), rx, ry)
    return p


def grid_image(w, h):
    im = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    im.fill(Qt.transparent)
    return im


def tag(qp, x, y, w, h, strings=0):
    """A shop tag; strings: how far above it hangs from."""
    for sx in (x + 6, x + w - 7):
        qp.fillRect(sx, y - strings, 1, strings, LINE)
    for inset, color in ((0, LINE), (1, FLEECE)):  # corners cut by a square
        qp.fillRect(x + inset + 1, y + inset, w - 2 * inset - 2, h - 2 * inset, color)
        qp.fillRect(x + inset, y + inset + 1, w - 2 * inset, h - 2 * inset - 2, color)
    qp.fillRect(x + 2, y + h - 2, w - 4, 1, FLEECE_DARK)


def words_font(px):
    font = QFont(["Arial Rounded MT Bold", "Segoe UI"])
    font.setPixelSize(px)
    font.setBold(True)
    return font


def words(qp, x, y, w, h, text, px=14, color=LINE, size=PX):
    """Text in a box given in squares, over the drawing (letters aren't pixel art: they stay easy to read)."""
    qp.setFont(words_font(px))
    qp.setPen(color)
    qp.drawText(QRectF(x * size, y * size, w * size, h * size), Qt.AlignCenter, text)


def blow_up(qp, image, size=PX):
    """The grid on the widget: not smoothed, so the squares stay square."""
    qp.drawImage(QRectF(0, 0, image.width() * size, image.height() * size), image, QRectF(image.rect()))
