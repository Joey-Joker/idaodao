"""天泪《玉暖如初》区域触发、幻境花影和原事件 18580。"""
import entity_protocol as wire
from story_tianlei_dream import FlowerDream, at_dream_landing, change_view, within


OPEN, CONFIRM, ASK, INCENSE, WAIT, SEEK, MEMORY, PROBE, FLOWERS = range(9)
RESUME = FLOWERS + (1 << 5) - 1
JADE, WAKE, DONE = range(RESUME + 1, RESUME + 4)
AREAS = {CONFIRM:'confirm', INCENSE:'room', SEEK:'question', RESUME:'resume'}
SHOW_FLOWER = (673585,673587,673589,673591,673593)
HIDE_FLOWER = (673605,673614,673623,673631,673639)
LINES = {
    OPEN:((6,672349,0),(9,672905,0)),
    CONFIRM:((0,0,0),),
    ASK:((3,673739,2),(9,673745,0),(3,673748,2),(8,673752,0),(2,673755,2),(1,673822,0)),
    INCENSE:((0,0,0),),
    WAIT:((4,0,0),),
    SEEK:((1,673420,3),),
    MEMORY:((10,0,0),(1,673508,0),(1,671224,0),(10,673767,0),
            (1,673522,0),(10,673771,0),(6,673788,0),(1,671109,0)),
    PROBE:((6,673540,0),(6,673802,3),(5,673548,0),(7,673551,3),(2,673796,0),(6,673799,3),
           (4,673555,0),(10,673558,3),(7,673562,0),(2,673565,3),(2,673776,0),(15,673779,3),
           (1,673448,0)),
    RESUME:((0,0,0),),
    JADE:((4,673649,0),(2,673652,3),(9,673656,0),(8,673659,3),(3,673663,0),
          (4,673666,3),(21,673670,3),(6,673677,0),(10,673680,3),(1,673262,0)),
    WAKE:((2,673684,12),(3,673688,0),(6,673691,12),(4,673695,0),(5,673309,0)),
}
MOVES = {
    ASK:{673755:{2:90010}},
    SEEK:{673420:{3:90002}},
    MEMORY:{673508:{3:90003},671224:{4:90004},673522:{5:90005},671109:{3:90011}},
    PROBE:{673448:{3:90006}},
    JADE:{673649:{3:90007},673663:{3:90012},673670:{3:90013}},
}


def checkpoint(stage,step):
    if FLOWERS <= step <= JADE:
        return stage['resume']
    return stage['dream_landing'] if SEEK <= step < FLOWERS else stage['room']


class TianleiYunuan(FlowerDream):
    flower_start = FLOWERS
    show_flower = SHOW_FLOWER
    hide_flower = HIDE_FLOWER

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        points = dungeon.c.npcs.points
        points['2']['story_steps'] = OPEN,CONFIRM,ASK
        points['12']['story_steps'] = INCENSE,WAIT,WAKE
        points['3']['story_steps'] = range(SEEK,WAKE)
        for slot in ('4','5'):
            points[slot]['story_steps'] = (MEMORY,)
        if MEMORY <= self.step < WAKE:
            path = '90006' if self.step >= FLOWERS else '90002'
            x,y,z,layer,*_ = self.stage['tracks'][path][-1]
            points['3'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        step = self.step
        counts = [0]*32
        for slot,following in ((2,CONFIRM),(3,ASK),(4,INCENSE),(5,WAIT),(6,SEEK),(7,MEMORY),
                               (8,FLOWERS),(10,JADE),(11,WAKE),(12,DONE)):
            counts[slot-1] = int(step >= following)
        counts[8] = min(max(0,step-FLOWERS),31).bit_count()
        section = sum(step >= entry for entry in (OPEN,CONFIRM,ASK,INCENSE,WAIT,SEEK,PROBE,FLOWERS,JADE,WAKE))
        return self.sync_wave_panel(section,counts)

    def start(self):
        step = self.step
        packets = [*self.panel_packets(),self.cue(651430)]
        if SEEK <= step < WAKE:
            packets.extend((self.cue(673479),self.cue(673490),self.cue(673492)))
            if FLOWERS <= step < RESUME:
                packets.extend(self.flower_packets(True))
        else:
            packets.extend((wire.build_enter(self.incense),self.cue(673274 if step >= WAKE else 672902)))
            if step >= WAKE:
                packets.append(self.cue(673490))
        return packets

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'tianlei-yunuan:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if step in (SEEK,WAKE) and at_dream_landing(d,self.stage) != (step == SEEK):
            fade = self.cue(673477 if step == SEEK else 673265)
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
            area = self.stage[AREAS[step]]
            sample = d._sample()
            if not sample or not within(area,sample[0]):
                return []
        return self.begin_lines(LINES[step],MOVES.get(step,{}))

    def leave(self):
        step = self.step
        packets = [self.cue(671109),self.cue(673204)]
        if step < SEEK or step >= WAKE:
            packets.append(wire.build_leave(self.incense.actor))
        if FLOWERS <= step < RESUME:
            packets.extend(self.flower_packets(False))
        return packets
