"""秦川《沧林偃月》，原事件18031。"""
from identity_fishing_regions import contains_row
from story_dialogue import SceneDialogue


DONE = 1


class CanglinStory(SceneDialogue):
    panel_slots = (1,)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SHARED_STAGES

        self.stage = SHARED_STAGES[str(spec.quest)]
        self.panel_step = None

    def start(self):
        return [*self._sync_panel(),self.cue(3917),self.cue(3854),self.cue(3865)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'qinchuan-canglin:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self._sync_panel()
        sample = d._sample()
        area = self.stage['observation']
        if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
            return []
        return self.dialogue(((self.stage['movie_seconds'],[self.cue(3911),self.cue(3907)]),))

    def leave(self):
        return [self.cue(55),self.cue(3913)]
