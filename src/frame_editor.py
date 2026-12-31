"""The frame manager: every frame of a pet in one grid, to drag around, a live preview, and the crop of each drawing.
A thin Qt face on frame_edits.FrameEdits (docs/adr/0001): each change is saved, cut and shown at once."""
from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QPixmapCache, QShortcut
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from catalogue import BadSheet, Draft, title_of
from extract_frames import COLS, ROWS
from frame_edits import FrameEdits
from hub import ACCENT, button, label, repolish
from pet_life import SCREEN_FPS


def draw_fitted(qp, pm, cell):
    """A frame standing on the bottom of a cell, as large as fits."""
    if pm.isNull():
        return
    dpr = pm.devicePixelRatio()
    w, h = pm.width() / dpr, pm.height() / dpr
    k = min(1.0, (cell.width() - 6) / w, (cell.height() - 6) / h)
    qp.drawPixmap(QRectF(cell.center().x() - w * k / 2, cell.bottom() - 3 - h * k, w * k, h * k), pm,
                  QRectF(pm.rect()))


class FrameGrid(QWidget):
    """One line per animation, one cell per frame. Drag a frame onto another to swap them (with Option/Alt, to
    copy it there); drag an animation's name onto another to swap the two. A click picks a frame, or a whole
    animation by its name; with Cmd/Ctrl it adds or takes away, with Shift it picks everything up to there."""

    LABEL_W, CELL, GAP = 80, 72, 4

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.press = self.pointer = None
        self.dragging = self.copying = False
        step = self.CELL + self.GAP
        self.setFixedSize(self.LABEL_W + COLS * step, len(ROWS) * step)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Frames: arrows pick one, Shift and arrows move it, M mirrors what is picked")

    def rect_of(self, anim, i=None):
        """The cell of a place, or the name of an animation."""
        step = self.CELL + self.GAP
        y = ROWS.index(anim) * step
        if i is None:
            return QRectF(0, y, self.LABEL_W - self.GAP, self.CELL)
        return QRectF(self.LABEL_W + i * step, y, self.CELL, self.CELL)

    def hit(self, pos):
        """(animation, index) under a point, (animation, None) on its name, or None."""
        for anim in ROWS:
            for i in (None, *range(COLS)):
                if self.rect_of(anim, i).contains(pos):
                    return anim, i
        return None

    def paintEvent(self, _):
        m = self.manager
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        small = qp.font()
        small.setPixelSize(10)
        normal = qp.font()
        anim_now = m.place[0]
        for anim in ROWS:
            name = self.rect_of(anim)
            qp.setFont(normal)
            qp.setPen(QColor(ACCENT if anim == anim_now else "#c5c5c5"))
            qp.drawText(name, Qt.AlignVCenter | Qt.AlignLeft, title_of(anim))
            for i in range(COLS):
                cell = self.rect_of(anim, i)
                picked = (anim, i) in m.picked
                qp.setPen(QPen(QColor(ACCENT), 2 if (anim, i) == m.place else 1) if picked else Qt.NoPen)
                qp.setBrush(QColor(255, 255, 255, 28 if picked else 12))
                qp.drawRoundedRect(cell, 8, 8)
                draw_fitted(qp, m.hub.look(m.pet, anim, i, 62), cell)
                if m.edits.is_edited((anim, i)):  # say what an edited place shows
                    row, col, mirrored = m.edits.slot((anim, i))
                    tag = f"{row} {col + 1}" if (row, col) != (anim, i) else "edited"
                    qp.setFont(small)
                    qp.setPen(QColor(ACCENT))
                    qp.drawText(cell.adjusted(4, 2, -4, -2), Qt.AlignTop | Qt.AlignLeft,
                                tag + ("  ⇋" if mirrored else ""))
        if self.dragging:
            self.paint_drag(qp)

    def paint_drag(self, qp):
        start, over = self.press[1], self.hit(self.pointer)
        qp.setBrush(Qt.NoBrush)
        qp.setPen(QPen(QColor("#4cc2ff"), 2, Qt.DashLine))
        if start[1] is None:  # an animation's name: the whole line it would swap with
            if over:
                qp.drawRoundedRect(self.rect_of(over[0]).united(self.rect_of(over[0], COLS - 1)), 8, 8)
            qp.drawText(self.pointer + QPointF(10, -6), f"Swap {title_of(start[0])}")
            return
        if over and over[1] is not None:
            qp.drawRoundedRect(self.rect_of(*over), 8, 8)
        ghost = QRectF(self.pointer - QPointF(self.CELL / 2, self.CELL / 2), QSize(self.CELL, self.CELL).toSizeF())
        qp.setOpacity(0.8)
        draw_fitted(qp, self.manager.hub.look(self.manager.pet, *start, 62), ghost)
        qp.setOpacity(1)
        qp.drawText(ghost.bottomLeft(), "Copy" if self.copying else "Swap")

    def mousePressEvent(self, e):
        found = self.hit(e.position())
        if e.button() != Qt.LeftButton or found is None:
            return
        m = self.manager
        if e.modifiers() & Qt.ControlModifier:  # Cmd on a Mac
            m.toggle(found)
        elif e.modifiers() & Qt.ShiftModifier:
            m.extend(found)
        else:  # only a plain click can start a drag
            self.press = (e.position(), found)
            m.select(found)

    def mouseMoveEvent(self, e):
        if self.press is None:
            return
        self.pointer = e.position()
        self.copying = bool(e.modifiers() & Qt.AltModifier)
        self.dragging = self.dragging or (self.pointer - self.press[0]).manhattanLength() > 6
        self.update()

    def mouseReleaseEvent(self, e):
        if self.press is None or e.button() != Qt.LeftButton:
            return
        start, over, dragged = self.press[1], self.hit(e.position()), self.dragging
        self.press, self.dragging = None, False
        if dragged and over:
            self.drop(start, over, bool(e.modifiers() & Qt.AltModifier))
        self.update()

    def drop(self, start, over, copy):
        m = self.manager
        if start[1] is None:
            if start[0] != over[0]:
                m.edit(m.edits.swap_anims, start[0], over[0])
                m.select((over[0], None))
        elif over[1] is not None and start != over:
            m.edit(m.edits.copy if copy else m.edits.swap, start, over)
            m.select(over)

    def keyPressEvent(self, e):
        m = self.manager
        anim, i = m.place
        row = ROWS.index(anim)
        step = {Qt.Key_Left: (0, -1), Qt.Key_Right: (0, 1), Qt.Key_Up: (-1, 0), Qt.Key_Down: (1, 0)}.get(e.key())
        if step:
            to = (ROWS[min(max(row + step[0], 0), len(ROWS) - 1)], min(max(i + step[1], 0), COLS - 1))
            if e.modifiers() & Qt.ShiftModifier:
                m.edit(m.edits.swap, m.place, to)
            m.select(to)
        elif e.key() == Qt.Key_M:
            m.mirror()
        else:
            super().keyPressEvent(e)


