"""长生剑派《长生之景》，原事件 18944。"""
from native_system_chat import build_system_chat
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks, WaveDialogue
from story_tianlei_dream import within


ARRIVAL, EXPLAIN, FOLLOW, WARNING, FIGHT = range(5)
DEBRIEF = FIGHT + (1 << 6) - 1
TREE, FLOWER, PROPHECY, ANSWER, DONE = range(DEBRIEF+1, DEBRIEF+6)
GATES = {ARRIVAL:'300011', EXPLAIN:'300004', FOLLOW:'300005',
         DEBRIEF:'300013', TREE:'300007', ANSWER:'300012'}
NAMES = {EXPLAIN:'到前方与公孙灵说明来意', FOLLOW:'跟上公孙灵',
         FIGHT:'击败蒙面刀客与剑客', DEBRIEF:'去找公孙灵',
         TREE:'到文玉树前', FLOWER:'观察文玉花', ANSWER:'到公孙灵身边听她解读'}

LINES = {
    ARRIVAL:((.5,794000,0),(4,794006,0),(7,794010,0),(0,794019,0),
             (1,794014,5),(1,794025,0),(.5,794030,0)),
    WARNING:((4,789725,5),(3,789733,0)),
}
HOME = {
    EXPLAIN:((.5,788745,0),(2,790071,0),(2,658888,5),(4,789637,5),
             (2,789642,0),(.5,790893,0)),
    DEBRIEF:((0,792618,0),(.5,791899,0),(3,791909,15),(5,791925,0),
             (4,791930,15),(0,791936,0),(4,791941,0),(2,791946,15),
             (4,791952,0),(2,791957,15),(.5,792030,0)),
    TREE:((5,792927,0),(5,791635,15),(3,791641,0),(7,791646,15),
          (3,791652,0),(1,789996,15),(0,693938,0),(4,790000,0),
          (6,790003,15),(.5,693846,0),(0,793930,0),(9,793295,15),
          (6,793305,15),(5,793311,15),(.5,793754,0)),
    PROPHECY:((0,793767,0),(2,793427,0),(2,793895,0),(.5,793846,0)),
    ANSWER:((0,793853,0),(7,793511,15),(9,793516,15),(4,793521,0),
            (0,793856,0),(11,793525,15),(2,793530,0),(5,793672,0),(0,793678,0)),
}
VISITOR = {
    EXPLAIN:((.5,793926,0),(6,790067,0),(5,658842,5),(3,789671,5),
             (2,789667,0),(.5,790912,0)),
    DEBRIEF:((0,792618,0),(.5,791899,0),(5,791904,15),(8,791914,0),
             (13,791918,15),(5,791844,0),(5,791849,15),(0,791855,0),
             (6,791860,0),(8,791865,15),(5,791871,0),(2,791876,15),(.5,791885,0)),
    TREE:((5,792927,0),(7,791616,15),(8,791622,15),(8,791628,15),
          (1,789936,15),(0,791003,0),(3,789940,0),(5,789943,15),
          (7,789947,0),(10,789950,15),(13,792942,15),(.5,793820,0),
          (1,793324,15),(2,793329,0),(3,793333,15),(3,793338,15),
          (9,793343,0),(6,793347,15),(2,793352,0),(7,793356,15),(.5,793762,0)),
    PROPHECY:((0,793759,0),(0,793371,0),(2,793750,0),(2,793891,0),(.5,793841,0)),
    ANSWER:((4,793569,15),(6,793576,15),(4,793581,0),(0,793861,0),
            (11,793589,15),(2,793585,0),(5,793699,0),(0,793705,0)),
}
MOVES = {ARRIVAL:{794014:{5:90018}}, EXPLAIN:{790893:{5:90014},790912:{5:90014}},
         DEBRIEF:{792030:{15:90006},791885:{15:90006}}}


def checkpoint(stage, step):
    if WARNING <= step < DEBRIEF:
        step = FOLLOW
    if step in (FLOWER, PROPHECY):
        obj = stage['flower']
        return dict(x=obj['position'][0], y=obj['position'][1], layer=obj['layer'])
    return stage['areas'][GATES[step]]


class ChangshengArrival(WaveDialogue, CollectingDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (FIGHT,))
        self.objects = {FLOWER:StoryObject(**self.stage['flower'])}
        self.personal = HOME if dungeon.c.role['career']==12 else VISITOR
        self.battle_dialogue = False
        self.escort = None
        points = dungeon.c.npcs.points
        points['5']['story_steps'] = range(WARNING+1)
        points['15']['story_steps'] = range(DEBRIEF,DONE)
        points['6']['story_steps'] = (ARRIVAL,EXPLAIN)
        points['7']['story_steps'] = (WARNING,)
        points['16']['story_steps'] = (TREE,)
        points['17']['story_steps'] = (FLOWER,PROPHECY)
        points['18']['story_steps'] = (ANSWER,)
        if self.step in (EXPLAIN,FOLLOW,WARNING):
            self.place(5,{EXPLAIN:90018,FOLLOW:90014,WARNING:90004}[self.step])
        if TREE <= self.step < DONE:
            self.place(15,90006)

    def place(self, slot, track):
        x,y,z,layer,*_ = self.stage['tracks'][str(track)][-1]
        self.d.c.npcs.points[str(slot)].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def hint(self):
        step = FIGHT if self.active_wave(self.step) is not None else self.step
        if step not in NAMES:
            return []
        p = checkpoint(self.stage,step)
        msg = f"【长生之景】{NAMES[step]}（{round(p['x']/100)}，{round(p['y']/100)}）。"
        return [build_system_chat(msg,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        return [*self.sync_wave_panel(None,[0]*32),self.cue(793985),self.cue(793990),*self.hint()]

    def collection_finished(self,step):
        return self.begin_lines(self.personal[PROPHECY],{})

    def follow(self):
        d = self.d
        if self.escort is None:
            track = SceneTracks(d,{'5':self.stage['tracks']['90004']})
            self.escort = track,d.clock()
            return [self.cue(770886),*track.poll(0)]
        track,start = self.escort
        elapsed = d.clock()-start
        packets = track.poll(elapsed)
        sample = d._sample()
        if (elapsed>=track.times['5'][-1] and sample is not None
                and within(self.stage['areas'][GATES[FOLLOW]],sample[0])):
            self.advance()
            packets.append(self.cue(770894))
        return packets

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'changsheng-arrival:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return self.cancel()
        phase = self.active_wave(step)
        packets = [*self.sync_wave_panel(None,[0]*32),*self.combat_packets(phase)]
        if phase is not None:
            if not self.battle_dialogue and d.dungeon_units:
                self.battle_dialogue = True
                enemy = next(iter(d.dungeon_units))
                packets.append(self.cue(789729,enemy))
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            return [*packets,*self.sync_wave_panel(None,[0]*32),*self.hint()]
        if step==FOLLOW:
            return [*packets,*self.follow()]
        if step==FLOWER:
            return [*packets,*self.collect()]
        if step in GATES:
            sample = d._sample()
            if sample is None or not within(self.stage['areas'][GATES[step]],sample[0]):
                return packets
        lines = LINES.get(step) or self.personal[step]
        return [*packets,*self.begin_lines(lines,MOVES.get(step,{}))]

    def leave(self):
        return [*CollectingDialogue.leave(self),self.cue(699289)]

