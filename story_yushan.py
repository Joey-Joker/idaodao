"""移花《玉山阆风》18355 的战斗、追击与授招。"""
import copy
from math import cos, radians, sin, tau

from identity_fishing_regions import contains_row
from native_dungeon_packets import build_unit_powers
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


XP = 20014001
VANGUARD = 1
PATH = VANGUARD + (1 << 15) - 1
AID = PATH + 1
FLAG_BEARERS = AID + 1
THANKS = FLAG_BEARERS + (1 << 10) - 1
DEPTHS = THANKS + 1
CONFRONTATION = DEPTHS + 1
AQI = CONFRONTATION + 1
ESCAPE = AQI + 1
CHASE = ESCAPE + 1
LESSON = CHASE + 1
PIRATES = LESSON + 1
ENDING = PIRATES + (1 << 11) - 1
DONE = ENDING + 1

# AreaCfg 41932390，追击和两处对白均对齐第0层。
AREAS = {
    PATH: dict(shape='AREA_SHAPE_CIRCLE', x=136698, y=244140, radius=800),
    DEPTHS: dict(shape='AREA_SHAPE_CIRCLE', x=133414, y=243244, radius=1000),
    CHASE: dict(shape='AREA_SHAPE_CIRCLE', x=134471, y=253254, radius=2147.949951),
}

# 270755531：90002。已有路线播放器按原速度推进，跳点在落点重新出现。
GUIDE_CHASE = (
    (134782,244048,10901,0,900,0,False),
    (134162,245942,12510,0,953,0,True),
    (134296,247604,13510,0,1131,0,True),
    (133301,251357,11380,0,1769,0,True),
    (132510,253553,10886,0,900,0,False),
)

# 对白和镜头取自 Common_127044486；没有时长的镜头按相邻对白衔接。
SCENES = {
    0: ((0,649078,0),(5,649651,0),(0,649661,0),(2,649655,0),
        (0,649666,0),(2,651311,0),(2,265,27),(1,650749,0),(4,650752,0),
        (2,649702,27),(2,649705,0),(0,649262,0),(0,919,0)),
    AID: ((0,651371,0),(0,650862,0),(3,650601,3),(3,650606,0),
          (2,650610,0),(4,650613,3),(0,650619,0),(4,650625,0),
          (0,650872,0),(0,919,0)),
    THANKS: ((0,651371,0),(2,651377,0),(4,651380,3),(4,651385,3),(4,651389,3),(0,919,0)),
    CONFRONTATION: ((0,82,0),(0,649853,29),(7,649866,0),(4,649869,29),
                    (8,649873,0),(4,649885,29),(2,649894,0),(3,649889,29),(0,649902,0),(0,919,0)),
    ESCAPE: ((4,649909,29),(4,649928,27),(0,649944,0)),
    LESSON: ((0,650838,27),(4,649947,27),(4,649522,27),(4,650533,27),
             (0,650845,0),(4,650025,27),(4,650541,27),(1,649991,0),
             (5,649993,0),(0,919,0),(0,650598,0)),
    ENDING: ((0,651371,0),(4,651423,27),(1,651428,0),(4,651431,27),
             (1,651435,0),(4,651438,27),(0,919,0),(5,651442,0)),
}


