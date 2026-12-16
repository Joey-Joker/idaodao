"""燕云《俯瞰苍梧》，原事件 15012。"""
from story_dialogue import SceneDialogue


DONE = 1


class CangwuOverlook(SceneDialogue):
    panel_slots = (1,)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SHARED_STAGES
        self.movie_seconds = SHARED_STAGES[str(spec.quest)]['movie_seconds']
        self.panel_step = None

    def start(self):
        return [*self._sync_panel(),self.cue(33575),self.cue(33464)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'cangwu-overlook:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if not self.next_line:
            return self.dialogue(((self.movie_seconds,[self.cue(33504),self.cue(33530)]),
                                  (.5,[self.cue(33586),self.cue(33590)])))
        due = self.play_due()
        if due is not None:
            return due
        self.advance()
        return self._sync_panel()

    def leave(self):
        return [self.cue(33586),self.cue(33573),self.cue(12869)]
