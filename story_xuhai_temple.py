"""徐海《天龙古刹》，原事件16100。"""
import copy
from math import radians

from identity_fishing_regions import contains_row
from native_dungeon_packets import build_unit_dead, build_unit_powers
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


APPROACH, GREETING, FIRST = range(3)
SECOND = FIRST + (1 << 12) - 1
THIRD = SECOND + (1 << 12) - 1
ELDER_WARNING = THIRD + (1 << 14) - 1
ELDERS = ELDER_WARNING + 1
TOWER = ELDERS + (1 << 6) - 1
DEPART, DONE = TOWER + 1,TOWER + 2
WAVES = (FIRST,SECOND,THIRD,ELDERS)
COUNTER = {20109200:1,20109201:2,20109202:3,20109203:4,20109204:5,20109205:6,20109207:9}
SPEECHES = {
    GREETING: ((1.8,8672,0),(2.5,7669,124),(4,9098,118),(0.5,7679,118),
               (2,7687,0),(4,7693,124),(1,9051,0),(0.5,7707,0)),
    ELDER_WARNING: ((1.8,8132,0),(4,9135,705),(4,9117,816),(0.5,7707,0)),
    TOWER: ((4,9144,816),(4,8853,816),(3,8221,0),(7.3,7935,704),(0.9,7945,816),
            (9.8,7951,704),(1.3,7957,816),(15,7963,704),(1.1,7969,816),
            (7,7975,704),(3,7985,816),(1,9127,0),(0.5,8001,0)),
}


class TianlongTemple(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.hall = stage['hall']
        self.waves = dict(zip(WAVES,map(battle_rows,stage['battle_waves']),strict=True))
        self.marks = {}
        for start,rows in self.waves.items():
            for index,row in enumerate(rows):
                slot = row['boss_id']
                self.marks[slot] = start,1 << index
                row['heading'] = radians(stage['enemy_directions'][str(slot)])
        self.wave = SceneWave(dungeon,0)
        routes = stage['routes']
        self.tracks = {
            GREETING: SceneTracks(dungeon,{slot:path for slot,path in routes.items() if slot not in ('816','704')}),
            ELDERS: SceneTracks(dungeon,{'816':routes['816']}),
            DEPART: SceneTracks(dungeon,{'704':routes['704']}),
        }
        self.started = None
        self.sweep_at = None
        self.panel = None
        points = dungeon.c.npcs.points
        points['118']['story_steps'] = range(ELDER_WARNING)
        points['124']['story_steps'] = (GREETING,)
        points['705']['story_steps'] = (ELDER_WARNING,)
        points['816']['story_steps'] = range(ELDER_WARNING,DONE)
        points['704']['story_steps'] = (TOWER,DEPART)
        for slot in self.tracks[GREETING].routes:
            points[slot]['story_steps'] = (GREETING,)
        if self.step >= TOWER:
            x,y,z,layer,*_ = routes['816'][-1]
            points['816'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def active_wave(self, step):
        return next((start for start,rows in self.waves.items() if start <= step < start+(1 << len(rows))-1),None)

    def start(self):
        step = self.step
        section = 1 + sum(step>=start for start in (FIRST,SECOND,THIRD,ELDER_WARNING,TOWER))
        counts = [0]*32
        counts[10] = int(step >= GREETING)
        counts[6] = int(step >= DEPART)
        for start,rows in self.waves.items():
            mask = min(max(0,step-start),(1 << len(rows))-1)
            for idx,row in enumerate(rows):
                counts[COUNTER[row['template_id']]-1] += (mask>>idx)&1
        active = self.active_wave(step)
        state = section,counts,active
        if self.panel == state:
            return []
        previous,self.panel = self.panel,state
        packets = self._panel_packets(section,previous[0] if previous else None,counts)
        if active != (previous[2] if previous else None):
            packets.append(self.d._camp(self.waves[active] if active is not None else ()))
        return packets

    def defeated(self, row, slot):
        start,mark = self.marks[slot]
        step = row['bits']
        if row['quest'] != self.spec.quest or self.active_wave(step) != start or (step-start)&mark:
            raise ValueError('天龙古刹的死亡记录与当前来敌不符')
        row['bits'] += mark

    def act_out(self, step):
        d = self.d
        world = d.c.npcs
        track = self.tracks.get(step)
        if self.started is None:
            actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in SPEECHES.get(step,()) if slot}
            if not set(actors.values()) <= world.visible:
                return []
            self.started = d.clock()
            if step in SPEECHES:
                return self.dialogue([(delay,[self.cue(code,actors.get(slot,0))])
                                      for delay,code,slot in SPEECHES[step]])
        elapsed = d.clock()-self.started
        packets = track.poll(elapsed) if track else []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
        if track and elapsed < max(points[-1] for points in track.times.values()):
            return packets
        self.advance()
        self.next_line = 0
        self.started = None
        return [*packets,*self.start()]

    def sweep(self):
        d = self.d
        track = self.tracks[ELDERS]
        guide = d.c.npcs.points['816']['actor']
        if self.sweep_at is None:
            if guide not in d.c.npcs.visible:
                return []
            self.sweep_at = d.clock()
        elapsed = d.clock()-self.sweep_at
        packets = track.poll(elapsed)
        if elapsed < track.times['816'][-1]:
            return packets
        from native_dungeon_units import stage_hits
        nodes = list(d.dungeon_units.values())
        draft = copy.deepcopy(d.store.state)
        stage_hits(d,draft,[dict(target=node['actor'],damage_plan=dict(
            expected_hp=node['hp'],new_hp=(0,node['hp'][1]),killed=True)) for node in nodes],d.rng)
        d._commit(draft)
        for node in nodes:
            node['hp'] = 0,node['hp'][1]
            packets.extend((build_unit_powers(node['actor'],hp=node['hp']),
                            build_unit_dead(node['actor'],timestamp=int(d.store.wall_clock()))))
        return packets

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return [*self.start(),*d.c.instances._leave(f'tianlong-temple:{d.instance}'.encode())]
        packets = [*self.start(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        step = self.step
        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0] <= 0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        sample = d._sample()
        if step == APPROACH:
            if sample and sample[0][3] == self.hall['layer'] and contains_row(self.hall,sample[0][:3]):
                self.advance()
        elif (start := self.active_wave(step)) is not None:
            if not d.dungeon_units and sample and sample[0][3] == self.hall['layer']:
                remaining = [row for i,row in enumerate(self.waves[start]) if not (step-start)&(1 << i)]
                packets.extend(self.wave.spawn(remaining,sample[1][2]))
            elif start == ELDERS and d.dungeon_units:
                packets.extend(self.sweep())
        else:
            packets.extend(self.act_out(step))
        return packets

    def leave(self):
        return [self.cue(6647),self.d._camp(())]