class CropView(QWidget):
    """The picked drawing on the sprite sheet, with its surroundings: drag its crop to move it, or by a side or corner to
    resize it. With several frames picked, all their crops change alike."""

    GRAB = 8
    ALL = (0, 1, 2, 3)  # every side at once: the crop moves

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.cell = self.box = None
        self.view = QRectF()  # the part of the sheet shown, in sheet pixels
        self.sides = ()  # which of x0, y0, x1, y1 are being dragged
        self.grip = None  # while the crop moves: where on the sheet it was taken, and its box then
        self.setFixedSize(300, 260)
        self.setMouseTracking(True)
        self.setAccessibleName("Crop of this drawing on the sprite sheet")

    def show_cell(self, cell):
        edits = self.manager.edits
        self.cell, self.box = cell, list(edits.box(cell))
        x0, y0, x1, y1 = edits.auto[cell]
        pad = 0.35 * max(x1 - x0, y1 - y0)
        around = QRectF(x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad)
        bx0, by0, bx1, by1 = self.box
        self.view = around.united(QRectF(bx0, by0, bx1 - bx0, by1 - by0).adjusted(-8, -8, 8, 8))
        self.update()

    def scale(self):
        return min(self.width() / self.view.width(), self.height() / self.view.height())

    def origin(self):
        s = self.scale()
        return QPointF((self.width() - self.view.width() * s) / 2, (self.height() - self.view.height() * s) / 2)

    def to_widget(self, x, y):
        return self.origin() + (QPointF(x, y) - self.view.topLeft()) * self.scale()

    def to_sheet(self, pos):
        return (pos - self.origin()) / self.scale() + self.view.topLeft()

    def box_rect(self):
        return QRectF(self.to_widget(*self.box[:2]), self.to_widget(*self.box[2:]))

    def sides_at(self, pos):
        r, g = self.box_rect(), self.GRAB
        if not r.adjusted(-g, -g, g, g).contains(pos):
            return ()
        near = (abs(pos.x() - r.left()), abs(pos.y() - r.top()), abs(pos.x() - r.right()), abs(pos.y() - r.bottom()))
        return tuple(k for k, d in enumerate(near) if d <= g) or self.ALL

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.cell:
            self.sides = self.sides_at(e.position())
            self.grip = self.to_sheet(e.position()), list(self.box)

    def mouseMoveEvent(self, e):
        if not self.cell:
            return
        if self.sides:
            at = self.to_sheet(e.position())
            edits = self.manager.edits
            if self.sides == self.ALL:
                start, (x0, y0, x1, y1) = self.grip
                dx = min(max(round(at.x() - start.x()), -x0), edits.width - x1)
                dy = min(max(round(at.y() - start.y()), -y0), edits.height - y1)
                self.box = [x0 + dx, y0 + dy, x1 + dx, y1 + dy]
                self.update()
                return
            for k in self.sides:
                v = round(at.x() if k % 2 == 0 else at.y())
                limit = edits.width if k % 2 == 0 else edits.height
                lo, hi = (0, self.box[k + 2] - 4) if k < 2 else (self.box[k - 2] + 4, limit)
                self.box[k] = min(max(v, lo), hi)
            self.update()
            return
        sides = self.sides_at(e.position())
        if sides == self.ALL:
            self.setCursor(Qt.SizeAllCursor)
        elif len(sides) > 1:
            self.setCursor(Qt.SizeFDiagCursor if set(sides) in ({0, 1}, {2, 3}) else Qt.SizeBDiagCursor)
        elif sides:
            self.setCursor(Qt.SizeHorCursor if sides[0] % 2 == 0 else Qt.SizeVerCursor)
        else:
            self.unsetCursor()

    def mouseReleaseEvent(self, e):
        if self.sides and e.button() == Qt.LeftButton:
            self.sides = ()
            m = self.manager
            m.edit(m.edits.shift_boxes, m.drawings(), [b - a for a, b in zip(m.edits.box(self.cell), self.box)])

    def paintEvent(self, _):
        if not self.cell:
            return
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        shown = QRectF(self.to_widget(self.view.left(), self.view.top()),
                       self.to_widget(self.view.right(), self.view.bottom()))
        qp.fillRect(shown, QColor(255, 255, 255, 22))
        qp.drawPixmap(shown, self.manager.sheet, self.view)
        crop = self.box_rect()
        outside, inside = QPainterPath(), QPainterPath()
        outside.addRect(shown)
        inside.addRect(crop)
        qp.fillPath(outside.subtracted(inside), QColor(0, 0, 0, 150))
        qp.setPen(QPen(QColor("#4cc2ff"), 1.5))
        qp.setBrush(Qt.NoBrush)
        qp.drawRect(crop)
        qp.setBrush(QColor("#4cc2ff"))
        for x in (crop.left(), crop.center().x(), crop.right()):
            for y in (crop.top(), crop.center().y(), crop.bottom()):
                if (x, y) != (crop.center().x(), crop.center().y()):
                    qp.drawRect(QRectF(x - 3, y - 3, 6, 6))


