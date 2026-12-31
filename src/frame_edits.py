"""Editing one pet's frames: which drawing of the sheet each place of each animation shows, mirrored or not, and
how each drawing is cropped. Every change is saved and cut at once, and can be undone. No Qt here (docs/adr/0001).

A place is (animation, index); a cell is a drawing of the sheet, (row, column)."""
from pathlib import Path

import extract_frames
from catalogue import BadSheet

MIN_BOX = 4  # sheet pixels: the smallest a crop can get


class FrameEdits:
    def __init__(self, folder: Path):
        """Raises BadSheet when the sheet can't be read."""
        self.folder = folder
        try:
            self.img = extract_frames.read_sheet(folder)
            self.auto = extract_frames.auto_boxes(self.img)
            self.height, self.width = self.img.shape[:2]
            self.layout = extract_frames.layout_of(folder)
            self.boxes = extract_frames.boxes_of(folder, self.width, self.height)
        except Exception as e:
            raise BadSheet(str(e)) from e
        self.past, self.future = [], []  # (layout, boxes) before and after where we are

    def slot(self, place):
        """(row, column, mirrored) shown at a place."""
        anim, i = place
        return self.layout[anim][i]

    def box(self, cell):
        return self.boxes.get(cell, self.auto[cell])

    def is_edited(self, place):
        return self.slot(place) != (*place, False) or self.slot(place)[:2] in self.boxes

    # ------------------------------------------------------------ edits
    def swap(self, a, b):
        """Two places trade what they show."""
        self._set_slots({a: self.slot(b), b: self.slot(a)})

    def copy(self, a, b):
        """Place b shows what a shows."""
        self._set_slots({b: self.slot(a)})

    def swap_anims(self, a, b):
        layout = dict(self.layout)
        layout[a], layout[b] = self.layout[b], self.layout[a]
        self._apply(layout, self.boxes)

    def mirror(self, *places):
        """Turn each place around: one already mirrored goes back. One change to undo, however many places."""
        self._set_slots({p: (*self.slot(p)[:2], not self.slot(p)[2]) for p in places})

    def reset_frame(self, *places):
        """Each place shows its own drawing again, as on the sheet. One change to undo."""
        self._set_slots({p: (*p, False) for p in places})

    def reset_anim(self, anim):
        """Its own row of the sheet again, in order, with the crops found automatically."""
        layout = {**self.layout, anim: extract_frames.default_layout()[anim]}
        self._apply(layout, {k: v for k, v in self.boxes.items() if k[0] != anim})

    def reset_all(self):
        self._apply(extract_frames.default_layout(), {})

    def set_box(self, cell, box):
        """Crop a drawing anew, wherever it is shown: the other cells holding it (see auto_boxes) follow."""
        x0, y0, x1, y1 = (int(round(v)) for v in box)
        x0 = min(max(x0, 0), self.width - MIN_BOX)
        y0 = min(max(y0, 0), self.height - MIN_BOX)
        box = (x0, y0, max(min(x1, self.width), x0 + MIN_BOX), max(min(y1, self.height), y0 + MIN_BOX))
        same = [k for k, auto in self.auto.items() if auto == self.auto[cell]]
        boxes = {k: v for k, v in self.boxes.items() if k not in same}
        if box != self.auto[cell]:
            boxes.update(dict.fromkeys(same, box))
        self._apply(self.layout, boxes)

    def reset_box(self, cell):
        self.set_box(cell, self.auto[cell])

    def undo(self):
        self._travel(self.past, self.future)

    def redo(self):
        self._travel(self.future, self.past)

    # ------------------------------------------------------------ saving
    def _set_slots(self, changes):
        layout = {a: list(slots) for a, slots in self.layout.items()}
        for (anim, i), slot in changes.items():
            layout[anim][i] = slot
        self._apply(layout, self.boxes)

    def _apply(self, layout, boxes):
        if (layout, boxes) == (self.layout, self.boxes):
            return
        before = (self.layout, self.boxes)
        self._save(layout, boxes)
        self.past.append(before)
        self.future.clear()

    def _travel(self, source, target):
        if source:
            before = (self.layout, self.boxes)
            self._save(*source[-1])
            source.pop()
            target.append(before)

    def _save(self, layout, boxes):
        try:
            extract_frames.save_edits(self.folder, layout, boxes)
            extract_frames.extract(self.folder, self.img, self.auto)
        except Exception as e:
            raise BadSheet(str(e)) from e
        self.layout, self.boxes = layout, boxes
