"""五毒《巫月圣坛》18102 的守坛、疗伤与五仙灭地教学。"""
import copy
from math import radians

from identity_fishing_regions import contains_row
from native_dungeon_packets import build_unit_powers
from native_wudu_mechanics import XP
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


ENTER, CHALLENGE, AMBUSH = range(3)
ASCEND = AMBUSH + (1 << 10) - 1
GUARDS = ASCEND + 1
DUEL = GUARDS + (1 << 4) - 1
RECOVER, LESSON, TRAINING = range(DUEL+1,DUEL+4)
VICTORY = TRAINING + (1 << 14) - 1
DONE = VICTORY + 1
WAVES = ((AMBUSH,ASCEND),(GUARDS,DUEL),(DUEL,RECOVER),(TRAINING,VICTORY))
SLOTS = ((3,4,3,3,3,4,3,3,3,3),(6,)*4,(7,),(14,)*4+(13,)*8+(15,)*2)

# 私有 AreaCfg 300004／300005。
AREAS = {
    ENTER:dict(shape='AREA_SHAPE_CIRCLE',x=360438,y=172358,radius=600),
    ASCEND:dict(shape='AREA_SHAPE_CIRCLE',x=361397,y=175032,radius=600),
}

# Common_130484125 的镜头和演出回调，气泡时长取自原 ChatTable。
CHALLENGE_LINES = ((6,13548,65),(0,25007,60),(10,13563,60),(13,13567,0),
                   (6,13571,60),(0,25044,60),(2,13575,0))
RECOVERY_START = ((0,13871,0),(1.8,426,0),(1.8,24981,60))
RECOVERY_LINES = ((4,24915,60),(1,25049,60),(0,24976,0),(2,13901,59),
                  (1.8,24984,59),(5,13484,0),(3,13490,59),(0,24991,0),
                  (4,13537,60),(2,25014,58),(1.8,25052,0),(3,13974,60),
                  (3,13980,58),(0,24934,60),(10,13984,60),(4,13988,58),
                  (4,13992,59),(2,13996,58),(5,14003,60),(2,14007,59),(3,14011,0))


