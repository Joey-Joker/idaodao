"""幽夜城《步步为营》，原事件 18589。"""
from copy import deepcopy
from math import dist

from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks, WaveDialogue
from story_tianlei_dream import within


ENTER, FIGHT = range(2)
FORWARD = FIGHT + (1 << 2) - 1
THINK, FOLLOW, LAMP, CLUES = range(FORWARD + 1, FORWARD + 5)
FORK, WATCH, BYPASS, SAFE, RESCUED, DONE = range(CLUES + 6, CLUES + 12)
CLUE_AREAS = (300012,300029,300008,300009,300007,300031)
CLUE_LINES = (692018,686829,686844,686855,686866,690364)
GATES = dict(zip(range(CLUES,FORK),CLUE_AREAS,strict=True))
GATES.update({ENTER:300038,FORWARD:300016,FOLLOW:300028,WATCH:300036})
LINES = {
    ENTER:((3,658350,3),),
    FORWARD:((3,658353,3),(3,658342,0),(7,658340,0)),
    THINK:((3,658347,16),(6,658357,0),(6,658360,16),(3,658363,0),(5,658368,0)),
    FOLLOW:((3,686793,0),(4,686798,0),(5,690325,0)),
    FORK:((1,690362,0),(0,690091,14),(3,690089,14),(.5,690369,0),
          (4,690097,0),(0,690102,14),(3,690100,14)),
    WATCH:((0,690376,14),(3,690374,14),(3,687040,0),(.5,687048,0),(5,690115,0)),
    SAFE:((1,690142,0),(0,690134,15),(4,690132,15),(5,690435,0),(3,690248,0)),
    RESCUED:((1,690312,0),(0,690295,15),(3,690293,15),(5,690467,0),(3,690471,0)),
}
MOVES = {THINK:{658360:{16:90005}},CLUES+4:{686866:{14:90003}},FORK:{690100:{14:90002}}}
PANEL = ((21,FIGHT),(4,THINK),(5,FOLLOW),(6,LAMP),(7,CLUES),
         *((8+i,CLUES+i+1) for i in range(6)),(15,BYPASS),(16,DONE))
SECTIONS = (FIGHT,FORWARD,THINK,FOLLOW,LAMP,*range(CLUES,FORK),FORK,BYPASS)


def checkpoint(stage,step):
    if step < FIGHT:
        slot = 300039
    elif step < FORWARD:
        slot = 300038
    elif step < FOLLOW:
        slot = 300016
    elif step <= CLUES:
        slot = 300028
    elif step <= FORK:
        slot = CLUE_AREAS[step-CLUES-1]
    else:
        slot = 300036 if step < SAFE else 300037
    return stage['areas'][str(slot)]


class YouyeMaze(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(FIGHT,))
        self.objects = {LAMP:StoryObject(**self.stage['lamp'])}
        self.patrols = {}
        self.patrol_at = None
        self.wrong_turn = False
        points = dungeon.c.npcs.points
        points['3']['story_steps'] = range(THINK)
        points['16']['story_steps'] = (THINK,)
        for i in range(7):
            points[str(7+i)]['story_steps'] = (FOLLOW,LAMP) if not i else (CLUES+i-1,)
        points['14']['story_steps'] = range(CLUES+4,BYPASS+1)
        points['15']['story_steps'] = range(BYPASS,DONE+1)
        for slot,path in (('2','90006'),('17','90004')):
            points[slot]['story_steps'] = WATCH,BYPASS
            route = self.stage['tracks'][path]
            self.patrols[slot] = SceneTracks(dungeon,{slot:route+route[:1]})
        x,y,z,layer,*_ = self.stage['tracks']['90005'][0]
        points['16'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))
        if self.step > CLUES+4:
            path = '90003' if self.step <= FORK else '90002'
            x,y,z,layer,*_ = self.stage['tracks'][path][-1]
            points['14'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        step = self.step
        counts = [0]*32
        for slot,mark in PANEL:
            counts[slot-1] = int(step>=mark)
        counts[1] = self.defeat_mask(FIGHT).bit_count()
        section = 20 if step==ENTER else sum(step>=mark for mark in SECTIONS)
        return self.sync_wave_panel(section,counts)

    def start(self):
        return [*self.panel_packets(),self.cue(691932)]

    def collection_finished(self,step):
        return self.panel_packets()

    def bypass(self,sample):
        d = self.d
        now = d.clock()
        if self.patrol_at is None:
            self.patrol_at = now
        packets = []
        for slot,track in self.patrols.items():
            packets.extend(track.poll((now-self.patrol_at) % track.times[slot][-1]))
        if sample is None:
            return packets
        x,y,_,layer = sample
        dog = d.c.npcs.points['2']
        threshold = self.stage['alert_range']
        if layer==dog['layer'] and dist((x,y),(dog['x'],dog['y']))<=threshold:
            next_step = RESCUED
        elif within(self.stage['areas']['300037'],sample):
            next_step = SAFE
        else:
            return packets
        state = deepcopy(d.store.state)
        state.story_opening['bits'] = next_step
        d.store._commit(state)
        return [*packets,*self.panel_packets()]

    def poll(self,combat):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'youye-maze:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return [*packets,*self.cancel()]
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return packets
        if step == LAMP:
            return [*packets,*self.collect()]
        position = d._sample()
        sample = position[0] if position else None
        if step == BYPASS:
            return [*packets,*self.bypass(sample)]
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            if step == SAFE:
                state = deepcopy(d.store.state)
                state.story_opening['bits'] = DONE
                state.travel['instance']['phase'] = 'complete'
                d.store._commit(state)
                self.next_line = 0
            else:
                self.advance()
            return [*packets,*self.panel_packets()]
        if step in GATES and (sample is None or not within(self.stage['areas'][str(GATES[step])],sample)):
            wrong = CLUES <= step < FORK and sample is not None and any(
                within(area,sample) for area in self.stage['wrong_turns'])
            if wrong and not self.wrong_turn:
                packets.append(self.cue(686897))
            self.wrong_turn = wrong
            return packets
        if CLUES <= step < FORK:
            i = step-CLUES
            lines = ((0,686915+3*i,0),(5,CLUE_LINES[i],0))
        else:
            lines = LINES[step]
        return [*packets,*self.begin_lines(lines,MOVES.get(step,{}))]

    def leave(self):
        return [*CollectingDialogue.leave(self),self.cue(691935),self.d._camp(())]
