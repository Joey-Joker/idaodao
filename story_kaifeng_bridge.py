"""开封朱仙桥《小径遇刺》，原事件16400。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


OPEN, FIRST = range(2)
SECOND = FIRST + (1 << 8) - 1
CHASE = SECOND + (1 << 10) - 1
BOSS, CLEAR, DONE = range(CHASE + 1,CHASE + 4)
WAVES = (FIRST,SECOND,BOSS)
COUNTS = {20112046:0,20112047:1,20112049:2,20112050:3,20112032:4}


def reentry(stage,step):
    if step>=BOSS:
        return stage['route'][-1][:4]
    if step>=CHASE:
        return stage['route'][-3][:4]
    if step>=SECOND:
        return stage['route'][5][:4]
    point = stage['scene_npcs']['npcs'][1]
    loc = point['position']
    return loc['x'],loc['y'],loc['z'],point['layer']


class FrostHallAmbush(SceneDialogue):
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
        self.spawn_wave = SceneWave(dungeon,0)
        self.track = SceneTracks(dungeon,{'310':self.stage['route']})
        self.start_chase = None
        self.panel = None
        points = dungeon.c.npcs.points
        points['310']['story_before_progress'] = BOSS
        points['312']['story_before_progress'] = FIRST

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1 << len(rows))-1),None)

    def start(self):
        step = self.step
        section = 1 if step<SECOND else 2 if step<CHASE else 3
        counts = [0]*32
        for start,rows in self.waves.items():
            mask = min(max(0,step-start),(1 << len(rows))-1)
            for i,row in enumerate(rows):
                if mask & (1 << i):
                    counts[COUNTS[row['template_id']]] += 1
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
        step = row['bits']
        if row['quest']!=self.spec.quest or self.active_wave(step)!=start or (step-start)&mark:
            raise ValueError('朱仙桥击败记录与当前剧情波次不符')
        row['bits'] += mark

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return [*self.start(),*d.c.instances._leave(f'kaifeng-frost-hall:{d.instance}'.encode())]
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
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.start()]
        if (start := self.active_wave(step)) is not None:
            rows = self.waves[start]
            if not d.dungeon_units and sample and sample[0][3]==rows[0]['position']['layer']:
                remaining = [row for i,row in enumerate(rows) if not (step-start)&(1 << i)]
                packets.extend(self.spawn_wave.spawn(remaining,sample[1][2]))
            return packets
        if step==CLEAR:
            self.advance()
            return [*packets,*self.start()]
        world = d.c.npcs
        boss = world.points['310']['actor']
        if step==OPEN:
            lieutenant = world.points['312']['actor']
            area = self.stage['opening_area']
            if (sample and sample[0][3]==area['layer'] and contains_row(area,sample[0][:3])
                    and {boss,lieutenant} <= world.visible):
                packets.extend(self.dialogue([(1.8,[self.cue(393)]),(3.3,[self.cue(121,boss)]),
                    (.5,[self.cue(130,lieutenant)]),(5,[self.cue(418)]),(.5,[self.cue(77)])]))
            return packets
        if self.start_chase is None:
            self.start_chase = d.clock()
        elapsed = d.clock()-self.start_chase
        packets.extend(self.track.poll(elapsed))
        x,y,z,layer,*_,radius = self.stage['route'][-1]
        if (sample and sample[0][3]==layer and elapsed>=self.track.times['310'][-1] and boss in world.visible
                and contains_row(dict(shape='AREA_SHAPE_CIRCLE',x=x,y=y,z=z,radius=radius),sample[0][:3])):
            packets.extend(self.dialogue([(4.8,[self.cue(329,boss)])]))
        return packets

    def leave(self):
        return [self.cue(93),self.d._camp(())]

