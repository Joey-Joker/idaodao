"""徐海《暂等消息》所需的原见闻14053。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


LISTEN, FOLLOW, GATE_TALK, GUARDS = range(4)
COURTYARD = GUARDS + (1 << 17) - 1
YUQI_CALL, YUQI, DU_BO_CALL, DU_BO, FAREWELL, DONE = range(COURTYARD + 1,COURTYARD + 7)
WAVES = (GUARDS,YUQI,DU_BO)
SPEECHES = {
    LISTEN: ((3,69,0),(13,80,345),(5,4879,345),(3,92,0),(12,116,345),(5,128,0),(0.5,46,0)),
    GATE_TALK: ((8,158,345),(1.8,183,0),(3,192,370),(7,197,0),(6,203,370),(5,218,377),(0.5,296,0)),
    YUQI_CALL: ((4,318,0),(0.2,2801,0),(1.8,401,0),(4,409,390),(4,421,346),
                (3,441,347),(2,446,346),(0.5,462,0)),
    DU_BO_CALL: ((0.2,2806,0),(4,564,395),(1.8,1989,0),(5,569,346),(0.5,592,0)),
    FAREWELL: ((0.2,2812,0),(11,2033,396),(5,704,0),(8,722,396),(1.8,738,0),(2,756,394),
               (3,770,0),(8,766,396),(12,776,394),(6,782,0),(13,790,394),(5,4887,394),
               (7,802,396),(3,808,394),(3,814,392),(5,820,394),(3,826,392),(5,832,0),
               (10,837,396),(0.5,1956,0)),
}


class DuManor(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.areas = stage['areas']
        self.waves = dict(zip(WAVES,map(battle_rows,stage['battle_waves']),strict=True))
        self.marks = {}
        for start,rows in self.waves.items():
            for index,row in enumerate(rows):
                self.marks[row['boss_id']] = start,1 << index
                row['heading'] = radians(stage['enemy_directions'][str(row['boss_id'])])
        self.wave = SceneWave(dungeon,0)
        self.tracks = {phase:SceneTracks(dungeon,{slot:stage['routes'][slot]})
                       for phase,slot in ((FOLLOW,'345'),(GATE_TALK,'377'),(YUQI_CALL,'390'))}
        self.started = None
        self.panel = None
        points = dungeon.c.npcs.points
        points['345']['story_steps'] = range(GATE_TALK + 1)
        for slot in ('370','377'):
            points[slot]['story_steps'] = (GATE_TALK,)
        for slot in ('346','347','390'):
            points[slot]['story_steps'] = (YUQI_CALL,DU_BO_CALL) if slot=='346' else (YUQI_CALL,)
        points['395']['story_steps'] = (DU_BO_CALL,)
        for slot in ('392','393','394','396'):
            points[slot]['story_steps'] = (FAREWELL,)
        if self.step >= GATE_TALK:
            x,y,z,layer,*_ = stage['routes']['345'][-1]
            points['345'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def active_wave(self, step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1 << len(rows))-1),None)

    def start(self):
        step = self.step
        section = 1 + sum(step>=start for start in (FOLLOW,GUARDS,COURTYARD,DU_BO_CALL))
        guards = min(max(0,step-GUARDS),(1<<17)-1).bit_count()
        counts = [int(step>=FOLLOW),int(step>=GATE_TALK),guards,0,int(step>YUQI),int(step>DU_BO),*([0]*26)]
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
        if row['quest']!=self.spec.quest or self.active_wave(step)!=start or (step-start)&mark:
            raise ValueError('杜府击败记录与当前见闻目标不符')
        row['bits'] += mark

    def act_out(self, step):
        d = self.d
        world = d.c.npcs
        track = self.tracks.get(step)
        if self.started is None:
            actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in SPEECHES[step] if slot}
            if not set(actors.values()) <= world.visible:
                return []
            if step==LISTEN and (world.talking != actors[345] or not world.interaction_point(actors[345])):
                return []
            self.started = d.clock()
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

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return [*self.start(),*d.c.instances._leave(f'xuhai-du-manor:{d.instance}'.encode())]
        packets = [*self.start(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0]<=0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        step = self.step
        sample = d._sample()
        if step==FOLLOW:
            if self.started is None:
                self.started = d.clock()
            elapsed = d.clock()-self.started
            track = self.tracks[FOLLOW]
            packets.extend(track.poll(elapsed))
            if elapsed >= track.times['345'][-1] and self.inside(sample,'300014'):
                self.advance()
                self.started = None
        elif step==COURTYARD:
            if self.inside(sample,'300015') or self.inside(sample,'300016'):
                self.advance()
        elif (start := self.active_wave(step)) is not None:
            if not d.dungeon_units and sample and sample[0][3]==0:
                remaining = [row for i,row in enumerate(self.waves[start]) if not (step-start)&(1 << i)]
                packets.extend(self.wave.spawn(remaining,sample[1][2]))
        else:
            packets.extend(self.act_out(step))
        return packets

    def inside(self, sample, area):
        gate = self.areas[area]
        return sample and sample[0][3]==gate['layer'] and contains_row(gate,sample[0][:3])

    def leave(self):
        return [self.cue(46),self.d._camp(())]
