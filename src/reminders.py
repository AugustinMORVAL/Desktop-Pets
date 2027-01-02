"""Remind me: a few words the user wants to hear again at a moment they pick, from a pet.
No Qt here (docs/adr/0001): time comes in through tick(now), in seconds since 1970, every few seconds.

A moment is one of two things, so that no clock change loses or doubles a reminder:
- a number, seconds since 1970, for "in 10 minutes": it comes 10 minutes later, whatever the clocks do meanwhile;
- a local time as text, "2026-03-29T09:00:00", for "tomorrow at 9:00" and all that repeats: 9:00 on the clock where the
  user is then. It is turned into seconds only when it is looked at."""
import math
import random
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from datetime import time as clock_time

from saved import load, save, words_of
from thoughts import LONGEST

MOST = 50      # as many as the pets can remember
SNOOZE = 10 * 60  # s
AWAY = 5 * 60  # s without a tick: the computer slept or was locked, and the user is back
EVERY = {"": "Once", "day": "Every day", "weekday": "Weekdays"}
MORNING, AFTERNOON, EVENING = 9, 14, 19  # o'clock, for the easy moments
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")  # not strftime's: Qt turns those into
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")                                                                # the computer's language
FULL = "That's as much as I can remember. Tick some off first?"
NOT_VITAL = "Please don't count on this for medicine or anything vital: the app may be closed."


# ---------------------------------------------------------------- moments
def instant(at) -> float:
    """A moment in seconds since 1970. A local time that is skipped in spring comes an hour later; one that happens twice in
    autumn is the first of the two."""
    return at if isinstance(at, float) else datetime.fromisoformat(at).timestamp()


def on(day, hour, minute=0) -> str:
    return datetime.combine(day, clock_time(hour, minute)).isoformat()


def following(at, every, now) -> str:
    """The next time after now that a repeated one comes, at the same time of day."""
    then, day = datetime.fromisoformat(at).time(), date.fromtimestamp(now)
    while True:
        when = datetime.combine(day, then).isoformat()
        if instant(when) > now and (every == "day" or day.weekday() < 5):
            return when
        day += timedelta(days=1)


def easy_moments(now) -> list:
    """[(what its button says, the moment)], the ones that make sense at this time of day."""
    today, hour = date.fromtimestamp(now), datetime.fromtimestamp(now).hour
    out = [("In 10 minutes", now + 600.0), ("In 1 hour", now + 3600.0)]
    for name, until, at in (("This morning", 5, MORNING), ("This afternoon", AFTERNOON - 1, AFTERNOON),
                            ("This evening", EVENING - 1, EVENING)):
        if hour < until:
            out.append((f"{name}, {at}:00", on(today, at)))
            break
    return out + [(f"Tomorrow, {MORNING}:00", on(today + timedelta(days=1), MORNING))]


def moment_words(at, now) -> str:
    """"today at 14:00", "tomorrow at 9:00", "Friday 2 January at 9:00"."""
    when = datetime.fromtimestamp(instant(at))
    days = (when.date() - date.fromtimestamp(now)).days
    day = {0: "today", 1: "tomorrow"}.get(days) or f"{DAYS[when.weekday()]} {when.day} {MONTHS[when.month - 1]}"
    return f"{day}{f' {when.year}' * (days > 300)} at {clock(when)}"


def clock(when) -> str:
    return f"{when.hour}:{when:%M}"


# ---------------------------------------------------------------- what is remembered
@dataclass(eq=False)
class Reminder:
    text: str
    at: float | str | None    # when it comes next; None once it has, if it doesn't repeat
    every: str = ""           # an EVERY key
    anyway: bool = False      # also during a focus or a rough day
    later: float | None = None  # asked for again in a while, besides its usual moment
    come: bool = False        # it had come before `at`: for one that repeats
    waiting: bool = False     # its moment came, and it isn't done
    unsaid: bool = False      # a pet is still to say it
    again: bool = False       # it may be said once more, when the user comes back
    seen: bool = True         # they know that it waits: no sign for it

    def due(self) -> float:
        return min((instant(m) for m in (self.at, self.later) if m is not None), default=math.inf)

    def when(self, now) -> str:
        """For the list."""
        if self.waiting:
            return "Waiting"
        usual = f"{EVERY[self.every]} at {clock(datetime.fromisoformat(self.at))}" if self.every else ""
        once = moment_words(self.later or self.at, now) if self.later or not usual else ""
        text = f"{once}, then {usual.lower()}" if once and usual else once or usual
        return text[0].upper() + text[1:] + ", even while you focus" * self.anyway


