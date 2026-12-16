"""徐海白鹿野护送，原剧情事件16104。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


MEET, FOLLOW, FOOTPATH, FIRST_CALL, SWORDSMEN = range(5)
FIRST_CLEAR = SWORDSMEN + (1 << 16) - 1
CROSS, BRAWLERS = FIRST_CLEAR + 1, FIRST_CLEAR + 2
APPROACH = BRAWLERS + (1 << 16) - 1
CHALLENGE, CAPTAIN = APPROACH + 1, APPROACH + 2
RESCUE = CAPTAIN + (1 << 17) - 1
FAREWELL, DONE = RESCUE + 1, RESCUE + 2
WAVES = (SWORDSMEN,BRAWLERS,CAPTAIN)
TRACKS = {FOLLOW:(697,90148),CROSS:(697,90149),APPROACH:(702,90152),RESCUE:(702,90151)}
SPEECH = {
    MEET: ((1.8,1981,0),(1,1997,0),(3,162,0),(.5,168,697),(.5,174,0)),
    FIRST_CALL: ((6,194,0),(6,200,0),(2,206,0)),
    FIRST_CLEAR: ((5,1965,0),),
    CHALLENGE: ((1.8,1950,0),(4.7,1990,698),(4.7,1994,699),(2.1,355,702),
                (6.8,351,699),(.5,1953,0)),
    FAREWELL: ((3,1375,0),(.6,1381,702),(3,1389,0),(17.2,1399,698),
               (3,1405,0),(2.2,1411,698),(5,1417,0),(.5,1423,702),(3,1429,698)),
}


def reentry(stage,step):
    routes = stage['routes']
    if step>=CAPTAIN:
        return routes['90152'][-1][:4]
    if step>=APPROACH:
        return routes['90152'][0][:4]
    if step>=BRAWLERS:
        return routes['90149'][-1][:4]
    if step>=SWORDSMEN:
        return routes['90149'][0][:4]
    gate = stage['areas']['300926']
    return tuple(gate[key] for key in ('x','y','z','layer'))


class BailuEscort(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        self.stage = SHARED_STAGES[str(spec.quest)]
        self.waves = dict(zip(WAVES,map(battle_rows,self.stage['battle_waves']),strict=True))
        self.marks = {}
        for start,rows in self.waves.items():
            for index,row in enumerate(rows):
                slot = row['boss_id']
                self.marks[slot] = start,1 << index
                row['heading'] = radians(self.stage['enemy_directions'][str(slot)])
        self.wave = SceneWave(dungeon,0)
        self.tracks = {phase:SceneTracks(dungeon,{str(slot):self.stage['routes'][str(route)]})
                       for phase,(slot,route) in TRACKS.items()}
        self.panel = None
        self.started = None
        p = dungeon.c.npcs.points
        p['697']['story_before_progress'] = APPROACH
        p['702']['story_min_progress'] = APPROACH
        p['698']['story_min_progress'] = APPROACH
        p['699']['story_steps'] = (CHALLENGE,)
        phase = (RESCUE if self.step>=FAREWELL else APPROACH if self.step>=CHALLENGE else
                 CROSS if self.step>=BRAWLERS else FOLLOW if self.step>=FIRST_CALL else None)
        if phase is not None:
            slot,route = TRACKS[phase]
            x,y,z,layer,*_ = self.stage['routes'][str(route)][-1]
            p[str(slot)].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1 << len(rows))-1),None)

    def start(self):
        step = self.step
        section = 1 + sum(step>=start for start in WAVES)
        counts = [min(max(0,step-start),(1<<len(rows))-1).bit_count() for start,rows in self.waves.items()]
        counts.extend([0]*7+[int(step>=FOOTPATH)]+[0]*21)
        active = self.active_wave(step)
        state = section,counts,active
        if state==self.panel:
            return []
        previous,self.panel = self.panel,state
        packets = self._panel_packets(section,previous[0] if previous else None,counts)
        if active != (previous[2] if previous else None):
            packets.append(self.d._camp(self.waves[active] if active is not None else ()))
        return packets

    def defeated(self,row,slot):
        start,mark = self.marks[slot]
        if row['quest']!=self.spec.quest or self.active_wave(row['bits'])!=start or (row['bits']-start)&mark:
            raise ValueError('白鹿野击败记录与当前护送目标不符')
        row['bits'] += mark

    def speak(self,step):
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            self.next_line = 0
            return self.start()
        world = self.d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in SPEECH[step] if slot}
        if set(actors.values()) <= world.visible:
            return self.dialogue([(delay,[self.cue(cue,actors.get(slot,0))])
                                  for delay,cue,slot in SPEECH[step]])
        return []

    @staticmethod
    def near(sample,point):
        x,y,z,layer,*_,radius = point
        return sample and sample[0][3]==layer and contains_row(
            dict(shape='AREA_SHAPE_CIRCLE',x=x,y=y,z=z,radius=radius),sample[0][:3])

    def walk(self,step,sample):
        phase = FOLLOW if step==FOOTPATH else step
        slot,route = TRACKS[phase]
        track = self.tracks[phase]
        if self.started is None:
            self.started = self.d.clock()
        elapsed = self.d.clock()-self.started
        packets = track.poll(elapsed)
        gate = self.stage['areas']['300926']
        if step==FOLLOW:
            arrived = sample and sample[0][3]==gate['layer'] and contains_row(gate,sample[0][:3])
        else:
            arrived = (elapsed>=track.times[str(slot)][-1] and
                       self.near(sample,self.stage['routes'][str(route)][-1]))
            if phase==FOLLOW:
                corner = self.stage['areas']['300934']
                arrived = arrived and contains_row(corner,sample[0][:3])
        if arrived:
            self.advance()
            if step!=FOLLOW:
                self.started = None
        return packets

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return [*self.start(),*d.c.instances._leave(f'xuhai-bailu:{d.instance}'.encode())]
        packets = [*self.start(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0]<=0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        step = self.step
        sample = d._sample()
        if step in TRACKS or step==FOOTPATH:
            packets.extend(self.walk(step,sample))
        elif (start := self.active_wave(step)) is not None:
            if not d.dungeon_units and sample and sample[0][3]==0:
                remaining = [row for i,row in enumerate(self.waves[start]) if not (step-start)&(1 << i)]
                packets.extend(self.wave.spawn(remaining,sample[1][2]))
        elif step!=MEET or self.next_line or self.near(sample,self.stage['routes']['90148'][0]):
            packets.extend(self.speak(step))
        return packets

    def leave(self):
        return [self.cue(1953),self.d._camp(())]

