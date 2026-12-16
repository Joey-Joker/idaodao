"""唐门主线场景的对话、战斗与任务进度。"""
import copy
from math import pi

from identity_fishing_regions import contains_row
from native_dungeon_packets import build_unit_powers
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, ScenePath, SceneTracks, SceneWave, SchoolBattle

PUPPET_XP = 14400001
TRAINING_START = 2
TRAINING_DONE = TRAINING_START + (1 << 12) - 1
DUEL = TRAINING_DONE + 1
AFTERMATH = DUEL + 1
PUPPET_ROOM = dict(shape='AREA_SHAPE_RECTANGLE', x=47747, y=82256, half_x=1000, half_y=2500)


class PuppetTrial(SchoolBattle):
    batch_spans = ((2, 0, 8), (11, 8, 12))
    combat_steps = (*range(2, 10), *range(11, 16))
    speeches = {}
    dialogue_cues = {
        0: ((4, 904, '4'), (6.5, 184, '3'), (1, 198, '4'), (5, 204, '3'),
            (3, 219, '4'), (4, 227, '3'), (3, 236, '3'), (3, 247, '4'),
            (5.5, 255, '4'), (0, 942, '3'), (2, 263, None), (4.7, 273, '3'), (2, 287, '4')),
        1: ((4, 335, None), (5.5, 343, '4'), (4, 2019, '21'), (3, 2027, '4'),
            (5, 2035, '21'), (3, 2043, '4'), (4, 2051, '21'), (1, 2059, '4'),
            (7, 2067, '21'), (1, 2075, '4'), (11, 2083, '4'), (3, 2091, None),
            (2, 2218, '4'), (2, 2226, None), (2, 2234, '4'), (2, 2242, None),
            (3, 2250, '4'), (5, 1486, None), (5.5, 1492, '4'), (3, 1506, None),
            (2, 1512, '4')),
        10: ((4, 1814, None), (3, 1820, '5'), (4, 1842, None), (2.5, 1852, '5'), (2, 1862, None)),
        16: ((0, 2598, None), (3.5, 2297, '22'), (3.3, 2331, '5'), (5.5, 2323, '22'),
             (3.3, 2305, '4'), (5, 2345, None), (4.9, 2313, '5'), (0, 2615, None), (5, 652, None)),
    }

    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        self.walks = {0: ScenePath(self, '3'), 1: ScenePath(self, '21')}
        self.panel = None

    def start(self):
        return self.sync_panel()

    def poll(self, combat):
        packets = super().poll(combat)
        if not self.d.store.state.travel['pending']:
            packets.extend(self.sync_panel())
        return packets

    def sync_panel(self):
        step = self.step
        counts = [int(step >= 1), int(step >= 2), max(0, min(8, step - 2)),
                  self.defeated_count(8, 12, 20116902), self.defeated_count(8, 12, 20116903),
                  int(step >= 16)] + [0] * 26
        section = 1 if step == 0 else 2 if step == 1 else 3 if step <= 10 else 4 if step < 15 else 5
        if self.panel == (section, counts):
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section, previous, counts)
        self.panel = section, counts
        return packets

    def scene(self, step):
        world = self.d.c.npcs
        cues = self.dialogue_cues[step]
        if step in self.walks:
            xiang = world.points['4']['actor']
            if world.talking != xiang or world.interaction_point(xiang) is None:
                return []
            walk = self.walks[step]
            if not walk.finished:
                route = self.stage['paths']['90001' if step == 0 else '90046']
                return walk.poll(route, advance=False)
        actors = {slot: world.points[slot]['actor'] for _, _, slot in cues if slot}
        if not set(actors.values()) <= world.visible:
            return []
        return self.dialogue([(duration, [self.cue(cue, actors[slot] if slot else 0)])
                              for duration, cue, slot in cues])

    def leave(self):
        return [self.cue(2615)]