class YushanStory(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[9]['stages'][str(spec.quest)]
        point_rows = battle_rows(stage['combat_points'])
        points = {r['boss_id']:r for r in point_rows}
        groups = {VANGUARD:[],FLAG_BEARERS:[]}
        for slot,tid,x,y,count,radius,layer in stage['combat_groups']:
            wave = VANGUARD if tid==10120095 else FLAG_BEARERS
            for member in range(count):
                angle = member*tau/count
                point_id = slot if member==0 else slot*10+member
                groups[wave].append((point_id,tid,x+round(radius*cos(angle)/2),y+round(radius*sin(angle)/2),layer))
        self.waves = {
            VANGUARD:[*(points[i] for i in (30,31,32)),*battle_rows(groups[VANGUARD])],
            FLAG_BEARERS:battle_rows(groups[FLAG_BEARERS]),
            AQI:[points[29]],
            PIRATES:[*(points[i] for i in range(5,15)),points[28]],
        }
        self.combat = SceneWave(dungeon,radians(270))
        self.wave_ready = None
        self.panel = None
        self.chase_started = None
        self.tracks = SceneTracks(dungeon,{'27':GUIDE_CHASE})
        dungeon.c.npcs.points['29']['story_steps'] = (CONFRONTATION,ESCAPE)
        dungeon.c.npcs.points['25']['story_before_progress'] = VANGUARD
        if self.step>=LESSON:
            self.tracks.poll(self.tracks.times['27'][-1])

    def start(self):
        return self.sync_panel()

    def sync_panel(self):
        step = self.step
        first = max(0,min(step,PATH)-VANGUARD)
        second = max(0,min(step,THANKS)-FLAG_BEARERS)
        last = max(0,min(step,ENDING)-PIRATES)
        counts = [0]*32
        counts[8] = (first & 7).bit_count()
        counts[1] = (first >> 3).bit_count()
        counts[2] = second.bit_count()
        counts[3] = int(step>=CONFRONTATION)
        counts[4] = int(step>=ESCAPE)
        counts[5] = int(step>=LESSON)
        counts[7] = (last & 1023).bit_count()
        counts[9] = last >> 10
        section = 1 if step<PATH else 2 if step<THANKS else 3 if step<CONFRONTATION else 4 if step<ESCAPE else 5 if step<LESSON else 6
        if self.panel==(section,counts):
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section,previous,counts)
        self.panel = section,counts
        return packets

    def wave_at(self,step):
        if VANGUARD<=step<PATH:
            return VANGUARD
        if FLAG_BEARERS<=step<THANKS:
            return FLAG_BEARERS
        if step==AQI:
            return AQI
        if PIRATES<=step<ENDING:
            return PIRATES
        return None

    def defeated(self,row,slot,root):
        step = row['bits']
        wave = self.wave_at(step)
        if row['quest']!=self.spec.quest or wave is None:
            raise ValueError('玉山战斗与当前任务阶段不符')
        if wave==PIRATES and root!=XP:
            raise ValueError('使用沧溟九歌击败余下海盗')
        mark = next(1<<i for i,point in enumerate(self.waves[wave]) if point['boss_id']==slot)
        cleared = step-wave
        if cleared & mark:
            raise ValueError('玉山海盗已击败')
        row['bits'] = wave+(cleared | mark)

    def training(self):
        return self.wave_ready==PIRATES and PIRATES<=self.step<ENDING

    def refill(self):
        d = self.d
        current, maximum = d.store.state.powers[4]
        if current>=500 or d.c.active[0].entry_skills.pending:
            return []
        state = copy.deepcopy(d.store.state)
        state.powers[4] = (500,maximum)
        d._commit(state)
        d.effect.powers[4] = (500,maximum)
        return [build_unit_powers(d.mall.actor,powers={4:(500,maximum)})]

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'yushan:{d.instance}'.encode())
        packets = self.sync_panel()
        packets.extend(combat())
        if d.store.state.powers[0][0]<=0:
            return packets

        step = self.step
        wave = self.wave_at(step)
        if self.wave_ready is not None:
            if step==ENDING and d.c.active[0].entry_skills.pending:
                return packets
            for actor,node in d.dungeon_units.items():
                if node['visible'] and (wave!=self.wave_ready or node['hp'][0]<=0):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            if wave!=self.wave_ready:
                d.dungeon_units.clear()
                self.wave_ready = None
        if wave is not None:
            sample = d._sample()
            if self.wave_ready is None and sample:
                cleared = step-wave
                living = [r for i,r in enumerate(self.waves[wave]) if not cleared & (1<<i)]
                born = self.combat.spawn(living,sample[1][2])
                if born:
                    self.wave_ready = wave
                    packets.extend(born)
            if wave==PIRATES:
                packets.extend(self.refill())
            return packets

        if step in AREAS:
            if step==CHASE:
                now = d.clock()
                if self.chase_started is None:
                    self.chase_started = now
                elapsed = now-self.chase_started
                packets.extend(self.tracks.poll(elapsed))
                if elapsed<self.tracks.times['27'][-1]:
                    return packets
            sample = d._sample()
            if sample and sample[0][3]==0 and contains_row(AREAS[step],sample[0][:3]):
                self.advance()
                packets.extend(self.sync_panel())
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
        cues = SCENES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors[slot] if slot else 0)])
                                         for duration,cue,slot in cues])]

    def leave(self):
        return [self.cue(919),self.cue(650598)]
