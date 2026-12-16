"""杭州《天绝禅院》，原事件18012。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


FOLLOW_ROUTE, FOLLOW, AMBUSH_TALK, AMBUSH_DROP, AMBUSH = range(5)
GUARD_TALK = AMBUSH + (1 << 8) - 1
CHASE_ROUTE, CHASE, COURT_DROP, COURT = range(GUARD_TALK + 1, GUARD_TALK + 5)
FAREWELL = COURT + (1 << 8) - 1
DONE = FAREWELL + 1
GUARD = '10156'
LINES = {
    AMBUSH_TALK: ((3,104,False),),
    GUARD_TALK: ((5,109,True),),
    FAREWELL: ((7,176,False),),
}


class TianjueCourt(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.areas = stage['areas']
        paths = stage['tracks']
        self.waves = dict(zip((AMBUSH,COURT),map(battle_rows,stage['combat_waves']),strict=True))
        self.marks = {}
        for start,rows in self.waves.items():
            for index,row in enumerate(rows):
                slot = row['boss_id']
                row['heading'] = radians(stage['enemy_directions'][str(slot)])
                if row['template_id']==10107022:
                    attrs = row['original_definition']['attributes']
                    row['original_definition']['attributes'] = dict(attrs,dwGang='9')
                self.marks[slot] = start,1 << index
        self.wave = SceneWave(dungeon,0)
        self.tracks = {
            FOLLOW_ROUTE: SceneTracks(dungeon,{GUARD:paths['90207']}),
            CHASE_ROUTE: SceneTracks(dungeon,{GUARD:paths['90208']}),
            AMBUSH_DROP: SceneTracks(dungeon,{str(i):paths[str(90209+i-10162)] for i in range(10162,10166)}),
            COURT_DROP: SceneTracks(dungeon,{str(i):paths[str(90209+i-10162)] for i in range(10166,10174)}),
        }
        self.panel = self.started = None
        points = dungeon.c.npcs.points
        points['10157']['story_steps'] = (FOLLOW_ROUTE,FOLLOW)
        points[GUARD]['story_steps'] = range(CHASE+1)
        for slot in range(10158,10162):
            points[str(slot)]['story_steps'] = range(FOLLOW,AMBUSH)
        for phase in (AMBUSH_DROP,COURT_DROP):
            for point in self.tracks[phase].routes:
                points[point]['story_steps'] = (phase,)
        x,y,z,layer,*_ = paths['90207'][-1]
        self.follow = dict(shape='AREA_SHAPE_CIRCLE',x=x,y=y,z=z,layer=layer,radius=1500)
        if self.step >= FOLLOW:
            route = paths['90208'] if self.step>=CHASE else paths['90207']
            x,y,z,layer,*_ = route[-1]
            points[GUARD].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1 << len(rows))-1),None)

    def start(self):
        step = self.step
        section = 4 if step<=FOLLOW else 1 if step<GUARD_TALK else 2 if step<=CHASE else 3
        counts = [0]*32
        first = max(0,min(step-AMBUSH,255))
        counts[4],counts[5] = (first&15).bit_count(),(first>>4).bit_count()
        counts[2] = int(step>FOLLOW if section==4 else step>CHASE)
        counts[3] = max(0,min(step-COURT,255)).bit_count()
        active = self.active_wave(step)
        current = section,counts,active
        if self.panel == current:
            return []
        previous,self.panel = self.panel,current
        packets = self._panel_packets(section,previous[0] if previous else None,counts)
        if active != (previous[2] if previous else None):
            packets.append(self.d._camp(self.waves[active] if active is not None else ()))
        return packets

    def defeated(self,row,slot):
        start,mark = self.marks[slot]
        step = row['bits']
        if row['quest']!=self.spec.quest or self.active_wave(step)!=start or (step-start)&mark:
            raise ValueError('天绝禅院击败与当前战斗目标不符')
        row['bits'] += mark

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step==DONE:
            return d.c.instances._leave(f'tianjue-court:{d.instance}'.encode())
        packets = [*self.start(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0]<=0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]

        active = self.active_wave(step)
        if active is not None:
            if not d.dungeon_units and (sample := d._sample()):
                mask = step-active
                rows = [row for index,row in enumerate(self.waves[active]) if not mask&(1 << index)]
                packets.extend(self.wave.spawn(rows,sample[1][2]))
            return packets

        if step in self.tracks:
            track = self.tracks[step]
            if self.started is None:
                if step==FOLLOW_ROUTE:
                    sample = d._sample()
                    gate = self.areas['300120']
                    if not sample or sample[0][3]!=gate['layer'] or not contains_row(gate,sample[0][:3]):
                        return packets
                self.started = d.clock()
                if step==CHASE_ROUTE:
                    packets.append(self.cue(226))
            elapsed = d.clock()-self.started
            packets.extend(track.poll(elapsed))
            if elapsed>=max(times[-1] for times in track.times.values()):
                self.advance()
                self.started = None
            return packets

        if step in (FOLLOW,CHASE):
            gate = self.follow if step==FOLLOW else self.areas['300123']
            sample = d._sample()
            if sample and sample[0][3]==gate['layer'] and contains_row(gate,sample[0][:3]):
                if step==CHASE:
                    packets.append(self.cue(236))
                self.advance()
            return packets

        if self.lines or self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return packets
        actor = d.c.npcs.points[GUARD]['actor']
        return [*packets,*self.dialogue([(delay,[self.cue(cue,actor if spoken else 0)])
                                        for delay,cue,spoken in LINES[step]])]

    def leave(self):
        return [self.d._camp(())]


def reentry(step,stage):
    if step < CHASE:
        x,y,_,layer,*_ = stage['tracks']['90207'][-1]
        return x,y,layer
    area = stage['areas']['300123']
    return area['x'],area['y'],area['layer']