class WangyouValley(SchoolBattle):
    batch_spans = ((1, 0, 8),)
    combat_steps = tuple(range(1,10))
    speeches = {}
    opening = ((3,75,0),(4.9,80,30),(1,87,0),(2,100,0),(1,1020,0),(3,145,30),
               (1,123,0),(0,1010,0),(1,152,0),(2,139,0),(6.3,162,30),(4.3,170,0),
               (4,176,30),(2,186,0))
    pursuit = ((1,1708,0),(2,1722,31),(5.3,1730,42),(1,1742,0),(4,1750,31),
               (3,1758,42),(5.5,1782,42),(3,1790,31),(9.5,1802,42),(3,1810,42),
               (1,1828,0),(3.5,1834,31))
    ending = ((3,1842,43),(1,1850,31),(0,1864,0),(3,1870,43),(2,1888,0),
              (0,1882,0),(1,2103,0),(3,1910,43),(5,1924,0),(5,1930,43),
              (4,1938,31),(11,1946,43),(4,1954,31),(2,1962,31),(5,1976,0),
              (3,1982,43),(3.5,1990,0),(2.5,1996,43),(1.5,2004,0),(12,2010,43),
              (1,2425,43),(2.5,2018,0),(2,2024,43),(4,2038,0))

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        self.panel = None
        self.ambush = SceneTracks(dungeon,self.stage['actor_paths'])
        self.ambush_at = None

    def start(self):
        return [*self.sync_panel(),self.cue(3226)]

    def sync_panel(self):
        step = self.step
        section = 1 if step == 0 else 2 if step < 9 else min(5,step-6)
        counts = [int(step > 0),max(0,min(8,step-1)),int(step >= 10)]+[0]*29
        if self.panel == (section,counts):
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section,previous,counts)
        self.panel = section,counts
        return packets

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        packets = []
        if self.step == 0 and self.ambush_at is not None and d.clock() >= self.ambush_at:
            packets.extend(self.ambush.poll(d.clock()-self.ambush_at))
        packets.extend(super().poll(combat))
        if not d.store.state.travel['pending']:
            packets.extend(self.sync_panel())
        return packets

    def play_due(self):
        packets = super().play_due()
        if packets is None and self.step == 0:
            if self.d.clock() < self.ambush_at+max(t[-1] for t in self.ambush.times.values()):
                return []
        return packets

    def scene(self,step):
        world = self.d.c.npcs
        if step == 0:
            tang_ni = world.points['30']['actor']
            if world.talking != tang_ni or world.interaction_point(tang_ni) is None:
                return []
            self.ambush_at = self.d.clock()+sum(duration for duration,_,_ in self.opening[:3])
            cues = self.opening
        else:
            cues = self.pursuit if step == 10 else self.ending
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values()) <= world.visible:
            return []
        return self.dialogue([(duration,[self.cue(cue,actors[slot] if slot else 0)])
                              for duration,cue,slot in cues])

    def leave(self):
        return [self.cue(39)]


class SuixingHall(SchoolBattle):
    # 用 Common_14705735 的镜头246衔接战斗，战败后的原镜头指向实例49。
    combat_steps = (2,)
    speeches = {}
    panel_slots = (1,2)
    opening = ((0,92,0),(0.5,608,50),(3,75,0),(0.5,874,45),(0.5,860,0),
               (5.5,81,50),(3.8,148,50),(4.3,159,45),(4,170,50),(7.2,178,50),
               (0,1165,45),(2.5,188,45),(5.8,200,50),(0,1171,50),(8.5,208,45),
               (5,216,50),(0,1177,50),(5.5,224,45),(5.5,232,50),(2,240,0),(0.5,246,0))
    ending = ((0,660,0),(1.8,416,49),(4.4,280,49),(1,288,44),(0.5,1191,0),
              (6.7,296,44),(12,312,49),(0,1201,44),(5,320,44),(6.3,328,49),
              (0,1231,44),(8.8,336,44),(6,344,49),(5.3,352,44),(1,360,49),
              (1,458,49),(3.7,471,44),(2.8,479,0),(0.2,538,0),(4.4,490,44),
              (3.4,499,0),(4,517,0))
    entrance = dict(shape='AREA_SHAPE_CIRCLE',x=23440,y=28408,radius=661.979980)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        self.panel_step = None

    def sync_panel(self):
        return self._sync_panel(step=int(self.step>=1)+int(self.step>=3))

    def start(self):
        return self.sync_panel()

    def poll(self,combat):
        packets = super().poll(combat)
        if not self.d.store.state.travel['pending']:
            packets.extend(self.sync_panel())
        return packets

    def scene(self,step):
        world = self.d.c.npcs
        if step == 0:
            sample = world._refresh_native_position()
            if sample and sample['position'][3]==0 and contains_row(self.entrance,sample['physical_position']):
                self.advance()
            return []
        cues = self.opening if step==1 else self.ending
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values()) <= world.visible:
            return []
        return self.dialogue([(duration,[self.cue(cue,actors[slot] if slot else 0)])
                              for duration,cue,slot in cues])

    def leave(self):
        return [self.cue(38)]