def reminder(raw) -> Reminder:
    """From what was saved; an error if it makes no sense."""
    def moment(m, kinds):
        m = float(m) if type(m) is int else m
        if m is not None:
            if not isinstance(m, kinds):
                raise ValueError(m)
            moment_words(m, 0)  # an error if the computer can't work with it
        return m
    every = raw.get("every", "")
    r = Reminder(words_of(raw["text"], LONGEST), moment(raw["at"], str if every else (float, str)), every,
                 later=moment(raw.get("later"), float))
    for flag in ("anyway", "come", "waiting", "unsaid", "again"):
        setattr(r, flag, raw.get(flag) is True)
    r.seen = raw.get("seen") is not False
    if every not in EVERY or every and r.at is None:
        raise ValueError(every)
    if r.due() == math.inf and not r.waiting:  # it would never come: better too early than never
        r.waiting = r.unsaid = True
    return r


class Reminders:
    """The only writer of the store key `reminders`, written at each change so that a crash loses nothing."""

    def __init__(self, store):
        self.store, self.subscribers = store, []
        self.all = load(store, "reminders", reminder)
        self.now = None   # the last tick's
        self.gone = None  # (place, a copy, itself) of the one ticked or removed last, to undo it

    # reading
    def subscribe(self, fn):
        self.subscribers.append(fn)

    def full(self) -> bool:
        return len(self.all) >= MOST

    def listed(self) -> list:
        """Those that wait on top, then as they come."""
        return sorted(self.all, key=lambda r: (not r.waiting, r.due()))

    def waiting(self) -> list:
        """Those that were said and aren't done."""
        return [r for r in self.all if r.waiting and not r.unsaid]

    def unseen(self) -> int:
        """How many the sign on the icon is for."""
        return sum(not r.seen for r in self.waiting())

    def to_say(self, quiet) -> list:
        """quiet: a focus or a rough day is on."""
        return [r for r in self.all if r.unsaid and (r.anyway or not quiet)]

    # commands
    def add(self, text, at, every="", anyway=False, instead=None):
        """The new one, in the place of `instead` if given; None if it can't be kept: no words, or too many already."""
        text = " ".join(text.split())[:LONGEST]
        if not text or self.full() and instead not in self.all:
            return None
        later = None
        if every and isinstance(at, float):  # in 10 minutes, and then at this time of day
            later, at = at, following(datetime.fromtimestamp(at).replace(second=0, microsecond=0).isoformat(), every, at)
        elif every == "weekday":  # the first one too
            at = following(at, every, instant(at) - 1)
        r = Reminder(text, at, every, anyway, later)
        if instead in self.all:
            if self.gone and self.gone[2] is instead:  # undoing its Done would bring it back beside the new one
                self.gone = None
            self.all[self.all.index(instead)] = r
        else:
            self.all.append(r)
        self._changed()
        return r

    def snooze(self, reminders, now):
        """Again in 10 minutes; whatever repeats also comes at its usual time."""
        for r in reminders:
            if r in self.all:
                r.later, r.waiting, r.unsaid = now + SNOOZE, False, False
        self._changed()

    def done(self, r):
        """Ticked away; one that repeats comes back at its next time."""
        if r.every and r in self.all:  # else removed or changed in the list, while a pet was saying it
            self._remember(r)
            r.waiting, r.unsaid, r.later = False, False, None
            self._changed()
        else:
            self.remove(r)

    def remove(self, r):
        if r in self.all:
            self._remember(r)
            self.all.remove(r)
            self._changed()

    def undo(self):
        """Bring back what was ticked or removed last."""
        if self.gone:
            (i, was, r), self.gone = self.gone, None
            vars(r).update(was)
            if r not in self.all:
                self.all.insert(i, r)
            self._changed()

    def forget(self):
        """Too late to undo."""
        self.gone = None
        self._changed()

    def look(self):
        """The user saw the list."""
        if self.unseen():
            for r in self.waiting():
                r.seen = True
            self._changed()

    def told(self, reminders):
        for r in reminders:
            r.unsaid = False
        self._changed()

    def tick(self, now):
        gap, self.now = math.inf if self.now is None else now - self.now, now
        changed = False
        for r in self.all:
            if gap < -60:  # the clock was set back: "in 10 minutes" is still in 10 minutes
                r.at = r.at + gap if isinstance(r.at, float) else r.at
                r.later = r.later + gap if r.later else None
                changed = True
            if r.come and instant(r.at) > now + 4 * 86400:  # it was far ahead for a while: back to the next usual time
                r.at, changed = following(r.at, r.every, now), True
            if now >= r.due():
                if r.later and now >= r.later:
                    r.later = None
                if r.at is not None and now >= instant(r.at):
                    r.at, r.come = following(r.at, r.every, now) if r.every else None, bool(r.every)
                r.waiting = r.unsaid = r.again = changed = True
                r.seen = False
            elif gap > AWAY and r.waiting and r.again and not r.unsaid and not r.seen:
                r.unsaid, r.again, changed = True, False, True
        if changed:
            self._changed()

    # inside
    def _remember(self, r):
        self.gone = self.all.index(r), dict(vars(r)), r

    def _changed(self):
        save(self.store, "reminders", self.all)
        for fn in list(self.subscribers):
            fn()


