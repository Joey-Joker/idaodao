"""神刀的《浪子归家》过场与阿暖下山。"""
from identity_fishing_regions import contains_row
from story_dialogue import SceneDialogue, SceneTracks


RETURN_ENTRY, RETURN_MOVIE, RETURN_DONE = range(3)
FAREWELL_TALK, FAREWELL_WALK, FAREWELL_DONE = range(3)
RETURN_AREA = dict(shape='AREA_SHAPE_CIRCLE',x=78936,y=138462,radius=300)
# 原字幕2608在第88.5秒出现，持续2秒。
RETURN_MOVIE_SECONDS = 90.5
FAREWELL_LINES = (
    (0,33464,0),(0,33504,0),(1.8,856,0),(0,33537,0),(6,38251,2),
    (2,38649,0),(3,38796,4),(3,38802,2),(5,38807,5),(3,38811,6),(2,38815,8),
    (3,38819,3),(5,38823,4),(0,38883,4),(3,38829,2),(3,38837,0),
)


class WanderingReturn(SceneDialogue):
    panel_slots = (1,)
    panel_step = None
    environment_active = False

    def start(self):
        return self._sync_panel(step=0)

    def poll(self):
        d = self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:
            return []
        if self.step==RETURN_DONE:
            return d.c.instances._leave(f'shendao-langzi:{d.instance}'.encode())
        if self.step==RETURN_ENTRY:
            sample = d._sample()
            if sample and sample[0][3]==0 and contains_row(RETURN_AREA,sample[0][:3]):
                self.advance()
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            self.next_line = 0
            self.environment_active = False
            return self._sync_panel(step=1)
        self.environment_active = True
        return self.dialogue(((1,[self.cue(c) for c in (3854,3865,3917)]),
                              (.5,[self.cue(80845)]),
                              (RETURN_MOVIE_SECONDS,[self.cue(80851),self.cue(80842)]),
                              (.5,[self.cue(80832)]),(0,[self.cue(3913)])))

    def leave(self):
        return [self.cue(3913),self.cue(58)] if self.environment_active else [self.cue(58)]


class AnuanFarewell(SceneDialogue):
    panel_slots = (2,)
    panel_step = None

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SCHOOLS

        self.routes = SCHOOLS[8]['stages'][str(spec.quest)]['tracks']
        self.tracks = None
        self.environment_active = False
        dungeon.c.npcs.points['7']['story_steps'] = (FAREWELL_WALK,)

    def start(self):
        return self._sync_panel(step=0)

    def poll(self):
        d = self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:
            return []
        if self.step==FAREWELL_DONE:
            return d.c.instances._leave(f'shendao-anuan:{d.instance}'.encode())
        world = d.c.npcs
        if self.step==FAREWELL_TALK:
            if self.next_line:
                due = self.play_due()
                if due is not None:
                    return due
                self.advance()
                self.next_line = 0
                return []
            sample = d._sample()
            if not sample or sample[0][3]!=0:
                return []
            actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in FAREWELL_LINES if slot}
            if not set(actors.values())<=world.visible:
                return []
            self.environment_active = True
            return self.dialogue([(seconds,[self.cue(cue,actors.get(slot,0))])
                                  for seconds,cue,slot in FAREWELL_LINES])

        packets = []
        if self.tracks is None:
            if any(world.points[slot]['actor'] not in world.visible for slot in self.routes):
                return []
            if not self.environment_active:
                packets.extend((self.cue(33464),self.cue(33504),self.cue(33537)))
                self.environment_active = True
            self.tracks = SceneTracks(d,self.routes)
            self.started = d.clock()
            packets.extend((self.cue(38850),self.cue(38742),self.cue(38855)))
        elapsed = d.clock()-self.started
        packets.extend(self.tracks.poll(elapsed))
        if all(elapsed>=times[-1] for times in self.tracks.times.values()):
            self.advance()
            packets.extend((self.cue(38146),self.cue(38885),*self._sync_panel(step=1)))
        return packets

    def leave(self):
        return [self.cue(58)]
