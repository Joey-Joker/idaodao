"""九华《窃窃语声》，原事件12109。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


OBSERVE, LISTEN, RUSH, BATTLE = range(4)
DEPART = BATTLE + (1 << 11) - 1
DONE = DEPART + 1
HUT_DIALOGUE = (
    (2,871,0),(4,881,468),(4,958,469),(4,962,468),(4,966,469),(4,970,468),
    (4,974,469),(1,1089,469),(5.842,978,0),(0,982,0),(0,988,0),
)


class YanlaiHut(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.area = stage['areas']['300081']
        self.rows = battle_rows(stage['battle_rows'])
        self.marks = {}
        for index,row in enumerate(self.rows):
            slot = row['boss_id']
            row['heading'] = radians(stage['enemy_directions'][str(slot)])
            self.marks[slot] = 1 << index
        self.wave = SceneWave(dungeon,0)
        self.routes = SceneTracks(dungeon,stage['routes'])
        self.panel = self.started = None
        for slot,point in dungeon.c.npcs.points.items():
            if slot in self.routes.routes:
                point['story_steps'] = (OBSERVE,LISTEN,RUSH) if slot=='469' else (RUSH,)
            elif slot=='468':
                point['story_steps'] = (OBSERVE,LISTEN,RUSH)

    def sync_panel(self):
        step = self.step
        section = 1 if step<BATTLE else 2
        mask = max(0,min(step-BATTLE,DEPART-BATTLE))
        counts = [0]*32
        counts[10],counts[11],counts[12] = int(bool(mask&1)),int(bool(mask&2)),(mask>>2).bit_count()
        state = section,counts
        if self.panel==state:
            return []
        previous,self.panel = self.panel,state
        packets = self._panel_packets(section,previous[0] if previous else None,counts)
        if section==2 and (previous is None or previous[0]!=2):
            packets.append(self.d._camp(self.rows))
        return packets

    def start(self):
        packets = self.sync_panel()
        if self.step==OBSERVE:
            packets.append(self.cue(859))
        return packets

    def defeated(self,row,slot):
        mark = self.marks[slot]
        step = row['bits']
        if row['quest']!=self.spec.quest or not BATTLE<=step<DEPART or (step-BATTLE)&mark:
            raise ValueError('燕来镇外小屋击败记录与当前目标不符')
        row['bits'] += mark

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step==DONE:
            return d.c.instances._leave(f'yanlai-hut:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0]<=0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        if BATTLE<=step<DEPART:
            if not d.dungeon_units and (sample := d._sample()):
                mask = step-BATTLE
                rows = [row for row in self.rows if not mask&self.marks[row['boss_id']]]
                packets.extend(self.wave.spawn(rows,sample[1][2]))
            return packets
        if step==OBSERVE:
            sample = d._sample()
            if sample and sample[0][3]==self.area['layer'] and contains_row(self.area,sample[0][:3]):
                self.advance()
            return packets
        if step==RUSH:
            if self.started is None:
                self.started = d.clock()
            elapsed = d.clock()-self.started
            packets.extend(self.routes.poll(elapsed))
            if elapsed>=max(t[-1] for t in self.routes.times.values()):
                self.advance()
            return packets
        if self.lines or self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return packets
        if step==DEPART:
            return [*packets,*self.dialogue([(3,[self.cue(527)])])]
        world = d.c.npcs
        if any(world.points[slot]['actor'] not in world.visible for slot in ('468','469')):
            return packets
        return [*packets,*self.dialogue([(delay,[self.cue(cue,world.points[str(slot)]['actor'] if slot else 0)])
                                        for delay,cue,slot in HUT_DIALOGUE])]

    def leave(self):
        return [self.cue(1316),self.d._camp(())]
