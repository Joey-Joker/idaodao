"""开封《客栈奇遇》，原事件16401。"""
from story_dialogue import SceneDialogue


class KaifengInn(SceneDialogue):
    panel_slots = (2,)

    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        self.panel_step = None

    def start(self):
        return self._sync_panel()

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == self.spec.done:
            return [*self.start(), *d.c.instances._leave(f'kaifeng-inn:{d.instance}'.encode())]
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            result = self.play_due()
            if result is not None:
                return result
            self.advance()
            return self.start()

        world = d.c.npcs
        first, second = (world.points[slot]['actor'] for slot in ('317', '318'))
        if first not in world.visible or second not in world.visible:
            return []
        return self.dialogue([
            (.5, [self.cue(350), self.cue(113)]),
            (2.8, [self.cue(116, first)]),
            (3.8, [self.cue(120, second)]),
            (5.4, [self.cue(128, first)]),
            (6.1, [self.cue(134, second)]),
            (7, [self.cue(140, first)]),
            (5.8, [self.cue(146, second)]),
            (6.2, [self.cue(152, first)]),
            (4, [self.cue(158, second)]),
            (1.5, [self.cue(204)]),
        ])

    def leave(self):
        return [self.cue(93)] if self.next_line and self.step != self.spec.done else []