class WuyueAltar(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[5]['stages'][str(spec.quest)]
        self.waves = {start:battle_rows(rows) for (start,_),rows in zip(WAVES,stage['combat_waves'],strict=True)}
        self.paths = stage['tracks']
        self.wave = SceneWave(dungeon,radians(254))
        self.ready_wave = None
        self.panel = None
        self.track = None
        self.arrived = self.step>RECOVER
        points = dungeon.c.npcs.points
        points['60']['story_steps'] = (CHALLENGE,RECOVER)
        points['65']['story_steps'] = (CHALLENGE,LESSON)
        points['44']['story_steps'] = (LESSON,)
        for slot,route in self.paths.items():
            points[slot]['story_min_progress'] = RECOVER
            if self.arrived:
                x,y,_,layer,*_ = route[-1]
                points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        return [*self.sync_panel(),self.cue(13320)]

    def sync_panel(self):
        step = self.step
        counts = [0]*32
        counts[1] = int(step>=CHALLENGE)
        counts[4] = int(step>=GUARDS)
        counts[10] = int(step>=LESSON)
        for (start,end),slots in zip(WAVES,SLOTS,strict=True):
            mask = max(0,min(step,end)-start)
            for i,slot in enumerate(slots):
                counts[slot-1] += bool(mask & (1<<i))
        section = 1+sum(step>=boundary for boundary in (AMBUSH,ASCEND,GUARDS,DUEL,RECOVER,TRAINING))
        if (section,counts)==self.panel:
            return []
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        self.panel = section,counts
        return packets

    def wave_at(self,step):
        return next((start for start,end in WAVES if start<=step<end),None)

    def training(self):
        return self.ready_wave==TRAINING and TRAINING<=self.step<VICTORY

    def defeated(self,row,slot,root):
        step = row['bits']
        start = self.wave_at(step)
        if row['quest']!=self.spec.quest or start is None:
            raise ValueError('巫月圣坛战斗与当前阶段不符')
        if start==TRAINING and root!=XP:
            raise ValueError('请用五仙灭地击败蜃月楼杀手')
        mark = next(1<<i for i,r in enumerate(self.waves[start]) if r['boss_id']==slot)
        mask = step-start
        if mask & mark:
            raise ValueError('巫月圣坛战斗目标已击败')
        row['bits'] = start+(mask|mark)

    def refill(self):
        d = self.d
        current,maximum = d.store.state.powers[4]
        if current>=500 or d.c.active[0].entry_skills.pending:
            return []
        proposed = copy.deepcopy(d.store.state)
        proposed.powers[4] = (500,maximum)
        d._commit(proposed)
        d.effect.powers[4] = (500,maximum)
        return [build_unit_powers(d.mall.actor,powers={4:(500,maximum)})]

    def recover(self):
        d = self.d
        proposed = copy.deepcopy(d.store.state)
        cap = proposed.powers[0][1]
        proposed.powers[0] = cap,cap
        proposed.story_opening['bits'] = LESSON
        d._commit(proposed)
        d.effect.powers[0] = cap,cap
        return [build_unit_powers(d.mall.actor,hp=(cap,cap))]

    def lines_for(self,step):
        gender = self.d.c.profile['_role_gender']
        if step==CHALLENGE:
            return CHALLENGE_LINES
        if step==RECOVER:
            intro = ((6,24941,60),(5,24944,60),(5,186951,60))[gender]
            return (*RECOVERY_START,intro,*RECOVERY_LINES)
        if step==LESSON:
            elder = (24949,24952,186954)[gender]
            teach = (24956,24959,186957)[gender]
            return ((2,14017,59),(2,elder,58),(4,teach,59),(1.8,25032,58),
                    (2,24962,58),(2,2670,0),(5,13776,59),(.5,25034,0),(10,13784,65))
        return ((13,13850,59),(5,13856,0))

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'wudu-wuyue:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        step = self.step
        active = self.wave_at(step)
        if self.ready_wave is not None:
            if step==VICTORY and d.c.active[0].entry_skills.pending:
                return packets
            for actor,node in d.dungeon_units.items():
                if node['visible'] and (active!=self.ready_wave or node['hp'][0]<=0):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            if active!=self.ready_wave:
                d.dungeon_units.clear()
                self.ready_wave = None
        if active is not None:
            if self.ready_wave is None and (sample := d._sample()):
                rows = [r for i,r in enumerate(self.waves[active]) if not (step-active)&(1<<i)]
                born = self.wave.spawn(rows,sample[1][2])
                if born:
                    self.ready_wave = active
                    if active==DUEL:
                        next(iter(d.dungeon_units.values()))['target_is_boss'] = True
                    packets.extend(born)
            if active==TRAINING:
                packets.extend(self.refill())
            return packets

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            if step==RECOVER:
                packets.extend(self.recover())
            else:
                self.advance()
            self.next_line = 0
            if step==LESSON:
                packets.extend((d.c.active[0].learn_packet,*self.refill()))
            return [*packets,*self.sync_panel()]

        if step in AREAS:
            sample = d._sample()
            if sample and sample[0][3]==0 and contains_row(AREAS[step],sample[0][:3]):
                self.advance()
                packets.extend(self.sync_panel())
            return packets
        if step==RECOVER and not self.arrived:
            if self.track is None:
                self.track = SceneTracks(d,self.paths)
                self.track_started = d.clock()
                packets.append(self.cue(13880))
            elapsed = d.clock()-self.track_started
            packets.extend(self.track.poll(elapsed))
            self.arrived = all(elapsed>=times[-1] for times in self.track.times.values())
            return packets
        world = d.c.npcs
        cues = self.lines_for(step)
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in cues])]

    def leave(self):
        return [self.cue(2099)]
