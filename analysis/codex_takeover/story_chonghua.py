"""天香《重华乱舞》18021 的药田、追击和杀意教学。"""
import copy
from math import radians

from identity_fishing_regions import contains_row
from native_dungeon_packets import build_unit_powers
from npc_protocol import build_npc_leave
from native_tianxiang_mechanics import XP
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


FARM = 1
SEARCH = FARM + (1 << 16) - 1
APPROACH, QUESTION, RONIN = range(SEARCH+1,SEARCH+4)
FOLLOW = RONIN + (1 << 5) - 1
ASSASSINS = FOLLOW + 1
FURTHER = ASSASSINS + (1 << 8) - 1
REAR = FURTHER + 1
CROSS = REAR + (1 << 5) - 1
LESSON, DEADLY = CROSS+1,CROSS+2
VICTORY = DEADLY + (1 << 10) - 1
CLUE, READ, FAREWELL, DONE = range(VICTORY+1,VICTORY+5)
WAVES = ((FARM,SEARCH),(RONIN,FOLLOW),(ASSASSINS,FURTHER),(REAR,CROSS),(DEADLY,VICTORY))
WAVE_SLOTS = (2,4,6,8,12)
WAVE_SECTIONS = (1,3,5,7,9)

# AreaCfg 186486117 的会面、对岸及尸体旁触发区。
AREAS = {
    APPROACH:dict(shape='AREA_SHAPE_CIRCLE',x=125941,y=84395,radius=1200),
    CROSS:dict(shape='AREA_SHAPE_CIRCLE',x=126108,y=102010,radius=300),
    CLUE:dict(shape='AREA_SHAPE_CIRCLE',x=130787,y=97903,radius=300),
}
# 两项跟随的面板目的地与原路径终点相符，服务端触发半径未保留。
FOLLOW_PATHS = {FOLLOW:90421,FURTHER:90430,CROSS:90436,CLUE:90458}
FOLLOW_RADIUS = 600
RETURN_POINT = (134425,87571)

# Common_24024036，使用原气泡和脚本字幕时长。
LINES = {
    0:((3,40,0),),
    SEARCH:((3,206,0),(2,148,0),(0,221,0)),
    QUESTION:((0,82,0),(0,1754,0),(3.294,226,2432),(2,234,2436),
              (3.277,244,2432),(2,251,0),(1,257,2436),(1,265,2437),(0,1774,0)),
    LESSON:((2,479,0),(4.186,2646,2432),(2,2654,2432),(3,682,2432),
            (2,2670,0),(5,2674,0)),
    VICTORY:((5,747,2432),(2,754,2432),(0,794,0)),
    READ:((0,782,0),(0,1793,0),(6,2465,2432),(4.595,2473,2432),
          (2,2481,0),(9.16,2487,2432),(2,2495,2432),(2,2503,2432),(0,2515,0)),
}