class TangmenJudgment(SceneDialogue):
    # Common_58936733 中注册的镜头、对白和唐翔的演出效果。
    opening = ((0,1144,0),(3,113,0),(5,121,0),(5,127,0),(13,132,21),(10,144,21),
               (3,150,24),(11,156,21),(7,361,0),(0,388,0),(3,162,24),
               (9,168,21),(2,174,24),(10,180,21),(0,577,0),(5,469,24),(0,477,24))

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        self.movie_sent = False

    def poll(self):
        d = self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:
            return []
        if self.step == self.spec.done:
            return d.c.instances._leave(f'tangmen-judgment:{d.instance}'.encode())
        if self.step == 0:
            if not self.next_line:
                world = d.c.npcs
                actors = {slot:world.points[str(slot)]['actor'] for slot in (21,24)}
                if not set(actors.values()) <= world.visible:
                    return []
                return self.dialogue([(duration,[self.cue(cue,actors[slot] if slot else 0)])
                                      for duration,cue,slot in self.opening])
            packets = self.play_due()
            if packets is not None:
                return packets
            self.advance()
            self.next_line = 0
        if self.movie_sent:
            return []
        self.movie_sent = True
        from native_system_chat import build_system_chat
        hint = build_system_chat('片尾播放结束后，使用「离开话本」返回唐门。',
                                 server_time=int(d.store.wall_clock()))
        return [self.cue(328),hint]

    def leave(self):
        packets = []
        if self.step == 1 and self.movie_sent and not self.d.store.state.travel['pending']:
            # 原片尾由客户端播放。用离开场景的请求结算，避免用推定的片长中断播放。
            self.advance()
            packets.append(self.cue(459))
        elif self.step == 0 and self.next_line:
            packets.append(self.cue(477,self.d.c.npcs.points['24']['actor']))
        return [*packets,self.cue(51)]


def puppet_wave(owner):
    event = getattr(owner, 'school_event', None)
    return event if isinstance(event, PuppetLesson) and event.wave_ready and owner.active() else None


