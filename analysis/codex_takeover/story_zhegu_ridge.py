"""九华《刺探情报》，原事件12112。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


OBSERVE, LISTEN, APPROACH, BATTLE = range(4)
DEPART = BATTLE + (1 << 22) - 1
DONE = DEPART + 1
DIALOGUE = (
    (0,877,0),(2.411,677,498),(2,1044,497),(5.01,1052,498),(2,1060,497),
    (2,1068,498),(0,1864,0),(0.638,1082,497),(0,1982,497),(4,1090,0),
    (1,1142,498),(0,1094,0),(.5,1150,0),
)


class ZheguRidge(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.observe = stage['areas']['300096']
        self.battlefield = stage['areas']['300716']
        self.rows = battle_rows(stage['battle_rows'])
        self.walk = SceneTracks(dungeon,stage['routes'])
        x,y,_,layer,*_ = stage['routes']['498'][-1]
        self.rows[0]['position'] = dict(x=x,y=y,layer=layer)
        self.marks = {row['boss_id']:1 << index for index,row in enumerate(self.rows)}
        for row in self.rows:
            row['heading'] = radians(stage['enemy_directions'][str(row['boss_id'])])
        self.wave = SceneWave(dungeon,0)
        self.panel = self.walk_started = None
        for slot in ('497','498'):
            dungeon.c.npcs.points[slot]['story_steps'] = (OBSERVE,LISTEN)

    def sync_panel(self):
        step = self.step
        section = 1 if step < APPROACH else 2
        mask = max(0,min(step-BATTLE,DEPART-BATTLE))
        counts = [0]*32
        counts[10] = mask & 1
        counts[11] = ((mask >> 1) & ((1 << 9)-1)).bit_count()
        counts[12] = (mask >> 10).bit_count()
        state = section,counts
        if self.panel == state:
            return []
        previous,self.panel = self.panel,state
        packets = self._panel_packets(section,previous[0] if previous else None,counts)
        if section == 2 and (previous is None or previous[0] != 2):
            packets.append(self.d._camp(self.rows))
        return packets

    def start(self):
        packets = self.sync_panel()
        if self.step == OBSERVE:
            packets.append(self.cue(873))
        return packets

    def defeated(self,row,slot):
        mark = self.marks[slot]
        step = row['bits']
        if row['quest'] != self.spec.quest or not BATTLE <= step < DEPART or (step-BATTLE) & mark:
            raise ValueError('鹧鸪岭击败记录与当前目标不符')
        row['bits'] += mark

    def near(self,area,sample):
        return sample and sample[0][3] == area['layer'] and contains_row(area,sample[0][:3])

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == DONE:
            return d.c.instances._leave(f'zhegu-ridge:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0] <= 0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        if step == OBSERVE and self.near(self.observe,d._sample()):
            self.advance()
        elif step == APPROACH and self.near(self.battlefield,d._sample()):
            self.advance()
        elif BATTLE <= step < DEPART and not d.dungeon_units and (sample := d._sample()):
            rows = [row for row in self.rows if not (step-BATTLE) & self.marks[row['boss_id']]]
            packets.extend(self.wave.spawn(rows,sample[1][2]))
        elif step == LISTEN:
            actors = {slot:d.c.npcs.points[str(slot)]['actor'] for slot in (497,498)}
            if self.walk_started is None:
                if not set(actors.values()) <= d.c.npcs.visible:
                    return packets
                self.walk_started = d.clock()
                return [*packets,*self.dialogue([(delay,[self.cue(code,actors.get(slot,0))])
                                                for delay,code,slot in DIALOGUE])]
            elapsed = d.clock()-self.walk_started
            packets.extend(self.walk.poll(elapsed))
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            if elapsed >= self.walk.times['498'][-1]:
                self.advance()
                self.next_line = 0
        elif step == DEPART:
            if not self.next_line:
                return [*packets,*self.dialogue([(3,[self.cue(271)])])]
            if self.play_due() is None:
                self.advance()
                self.next_line = 0
        return packets

    def leave(self):
        return [self.cue(1587),self.d._camp(())]