class ChonghuaStory(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[7]['stages'][str(spec.quest)]
        self.waves = {start:battle_rows(points) for (start,_),points in zip(WAVES,stage['combat_waves'])}
        self.paths = stage['guide_paths']
        self.combat = SceneWave(dungeon,radians(269))
        self.wave_ready = None
        self.panel = None
        self.track_step = None
        world = dungeon.c.npcs
        for slot in range(2435,2440):
            world.points[str(slot)]['story_steps'] = (QUESTION,)
        for slot in range(2453,2463):
            world.points[str(slot)]['story_steps'] = (LESSON,)
        for slot in (2473,2474):
            world.points[str(slot)]['story_min_progress'] = READ
        previous = [route for step,route in FOLLOW_PATHS.items() if step<self.step]
        if previous:
            x,y,*_ = self.paths[str(previous[-1])][-1]
            world.points['2432'].update(x=x,y=y)

    def start(self):
        return self.sync_panel()

    def sync_panel(self):
        step = self.step
        counts = [0]*32
        section = 1
        for (start,end),slot,page in zip(WAVES,WAVE_SLOTS,WAVE_SECTIONS):
            counts[slot-1] = max(0,min(step,end)-start).bit_count()
            if step>=start:
                section=page+int(step>=end)
        for slot,required in ((3,QUESTION),(5,ASSASSINS),(7,REAR),(9,LESSON),(13,READ)):
            counts[slot-1] = int(step>=required)
        if (section,counts)==self.panel:
            return []
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        self.panel = section,counts
        return packets

    def wave_at(self,step):
        return next((start for start,end in WAVES if start<=step<end),None)

    def training(self):
        return self.wave_ready==DEADLY and DEADLY<=self.step<VICTORY

    def defeated(self,row,slot,root):
        step = row['bits']
        wave = self.wave_at(step)
        if row['quest']!=self.spec.quest or wave is None:
            raise ValueError('重华乱舞战斗与当前阶段不符')
        if wave==DEADLY and root!=XP:
            raise ValueError('请用重华乱舞击败东瀛死士')
        mark = next(1<<i for i,p in enumerate(self.waves[wave]) if p['boss_id']==slot)
        if (step-wave)&mark:
            raise ValueError('重华乱舞目标已击败')
        row['bits'] = wave+((step-wave)|mark)

    def refill(self):
        d = self.d
        current,maximum = d.store.state.powers[4]
        if current>=500 or d.c.active[0].entry_skills.pending:
            return []
        state = copy.deepcopy(d.store.state)
        state.powers[4] = (500,maximum)
        d._commit(state)
        d.effect.powers[4] = (500,maximum)
        return [build_unit_powers(d.mall.actor,powers={4:(500,maximum)})]

    def walk(self,step,assignments):
        now = self.d.clock()
        if self.track_step!=step:
            self.tracks = SceneTracks(self.d,{str(i):self.paths[str(p)] for i,p in assignments.items()})
            self.track_step,self.track_started = step,now
        elapsed = now-self.track_started
        packets = self.tracks.poll(elapsed)
        return packets,all(elapsed>=times[-1] for times in self.tracks.times.values())

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'tianxiang-chonghua:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        step = self.step
        wave = self.wave_at(step)
        if self.wave_ready is not None:
            if step==VICTORY and d.c.active[0].entry_skills.pending:
                return packets
            for actor,node in d.dungeon_units.items():
                if node['visible'] and (wave!=self.wave_ready or node['hp'][0]<=0):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            if wave!=self.wave_ready:
                d.dungeon_units.clear()
                self.wave_ready = None
        if wave is not None:
            if self.wave_ready is None:
                sample = d._sample()
                if sample:
                    rows = [p for i,p in enumerate(self.waves[wave]) if not (step-wave)&(1<<i)]
                    born = self.combat.spawn(rows,sample[1][2])
                    if born:
                        self.wave_ready = wave
                        packets.extend(born)
            if wave==DEADLY:
                packets.extend(self.refill())
            return packets

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            if step==LESSON:
                packets.extend((d.c.active[0].learn_packet,*self.refill()))
            return [*packets,*self.sync_panel()]

        world = d.c.npcs
        if step in FOLLOW_PATHS:
            path = FOLLOW_PATHS[step]
            if self.track_step!=step:
                actor = world.points['2432']['actor']
                cue = {FOLLOW:305,CROSS:461}.get(step)
                if cue and actor not in world.visible:
                    return packets
                if cue:
                    packets.append(self.cue(cue,actor))
                if step==CROSS:
                    packets.append(self.cue(552))
            movement,arrived = self.walk(step,{2432:path})
            packets.extend(movement)
            if not arrived:
                return packets
        if step in AREAS or step in FOLLOW_PATHS:
            area = AREAS.get(step)
            if area is None:
                x,y,*_ = self.paths[str(FOLLOW_PATHS[step])][-1]
                area = dict(shape='AREA_SHAPE_CIRCLE',x=x,y=y,radius=FOLLOW_RADIUS)
            sample = d._sample()
            if sample and sample[0][3]==0 and contains_row(area,sample[0][:3]):
                self.advance()
                packets.extend(self.sync_panel())
                if step in (FOLLOW,FURTHER):
                    packets.append(self.cue(336 if step==FOLLOW else 423))
            return packets
        if step==FAREWELL:
            movement,arrived = self.walk(step,{2432:90459,2473:90457})
            if not arrived:
                return [*packets,*movement]
            cues = ((0,2533,0),(6,2541,0),(5,2547,0))
            packets.extend(movement)
        else:
            cues = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in cues])]

    def leave(self):
        return [self.cue(919)]