class PuppetLesson(SceneDialogue):
    opening = ((0,5299,0),(2,1384,0),(3,1670,14),(7,4557,380),(5,4567,380),(4,4575,0),
               (8,4583,380),(3,4591,0),(4,4599,13),(3.5,4611,14),(4,4621,380),(6,4629,14),
               (3,5338,0),(0,3124,0),(2,4665,0),(7,4673,14),(4,4681,0),(8,4689,14),(5,3128,14))
    ending = ((4,4744,14),(4,4752,382),(4,4760,13),(9,5375,382),(2,5372,382),(1,5065,0),
              (5,5058,382),(11,5073,382),(4,5081,0),(3,5089,13),(1,5105,0),(0,5115,0),
              (1,5139,35),(1,5147,35),(1,5155,13),(0,5165,0),(4,5173,14),(1,5197,0),
              (2,5222,0),(6,5232,13),(2,5242,0),(7,5250,13),(3,5258,0),(6,5266,13),
              (4,5274,0),(5,5215,0))

    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        dungeon.rows = battle_rows(SCHOOLS[4]['stages'][str(spec.quest)]['combat_points'])
        dungeon.index = len(dungeon.rows)-1
        self.wave_ready = False
        self.wave = SceneWave(dungeon,pi/2)
        self.panel = None

    def sync_panel(self):
        step = self.step
        section = 1 if step < TRAINING_START else 2 if step < TRAINING_DONE else 3
        counts = [0]*32
        counts[0] = int(step > 0)
        counts[3] = max(0,min(step,TRAINING_DONE)-TRAINING_START).bit_count()
        counts[5] = int(step >= AFTERMATH)
        if self.panel == (section, counts):
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section, previous, counts)
        self.panel = section, counts
        return packets

    def start(self):
        return [*self.sync_panel(), *([self.cue(3124)] if TRAINING_START <= self.step < TRAINING_DONE else [])]

    def defeated(self, row, slot, root):
        if row['quest'] != self.spec.quest:
            raise ValueError('傀儡房击败目标不属于当前任务')
        if slot == 367 and row['bits'] == DUEL:
            row['bits'] = AFTERMATH
            return
        if not self.wave_ready or root != PUPPET_XP or not TRAINING_START <= row['bits'] < TRAINING_DONE or not 368 <= slot <= 379:
            raise ValueError('傀儡试炼必须由万点繁星实际击败目标')
        cleared = row['bits']-TRAINING_START
        member = 1 << (slot-368)
        if cleared & member:
            raise ValueError('傀儡试炼击败记录重复')
        row['bits'] = TRAINING_START+(cleared | member)

    def spawn_wave(self, wire_z):
        cleared = self.step-TRAINING_START
        rows = [row for i,row in enumerate(self.d.rows[:-1]) if not cleared & (1<<i)]
        packets = self.wave.spawn(rows,wire_z)
        self.wave_ready = bool(packets)
        return packets

    def refill(self, entry):
        d = self.d
        current,maximum = d.store.state.powers[4]
        if current >= 500 or entry.pending:
            return []
        state = copy.deepcopy(d.store.state)
        state.powers[4] = (500,maximum)
        d._commit(state)
        d.effect.powers[4] = (500,maximum)
        return [build_unit_powers(d.mall.actor,powers={4:(500,maximum)})]

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == self.spec.done:
            return d.c.instances._leave(f'puppet-lesson:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0 or self.step == DUEL:
            return [*combat(),*self.sync_panel()]
        from native_entry_motion import poll as poll_motion
        return [*poll_motion(d),*self.poll_scene(),*self.sync_panel()]

    def poll_scene(self):
        d = self.d
        step = self.step
        entry = d.c.active[0].entry_skills
        if TRAINING_START <= step < TRAINING_DONE:
            sample = d._sample()
            if not sample:
                return []
            if not self.wave_ready:
                return [*self.spawn_wave(sample[1][2]),*self.refill(entry)]
            return self.refill(entry)
        if step == TRAINING_DONE and self.wave_ready:
            if entry.pending:
                return []
            packets = [build_npc_leave(actor) for actor in d.dungeon_units]
            d.dungeon_units.clear()
            self.wave_ready = False
            return packets
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            self.advance()
            self.next_line = 0
            if step == 1:
                return [d.c.active[0].learn_packet,*self.refill(entry),self.cue(3538)]
            return []
        if step == 0:
            sample = d._sample()
            if sample and sample[0][3] == 0 and contains_row(PUPPET_ROOM,sample[0][:3]):
                self.advance()
            return []
        cues = self.opening if step == 1 else ((3,4722,380),(0,3360,0)) if step == TRAINING_DONE else self.ending
        world = d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values()) <= world.visible:
            return []
        return self.dialogue([(duration,[self.cue(cue,actors[slot] if slot else 0)]) for duration,cue,slot in cues])

    def leave(self):
        return [self.cue(5197)]