class Preview(QWidget):
    """The picked animation, playing at the speed it has on screen."""

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.clock = QElapsedTimer()
        self.clock.start()
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self.update)
        self.timer.start()
        self.setFixedSize(300, 150)

    def paintEvent(self, _):
        m = self.manager
        anim = m.place[0]
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor(0, 0, 0, 60))
        qp.drawRoundedRect(QRectF(self.rect()), 10, 10)
        i = int(self.clock.elapsed() / 1000 * SCREEN_FPS[anim]) % COLS
        draw_fitted(qp, m.hub.look(m.pet, anim, i, 130), QRectF(self.rect()).adjusted(0, 6, 0, -8))


class FrameManager(QDialog):
    """A pet's frames, all of them, in a window of their own."""

    HINT = ("Drag a frame onto another to swap them, with Option/Alt to copy it. Drag an animation's name to swap "
            "two animations. Click a name to pick its whole line; Cmd/Ctrl or Shift and a click pick more. "
            "Drag the blue square to move it, its sides to resize it: every picked frame follows. "
            "Your sprite sheet is never changed.")

    def __init__(self, hub, pet, parent=None):
        """`pet`: a pet's name, or a new arrival (Draft). Raises BadSheet when its sheet can't be read."""
        edits = FrameEdits(hub.catalogue.folder_of(pet))
        super().__init__(parent or hub, objectName="hub")
        self.hub, self.pet, self.edits = hub, pet, edits
        self.sheet = QPixmap(str(hub.catalogue.sheet(pet)))
        self.place = self.anchor = ("idle", 0)  # the frame the crop shows, and where a Shift-click starts from
        self.picked = {self.place}  # what the crop, Mirror and Reset frame change; always holds place
        self.setWindowTitle(f"Frames · {title_of(pet.suggested_name if isinstance(pet, Draft) else pet)}")
        self.setAttribute(Qt.WA_DeleteOnClose)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(16)
        self.grid = FrameGrid(self)
        scroll = QScrollArea()
        scroll.setWidget(self.grid)
        scroll.setMinimumWidth(self.grid.width() + 12)
        scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        top.addWidget(scroll, 1)

        side = QVBoxLayout()
        side.setSpacing(8)
        self.preview = Preview(self)
        side.addWidget(self.preview)
        self.title = label("", "rowTitle")
        side.addWidget(self.title)
        self.crop = CropView(self)
        side.addWidget(self.crop)
        tools = QHBoxLayout()
        self.mirror_btn = button("Mirror", "ghost", self.mirror)
        self.crop_btn = button("Reset crop", "ghost", lambda: self.edit(self.edits.reset_boxes, self.drawings()))
        self.frame_btn = button("Reset frame", "ghost", lambda: self.edit(self.edits.reset_frame, *self.picked))
        for b in (self.mirror_btn, self.crop_btn, self.frame_btn):
            tools.addWidget(b)
        side.addLayout(tools)
        side.addStretch()
        top.addLayout(side)
        lay.addLayout(top, 1)

        self.hint = label("", "rowSub", wordWrap=True)
        lay.addWidget(self.hint)
        bottom = QHBoxLayout()
        self.undo_btn = button("Undo", "ghost", self.undo)
        self.redo_btn = button("Redo", "ghost", self.redo)
        self.anim_btn = button("", "ghost", lambda: self.edit(self.edits.reset_anim, self.place[0]))
        self.all_btn = button("Reset all", "danger", lambda: self.edit(self.edits.reset_all))
        self.cancel_btn = button("Cancel", "ghost", self.cancel)
        self.cancel_btn.setToolTip("Close without keeping the changes made since you opened this window")
        self.pick_all_btn = button("Select all", "ghost", self.select_all)
        for b in (self.undo_btn, self.redo_btn, self.pick_all_btn):
            bottom.addWidget(b)
        bottom.addStretch()
        for b in (self.anim_btn, self.all_btn, self.cancel_btn, button("Done", "primary", self.accept)):
            bottom.addWidget(b)
        lay.addLayout(bottom)
        self.anim_btn.setMinimumWidth(140)  # "Reset Stretch": its text changes with the pick
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)  # Enter must not press whatever was last clicked
        QShortcut(QKeySequence.Undo, self, self.undo)
        QShortcut(QKeySequence.Redo, self, self.redo)
        QShortcut(QKeySequence.SelectAll, self, self.select_all)
        self.resize(940, 720)
        self.show_all()
        self.grid.setFocus()

    def undo(self):
        self.edit(self.edits.undo)

    def redo(self):
        self.edit(self.edits.redo)

    def cancel(self):
        if self.edit(self.edits.cancel):
            self.reject()

    def mirror(self):
        self.edit(self.edits.mirror, *self.picked)

    # picking: `found` is what FrameGrid.hit() gives, (animation, index) or (animation, None) for its whole line
    def places_of(self, found):
        return {(found[0], i) for i in range(COLS)} if found[1] is None else {found}

    def drawings(self):
        """The drawings of the sheet the picked frames show."""
        return {self.edits.slot(p)[:2] for p in self.picked}

    def select(self, found):
        """Pick this alone."""
        self.place = self.anchor = (found[0], self.place[1] if found[1] is None else found[1])
        self.picked = self.places_of(found)
        self.show_all()

    def toggle(self, found):
        """Add this to what is picked, or take it away; something always stays picked."""
        places = self.places_of(found)
        if not places <= self.picked:
            self.picked = self.picked | places
            self.place = self.anchor = (found[0], self.place[1] if found[1] is None else found[1])
        elif self.picked - places:
            self.picked = self.picked - places
            if self.place not in self.picked:
                self.place = self.anchor = min(self.picked, key=lambda p: (ROWS.index(p[0]), p[1]))
        self.show_all()

    def extend(self, found):
        """Pick the block of frames from the last one clicked to this one; whole lines, up to a name."""
        rows = sorted((ROWS.index(self.anchor[0]), ROWS.index(found[0])))
        cols = (0, COLS - 1) if found[1] is None else sorted((self.anchor[1], found[1]))
        self.picked = {(anim, i) for anim in ROWS[rows[0]:rows[1] + 1] for i in range(cols[0], cols[1] + 1)}
        self.place = (found[0], self.anchor[1] if found[1] is None else found[1])
        self.show_all()

    def select_all(self):
        self.picked = {(anim, i) for anim in ROWS for i in range(COLS)}
        self.show_all()

    def edit(self, change, *args):
        """Make a change and show it everywhere, the pet on screen included. False when it couldn't be made."""
        error = None
        try:
            change(*args)
        except BadSheet as e:
            error = f"Couldn't change the frames: {e.reason}"
        QPixmapCache.clear()  # Qt remembers files by date to the second: two quick edits could show the first one
        if isinstance(self.pet, Draft):  # not in the shop yet: only the Add a pet page shows it
            self.hub.forget_drafts()
        else:
            self.hub.shop.redraw(self.pet)
        self.show_all(error)
        return not error

    def show_all(self, error=None):
        anim, i = self.place
        row, col, _ = self.edits.slot(self.place)
        source = f"  ·  drawing: {row} {col + 1}" if (row, col) != self.place else ""
        many = f"{len(self.picked)} frames picked, cropped together  ·  " if len(self.picked) > 1 else ""
        self.title.setText(f"{many}{title_of(anim)}, frame {i + 1}{source}")
        self.crop.show_cell((row, col))
        self.crop_btn.setEnabled(any(cell in self.edits.boxes for cell in self.drawings()))
        self.frame_btn.setEnabled(any(self.edits.slot(p) != (*p, False) for p in self.picked))
        self.anim_btn.setText(f"Reset {title_of(anim)}")
        self.anim_btn.setEnabled(any(self.edits.is_edited((anim, k)) for k in range(COLS)))
        self.all_btn.setEnabled(any(self.edits.is_edited((a, k)) for a in ROWS for k in range(COLS)))
        self.undo_btn.setEnabled(bool(self.edits.past))
        self.redo_btn.setEnabled(bool(self.edits.future))
        self.hint.setText(error or self.HINT)
        self.hint.setProperty("error", bool(error))
        repolish(self.hint)
        self.grid.update()
