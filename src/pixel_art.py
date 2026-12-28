"""Pixel art drawn by the app, to go with the pets: the bed of focus_timer.py and the room of game_window.py."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainterPath

PX = 2  # everything is drawn on a grid of squares, this big unless told otherwise
LINE = QColor("#3d2620")  # the outline, as dark and warm as the pets' own
BED, BED_LIGHT, BED_DARK = QColor("#5f97a3"), QColor("#86bcc2"), QColor("#437582")
FLEECE, FLEECE_DARK, FLEECE_DEEP = QColor("#fff1d8"), QColor("#ecd3b0"), QColor("#cfae8b")
TODO, DONE = QColor("#3a6875"), QColor("#ffc35c")
PINK, PINK_LIGHT = QColor("#f0648c"), QColor("#ffb3c7")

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
