"""开封《前尘过往》，原事件16408。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


OPENING, SCOUT, FIRST = range(3)
CAPTAIN = FIRST + (1 << 24) - 1
AUDIENCE, PAINTING, DONE = range(CAPTAIN+1,CAPTAIN+4)

LINES = {
    OPENING: ((1,110,0),(8.1,120,419),(7,130,0),(7.1,142,419),(8,150,0),(7,133,0),(8,156,0),(.5,77,0)),
    SCOUT: ((5.3,216,423),(8,228,0),(5.8,233,423),(2,798,0),(.5,458,0)),
    AUDIENCE: ((1.5,242,0),(8,261,0),(8.9,267,457),(8,273,0)),
    PAINTING: ((10.1,279,457),(3,285,0),(0,291,0)),
}
MOVES = {SCOUT:{233:{423:90001}}, AUDIENCE:{242:{457:90015}}}


class KaifengPainting(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon,spec,(FIRST,CAPTAIN))
        points = dungeon.c.npcs.points
        points['419']['story_steps'] = (OPENING,)
        points['457']['story_steps'] = (AUDIENCE,PAINTING)
        points['423']['story_min_progress'] = SCOUT
        points['423']['story_before_progress'] = CAPTAIN
        for slot,path,step in (('423','90001',FIRST),('457','90015',PAINTING)):
            if self.step >= step:
                x,y,z,layer,*_ = self.stage['tracks'][path][-1]
                points[slot].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def start(self):
        counts = [0] * 32
        counts[10] = int(self.step >= FIRST)
        mark = self.defeat_mask(FIRST)
        for index,enemy in enumerate(self.waves[FIRST]):
            if mark & (1 << index):
                counts[enemy['template_id']-20112052] += 1
        counts[3] = self.defeat_mask(CAPTAIN).bit_count()
        section = 1 if self.step < FIRST else 2 if self.step < CAPTAIN else 3 if self.step < AUDIENCE else 4 if self.step == AUDIENCE else 5
        return self.sync_wave_panel(section,counts)

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'kaifeng-painting:{d.instance}'.encode())
        packets = [*self.start(), *combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        phase = self.active_wave(self.step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return packets
        if self.next_line:
            deadline = self.next_line
            due = self.play_due()
            if due is not None:
                return [*packets, *due]
            self.next_line = deadline
            self.advance()
            self.next_line = 0
            return [*packets, *self.start()]
        if self.step == SCOUT:
            region = self.stage['scout']
            sample = d._sample()
            if not sample or sample[0][3] != region['layer'] or not contains_row(region,sample[0][:3]):
                return packets
        if self.step == AUDIENCE:
            world = d.c.npcs
            actor = world.points['457']['actor']
            if world.talking != actor or not world.interaction_point(actor):
                return packets
        return [*packets, *self.begin_lines(LINES[self.step],MOVES.get(self.step,{}))]

    def leave(self):
        return [self.cue(93), self.d._camp(())]
