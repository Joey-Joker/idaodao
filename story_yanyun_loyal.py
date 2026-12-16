"""燕云《燕云旧案》，原事件15015。"""
from story_dialogue import SceneDialogue


DONE = 1


class YanyunLoyal(SceneDialogue):
    panel_slots = (1,)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SHARED_STAGES
        self.stage = SHARED_STAGES[str(spec.quest)]
        self.panel_step = None

    def start(self):
        return [*self._sync_panel(),self.cue(33528)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'yanyun-loyal:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self._sync_panel()
        return self.dialogue(((1,[self.cue(33464),self.cue(3907)]),
                              (self.stage['movie_seconds'],[self.cue(3911)])))

    def leave(self):
        return [self.cue(33540),self.cue(33486),self.cue(12869)]
