"""东越《藏珍阁内》，原事件16008。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


INTRO, FIRST = range(2)
GUARDS = FIRST + (1<<7) - 1
ROOF_APPROACH = GUARDS + (1<<10) - 1
ROOF_CALL, ROOF_FOLLOW, ROOF_WAIT, EAVESDROP, DESCENT, COURT_GATE, CONFRONT, ZHONG_LEAVES, DUEL = range(
    ROOF_APPROACH+1,ROOF_APPROACH+10)
ZHONG_RETURNS = DUEL + (1<<9) - 1
HOSTAGE, DONE = range(ZHONG_RETURNS+1,ZHONG_RETURNS+3)

BATTLES = (FIRST,GUARDS,DUEL)
PATHS = {
    ROOF_APPROACH: ('1968','90384'), ROOF_FOLLOW: ('1968','90324'), DESCENT: ('1968','90383'),
    ZHONG_LEAVES: ('2364','90327'), ZHONG_RETURNS: ('2364','90325'),
}
LINES = {
    INTRO: ((0,954,0),(0,2198,0),(5.487,2223,2347),(0,4610,0),(2,3970,0),
            (1.489,3974,2347),(2,3980,0),(2.975,3984,2347),(2.765,5142,1973),
            (1.5,5148,0),(3,5158,0)),
    ROOF_CALL: ((1.703,8524,1968),(0,8536,0),(1.6,8542,0),(1.901,8548,1968),
                (0,8558,0),(1.5,8564,0)),
    EAVESDROP: ((0,7326,0),(0,4829,0),(0,4847,0),(4.49,3574,2364),(.951,4148,1963),
                (3,8676,0),(3.7,8682,0),(2.282,8679,1968),(3,8688,0),(1.5,8701,0)),
    CONFRONT: ((0,9036,0),(3,8966,0),(0,4610,0),(5.322,8971,2364),(3.4,8974,0),
               (7.762,8977,2364),(1,8980,0),(.614,3715,1968),(2,8752,0),
               (3.781,4018,1968),(2.188,5251,2364),(7.707,4030,1968),(5.99,4022,2364),
               (8.346,8755,2364),(4.249,8758,1968),(7.463,8762,2364),
               (5.869,8765,2364),(2,8768,1968),(1.5,9002,0)),
    HOSTAGE: ((0,8870,0),(4.817,8877,2364),(2.651,8881,2364),(1,8884,0),(4.142,8887,2364),
              (3.836,8890,2546),(2.614,8893,2364),(3,8896,0),(6.624,8899,2546),(3,8902,0),
              (12.308,8905,2364),(3,8908,0),(7.406,8911,2364),(3,8914,0),(1.503,8917,2546),(1.5,8922,0)),
}


class TreasurePavilion(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.areas = stage['areas']
        self.waves = dict(zip(BATTLES,map(battle_rows,stage['combat_waves']),strict=True))
        self.marks = {}
        for start,rows in self.waves.items():
            for index,row in enumerate(rows):
                slot = row['boss_id']
                row['heading'] = radians(stage['enemy_directions'][str(slot)])
                self.marks[slot] = start,1<<index
        self.wave = SceneWave(dungeon,0)
        self.paths = stage['tracks']
        self.tracks = {step:SceneTracks(dungeon,{slot:self.paths[path]}) for step,(slot,path) in PATHS.items()}
        self.panel = self.started = None
        points = dungeon.c.npcs.points
        for slot in ('1973','2347'):
            points[slot]['story_steps'] = (INTRO,)
        points['1968']['story_steps'] = range(ROOF_APPROACH,DUEL)
        points['1963']['story_steps'] = range(EAVESDROP,DUEL)
        points['2364']['story_steps'] = (*range(EAVESDROP,DUEL),ZHONG_RETURNS,HOSTAGE)
        points['2546']['story_steps'] = (HOSTAGE,)
        step = self.step
        if step<=ROOF_APPROACH:
            self.place('1968','90384',0)
        elif ROOF_CALL<=step<=ROOF_FOLLOW:
            self.place('1968','90384',-1)
        elif ROOF_WAIT<=step<=DESCENT:
            self.place('1968','90324',-1)
        elif COURT_GATE<=step<DUEL:
            self.place('1968','90383',-1)
        if step==ZHONG_LEAVES:
            self.place('2364','90327',0)
        elif step==ZHONG_RETURNS:
            self.place('2364','90325',0)
        elif step==HOSTAGE:
            self.place('2364','90325',-1)

    def place(self,slot,path,index):
        x,y,z,layer,*_ = self.paths[path][index]
        world = self.d.c.npcs
        point=world.points[slot]
        point.update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))
        if slot in world.height_details:
            height=world.height_details[slot]
            height.update(physical_z=z,wire_z=round(z/height['z_factor']))
            world.heights[slot] = height['wire_z']

    def start(self):
        step=self.step
        packets=self.sync_panel()
        if step!=INTRO:
            packets.extend(self.cue(i) for i in (9029,9033))
        if step in (ROOF_FOLLOW,ROOF_WAIT):
            packets.append(self.cue(8558 if step==ROOF_FOLLOW else 8578))
        return packets

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1<<len(rows))-1),None)

    def sync_panel(self):
        step=self.step
        if step<GUARDS:section=1
        elif step<ROOF_APPROACH:section=2
        elif step<EAVESDROP:section=3
        elif step<=EAVESDROP:section=5
        elif step<ZHONG_RETURNS:section=4
        else:section=6
        first,guards,duel = [max(0,min(step-start,(1<<len(rows))-1)) for start,rows in self.waves.items()]
        counts=[0]*32
        counts[1:5]=first.bit_count(),guards.bit_count(),int(bool(duel&1)),(duel>>1).bit_count()
        counts[6]=int(step>=EAVESDROP)
        active=self.active_wave(step)
        current=section,counts,active
        if self.panel==current:
            return []
        previous=self.panel
        self.panel=current
        packets=self._panel_packets(section,previous[0] if previous else None,counts)
        if active!=(previous[2] if previous else None):
            packets.append(self.d._camp(self.waves[active] if active is not None else ()))
        return packets

    def defeated(self,row,slot):
        start,mark=self.marks[slot]
        step=row['bits']
        if row['quest']!=self.spec.quest or self.active_wave(step)!=start or (step-start)&mark:
            raise ValueError('藏珍阁击败与当前战斗目标不符')
        row['bits']+=mark

    def inside(self,*areas):
        sample=self.d._sample()
        if sample:
            position=sample[0]
            return any(position[3]==a['layer'] and contains_row(a,position[:3])
                       for a in (self.areas[key] for key in areas))
        return False

    def poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:
            return []
        step=self.step
        if step==DONE:
            return d.c.instances._leave(f'treasure-pavilion:{d.instance}'.encode())
        packets=[*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0]<=0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        active=self.active_wave(step)
        if active is not None:
            if not d.dungeon_units and (sample:=d._sample()):
                rows=[row for row in self.waves[active] if not (step-active)&self.marks[row['boss_id']][1]]
                born=self.wave.spawn(rows,sample[1][2])
                for node in d.dungeon_units.values():
                    node['target_is_boss']=node['row']['boss_id'] in (1973,1963)
                packets.extend(born)
            return packets

        if step in (ROOF_WAIT,COURT_GATE):
            if self.inside('300877' if step==ROOF_WAIT else '300880'):
                self.advance()
                packets.extend(self.sync_panel())
            return packets

        world=d.c.npcs
        if step in self.tracks:
            track=self.tracks[step]
            slot,path=PATHS[step]
            if self.started is None:
                if world.points[slot]['actor'] not in world.visible:
                    return packets
                self.place(slot,path,0)
                self.started=d.clock()
                if step==ROOF_FOLLOW:
                    packets.extend(self.cue(i) for i in (4679,8572))
            elapsed=d.clock()-self.started
            packets.extend(track.poll(elapsed))
            if elapsed>=track.times[slot][-1]:
                if step==ROOF_FOLLOW:
                    packets.extend(self.cue(i) for i in (4682,8578))
                self.advance()
                self.started=None
                packets.extend(self.sync_panel())
            return packets

        if self.lines or self.next_line:
            due=self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line=0
            if self.step==ZHONG_LEAVES:
                self.place('2364','90327',0)
            return [*packets,*self.sync_panel()]
        if step==INTRO and not self.inside('300193','300194'):
            return packets
        lines=LINES[step]
        actors={slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(seconds,[self.cue(cue,actors.get(slot,0))])
                                        for seconds,cue,slot in lines])]

    def leave(self):
        packets=[self.cue(i) for i in (2089,4610,4679,4682)]
        if self.active_wave(self.step) is not None:
            packets.append(self.d._camp(()))
        return packets
