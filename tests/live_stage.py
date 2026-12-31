"""A Stage with real pets on it and no windows, for what pets do together. Time goes by in go()."""
import random

from pet_life import Command, Configure, PetLife, Rect, World
from shop import Shop
from test_shop import ROSTER, DictStore

SCREEN = Rect(0, 0, 1920, 1040)
DT = 1 / 60


class LiveStage:
    def __init__(self, screens=(SCREEN,), cursor=(900, 500)):
        self.world = World(cursor, tuple(screens), screens[0])
        self.lives, self.said, self.choices, self.tucked, self.ended = {}, [], (), None, {}

    def let_out(self, pet, size, chase, pace):
        self.lives[pet] = PetLife((200, 200), self.world, size=size, chase=chase, pace=pace, rng=random.Random(len(self.lives)))

    def bring_home(self, pet):
        del self.lives[pet]

    def configure(self, pet, size, chase, pace):
        self.lives[pet].handle(Configure(size, chase, pace), self.world)

    def perform(self, pet, action, to=None):
        self.lives[pet].handle(Command(action, to), self.world)

    def life(self, pet):
        return self.lives[pet]

    def exercise(self, pet, kind, ended):
        self.perform(pet, kind)
        self.ended[pet] = ended

    def say(self, pet, text, choices=(), lasts=None, show=None):
        if pet in self.lives and pet != self.tucked:
            self.said.append((pet, text))
            self.choices = dict(choices)

    def tuck(self, pet):
        self.tucked = pet

    def rename(self, old, new):
        self.lives[new] = self.lives.pop(old)

    def go(self, seconds, fetch=None, each=None):
        for _ in range(round(seconds / DT)):
            for pet, life in list(self.lives.items()):
                if pet != self.tucked:
                    life.advance(DT, self.world)
                if pet in self.ended and not life.exercising():
                    self.ended.pop(pet)(life.whole)
            if fetch and fetch.ball:
                life = self.lives[fetch.pet]
                fetch.advance(DT, self.world, (life.x + life.facing * 40, life.y - 50))
            if each:
                each()


def live(active="cat", pace="balanced", **kw):
    stage = LiveStage(**kw)
    s = Shop(ROSTER, DictStore(active=active, pace=pace), stage)
    stage.go(3)
    return s, stage
