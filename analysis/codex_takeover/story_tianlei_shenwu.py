"""天泪《身无长物》，原事件 18581。"""
import entity_protocol as wire
from story_tianlei_dream import FlowerDream, at_dream_landing, change_view, within


TALK, INCENSE, WAIT, SEEK, LISTEN, FLOWERS = range(6)
RESUME = FLOWERS + (1 << 5) - 1
ASK, WAKE, DONE = range(RESUME + 1, RESUME + 4)
AREAS = {INCENSE:'room', SEEK:'question', RESUME:'resume'}
SHOW_FLOWER = (673521,673523,673525,673527,673541)
HIDE_FLOWER = (673549,673558,673567,673576,673585)
LINES = {
    TALK:((3,672349,0),(2,672355,2),(2,672359,0),(7,672362,2)),
    INCENSE:((0,0,0),),
    WAIT:((4,673980,0),),
    SEEK:((5,673382,0),),
    LISTEN:((1,673388,0),(1,673394,0),(1,673398,0),(2,673402,5),(4,673405,0),
            (2,673408,4),(1,673414,0),(8,673411,0),(10,673420,3),(3,673424,0),
            (8,673427,3),(3,673431,0),(12,673434,3),(9,673438,0),(7,673441,3),
            (3,673445,0),(1,673448,0)),
    RESUME:((0,0,0),),
    ASK:((2,673217,3),(9,673223,0),(7,673226,3),(4,673230,0),(11,673233,3),
         (9,673237,0),(2,673240,3),(4,673244,0),(2,673247,3),(9,673251,3),
         (6,673255,0),(4,673258,3),(1,673262,0)),
    WAKE:((2,673284,2),(2,673288,0),(2,673291,2),(2,673295,0),(2,673298,2),
          (2,673302,0),(9,673305,2),(5,673309,0)),
}
MOVES = {SEEK:{673382:{3:90005}},LISTEN:{673388:{3:90003},673414:{3:90007},673448:{3:90002}},
         ASK:{673217:{3:90004}}}


def checkpoint(stage,step):
    if FLOWERS <= step < WAKE:
        return stage['resume']
    return stage['dream_landing'] if SEEK <= step < FLOWERS else stage['room']


class TianleiShenwu(FlowerDream):
    flower_start = FLOWERS
    show_flower = SHOW_FLOWER
    hide_flower = HIDE_FLOWER

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        points = dungeon.c.npcs.points
        points['2']['story_steps'] = TALK,INCENSE,WAIT,WAKE
        points['3']['story_steps'] = range(SEEK,WAKE)
        points['4']['story_steps'] = points['5']['story_steps'] = (LISTEN,)
        if LISTEN <= self.step < WAKE:
            path = '90002' if self.step >= FLOWERS else '90005'
            x,y,z,layer,*_ = self.stage['tracks'][path][-1]
            points['3'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        step = self.step
        counts = [0]*32
        for slot,following in ((2,INCENSE),(3,WAIT),(4,SEEK),(5,LISTEN),(6,FLOWERS),(8,ASK),(9,WAKE),(10,DONE)):
            counts[slot-1] = int(step >= following)
        counts[6] = min(max(0,step-FLOWERS),31).bit_count()
        section = sum(step >= marker for marker in (TALK,INCENSE,WAIT,SEEK,LISTEN,FLOWERS,ASK,WAKE))
        return self.sync_wave_panel(section,counts)

    def start(self):
        step = self.step
        packets = [*self.panel_packets(),self.cue(651430)]
        if SEEK <= step < WAKE:
            packets.extend((self.cue(673478),self.cue(673490),self.cue(673492)))
            if FLOWERS <= step < RESUME:
                packets.extend(self.flower_packets(True))
        else:
            packets.append(wire.build_enter(self.incense))
            if step >= WAKE:
                packets.extend((self.cue(673274),self.cue(673278)))
            else:
                packets.append(self.cue(672902))
        return packets

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'tianlei-shenwu:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if step in (SEEK,WAKE) and at_dream_landing(d,self.stage) != (step == SEEK):
            fade = self.cue(673475 if step == SEEK else 673265)
            depart = [wire.build_leave(self.incense.actor)] if step == SEEK else []
            return change_view(d,checkpoint(self.stage,step),fade,depart)
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            if self.step in (SEEK,WAKE):
                return []
            packets = self.panel_packets()
            if self.step == FLOWERS:
                packets.extend(self.flower_packets(True))
            return packets
        if FLOWERS <= step < RESUME:
            return self.gather()
        if step in AREAS:
            sample = d._sample()
            if sample is None or not within(self.stage[AREAS[step]],sample[0]):
                return []
        return self.begin_lines(LINES[step],MOVES.get(step,{}))

    def leave(self):
        step = self.step
        packets = [self.cue(673414)] if step == LISTEN else []
        packets.append(self.cue(673204))
        if not at_dream_landing(self.d,self.stage):
            packets.append(wire.build_leave(self.incense.actor))
        if FLOWERS <= step < RESUME:
            packets.extend(self.flower_packets(False))
        return packets
