"""徐海《虚惊一场》，原剧情事件16102。"""
from identity_fishing_regions import contains_row
from story_dialogue import SceneDialogue, SceneTracks


LISTEN, DEPART, DONE = range(3)
MOVIE_SECONDS = 200.3  # 该段原字幕末条325从199.3秒显示1秒。
SPEECH = (
    (2.9,2611,172),(1,2639,170),(6,2651,172),(5,2655,0),
    (4.7,2659,171),(6,2663,0),(8.3,2667,171),(13.4,2671,172),(3,2677,0),
    (17,2681,172),(3,2687,0),(4.9,2691,171),(.3,2695,172),
    (7.7,2707,171),(10,2711,172),(6.1,2717,171),(.8,2721,170),
    (5.3,2725,172),(4.6,2731,171),(.8,2735,172),
)


class JianjueInner(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon,spec)
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.hall = stage['hall']
        self.departure = SceneTracks(dungeon,{'171':stage['departure']})
        self.walk_started = None
        self.panel_step = None
        self.panel_slots = (1,)

    def start(self):
        return self._sync_panel(step=int(self.step==DONE))

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return [*self.start(),*d.c.instances._leave(f'xuhai-jianjue-inner:{d.instance}'.encode())]
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            self.next_line = 0
            return self.start()
        if self.step==DEPART:
            if self.walk_started is None:
                self.walk_started = d.clock()
            elapsed = d.clock()-self.walk_started
            packets = self.departure.poll(elapsed)
            if elapsed >= self.departure.times['171'][-1]:
                packets.extend(self.dialogue([(3,[self.cue(2741)])]))
            return packets
        sample = d._sample()
        if not sample or sample[0][3]!=self.hall['layer'] or not contains_row(self.hall,sample[0][:3]):
            return []
        world = d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for slot in (170,171,172)}
        if set(actors.values()) <= world.visible:
            return self.dialogue([(duration,[self.cue(code,actors.get(slot,0))]) for duration,code,slot in SPEECH])
        return []

    def leave(self):
        return [self.cue(58)]


class JianjueMovie(SceneDialogue):
    def start(self):
        return self._panel_packets(None,None,[0]*32)

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==self.spec.done:
            return d.c.instances._leave(f'xuhai-jianjue-movie:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return []
        return self.dialogue([
            (0.5,[self.cue(3820)]),(1.8,[self.cue(1560),self.cue(3811)]),
            (MOVIE_SECONDS,[self.cue(3746)]),(0.5,[self.cue(3832)]),
        ])

    def leave(self):
        return [self.cue(708)] if self.step==self.spec.done else [self.cue(3832),self.cue(708)]
