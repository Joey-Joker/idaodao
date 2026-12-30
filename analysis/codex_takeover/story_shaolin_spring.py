"""少林《春暖冰消》，原事件18542。"""
from story_dialogue import SceneDialogue


class ShaolinSpring(SceneDialogue):
    panel_slots = (2,)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        self.panel_step = None

    def start(self):
        return self._sync_panel()

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==self.spec.done:
            return [*self.start(),*d.c.instances._leave(f'shaolin-spring:{d.instance}'.encode())]
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            result = self.play_due()
            if result is not None:
                return result
            self.advance()
            return self.start()
        return self.dialogue([
            (.5,[self.cue(33464)]),(.5,[self.cue(33504)]),
            (4,[self.cue(649179)]),(.5,[self.cue(649176),self.cue(649162)]),
        ])

    def leave(self):
        return ([self.cue(648909)] if self.step==self.spec.done else
                [self.cue(649162),self.cue(648909)])