# ---------------------------------------------------------------- who says it, and when
class Teller:
    """Has a pet come over and say what is due. Never over something else: it waits its turn, and tries again at each tick."""
    LASTS = 20  # s that what it says stays: longer than usual, they may be busy
    TRIP = 20  # s that a pet has to come over; after that another one may

    def __init__(self, reminders, shop, focus, exercises, rough, rng=random, clock=time.time):
        self.reminders, self.shop, self.rng, self.clock = reminders, shop, rng, clock
        self.focus, self.exercises, self.rough = focus, exercises, rough
        self.busy = lambda: False  # a bubble is there, or something is being typed
        self.show = lambda: None   # opens the list
        self.note = lambda text: None  # the system's notification: no pet is in sight to say it
        self.coming, self.until = None, 0

    def tick(self, now):
        self.reminders.tick(now)
        if not (self.coming in self.shop.on_screen() and now < self.until):
            self.coming = None
            self._speak(now)

    def _speak(self, now, came=None):
        shop, stage = self.shop, self.shop.stage
        quiet = shop.asleep or shop.resting
        due = self.reminders.to_say(quiet)
        if not due or self.busy() or self.exercises.pet or self.focus.owed or self.focus.playing or self.rough.arrives:
            return
        here = shop.on_screen()
        pet = came if came in here else self.rng.choice(here) if here else self.focus.pet
        if came is None and here and not quiet and not shop.less_motion:
            self.coming, self.until = pet, now + self.TRIP
            stage.exercise(pet, "come_over", lambda whole: self._came(pet))
            return
        one = due[0]
        if len(due) == 1:
            text = f"You asked me: {one.text}"
            choices = (("Done", lambda: self._done(pet, one)),
                       ("In 10 minutes", lambda: self.reminders.snooze([one], self.clock())))
        else:
            text, choices = f"{len(due)} things you asked me to remember", (("Show me", self.show),)
        if pet:
            if here:
                stage.perform(pet, "listen")  # it stays beside its bubble
            stage.say(pet, text, choices, lasts=self.LASTS)
        else:
            self.note(text)
        self.reminders.told(due)

    def _came(self, pet):
        self.coming = None
        self._speak(self.clock(), pet)

    def _done(self, pet, r):
        self.reminders.done(r)
        if pet in self.shop.on_screen() and not self.shop.quiet:
            self.shop.stage.perform(pet, "treat")  # hearts
