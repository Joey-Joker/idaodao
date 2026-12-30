"""少林《疑云更生》原事件18516。"""
from math import atan2, dist, radians

from identity_fishing_regions import contains_row
from native_air_fact import project
from npc_protocol import build_npc_leave
from skill_movement_protocol import MovePoint, build_big_jump_path
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


PUBLIC, INQUIRE, OBSERVE, HIDE, FOLLOW, CROSS, WATCH, INTERVENE, PROTECT, WITHDRAW, RESCUE, DONE = range(12)
AREAS = {
    INQUIRE: (118338,115190,400),
    OBSERVE: (119850,117462,300),
    HIDE: (120486,116206,300),
    FOLLOW: (106018,119337,2000),
    WATCH: (76499,155383,300),
    WITHDRAW: (76483,155385,300),
}
SECTIONS = (OBSERVE,HIDE,FOLLOW,PROTECT,WITHDRAW)
COUNTS = ((2,OBSERVE),(3,HIDE),(5,FOLLOW),(8,WITHDRAW),(10,DONE))
# 原 AI_SL_SLY_01 状态条件 iType=7、iOp=2、参数20。离线按两成气血转入救援。
HEALTH_PERCENT = 20
LINES = {
    INQUIRE: ((5.921,649136,13),(1.546,649140,12),(6.893,649144,13),(13.584,649148,13),
              (2.386,649152,12),(3.402,649156,13),(8,649163,0),(9.129,649166,13),
              (5,649752,0),(13.674,649170,13),(3,649251,0),(2.189,649254,13),(2,649258,0),
              (0,649848,0),(15,649261,13),(15,649265,13),(2,649269,0),(4,649273,0),
              (4.149,649276,12),(7.434,649280,13),(0,649810,0),(6,649301,0)),
    OBSERVE: ((0,649307,0),(6,649304,0),(4,649316,0),(0,649319,0)),
    HIDE: ((0,649328,0),(3,649333,0),(0,649591,0),(4,649336,0),(0,649353,0),
           (2.554,649668,18),(2,649669,12),(0,649827,0)),
    FOLLOW: ((0,649831,0),(3,649418,0),(0,649608,0),(3,649426,0),(3,649429,0)),
    WATCH: ((0,649436,0),(4,649439,0),(4,649446,0),(0,649442,0),(0,649456,0),
            (12.68,649461,17),(3,649469,0),(5.253,649465,4),(7.786,649472,17),(3.806,649476,4),
            (6.378,649480,17),(.978,649484,4),(2.653,649488,17),(1.62,649492,4),(3.178,649500,5),
            (6.56,649504,17),(4.639,649508,5),(3.641,649512,4),(2.445,649516,5),(2.024,649522,4),
            (5.472,649526,5),(4.304,649530,17),(5.622,649534,4),(15.041,649538,5),
            (3.989,649542,17),(20,649546,5),(15,649550,5),(4.274,649554,17),(3.597,649558,5),
            (0,649582,0)),
    INTERVENE: ((2,649572,0),(3,649576,0),(2,649578,17),(6.922,649789,5),
                (11.605,649790,15),(2,649791,4),(0,658757,0)),
    WITHDRAW: ((0,658628,0),(0,658646,0),(5.73,658651,6),(2,658657,15),(0,658664,0)),
    RESCUE: ((0,658780,0),(0,658772,0),(2.33,658675,7),(5.998,658681,6),(8.136,658696,17),
             (10.242,658700,7),(0,658707,0),(.253,658712,9),(.253,658715,10),
             (.253,658719,11),(8.341,658723,7),(5,658727,0)),
}


class ShaolinDoubt(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[6]['stages'][str(spec.quest)]
        self.enemy, = battle_rows(stage['combat_points'])
        self.enemy['hp_floor'] = self.enemy['max_hp']*HEALTH_PERCENT//100
        self.crossing = stage['crossing']
        self.tracks = stage['tracks']
        self.wave = SceneWave(dungeon,radians(270))
        self.walk = None
        self.airborne = False
        self.panel = None
        points = dungeon.c.npcs.points
        visibility = {
            '4': range(WATCH,DONE), '5': (WATCH,INTERVENE), '6': (WITHDRAW,RESCUE),
            '7': (RESCUE,), '9': (RESCUE,), '10': (RESCUE,), '11': (RESCUE,),
            '12': (INQUIRE,OBSERVE,HIDE), '13': (INQUIRE,),
            '15': range(INTERVENE,DONE), '16': (FOLLOW,CROSS),
            '17': range(WATCH,DONE), '18': (OBSERVE,HIDE), '19': (OBSERVE,HIDE),
            '20': (CROSS,WATCH),
        }
        for slot,steps in visibility.items():
            points[slot]['story_steps'] = steps
        if self.step >= HIDE:
            x,y,_,layer = self.tracks['12'][-1][:4]
            points['12'].update(x=x,y=y,layer=layer)

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=when for when in SECTIONS)
        counts = [0]*32
        for slot,when in COUNTS:
            counts[slot-1] = int(step>=when)
        current = section,counts
        if current == self.panel:
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section,previous,counts)
        if section != previous and section in (5,6):
            packets.append(self.d._camp((self.enemy,) if section==5 else ()))
        self.panel = current
        return packets

    def start(self):
        packets = [*self.sync_panel(),self.cue(649175),self.cue(649180)]
        if self.step != INQUIRE:
            packets.append(self.cue(649810))
        return packets

    def cross(self,sample):
        d = self.d
        scope = d.mall.actor,d.context['map_id'],d.scene,d.instance
        air = project({'scope':scope},sample).get('original_native_is_air')
        physical = sample['physical_position']
        floor = sample['position'][3]
        first,last = self.crossing[0],self.crossing[-1]
        if floor==first[3] and dist(physical,first[:3])<=1000:
            if air is False:
                self.airborne = False
            elif air is True and not self.airborne:
                self.airborne = True
                factor = sample['z_factor']
                route = [MovePoint(*sample['position']),*(MovePoint(x,y,round(z/factor),layer)
                         for x,y,z,layer in self.crossing[1:])]
                heading = atan2(last[1]-first[1],last[0]-first[0])
                return [build_big_jump_path(d.mall.actor,route,heading,move_type=0,direction_sync=1)]
        if self.airborne and air is False and floor==last[3] and dist(physical,last[:3])<=1000:
            self.advance()
            return self.sync_panel()
        return []

    def fight(self):
        d = self.d
        if not d.dungeon_units:
            sample = d._sample()
            return self.wave.spawn((self.enemy,),sample[1][2]) if sample else []
        enemy, = d.dungeon_units.values()
        if enemy['hp'][0] > self.enemy['hp_floor']:
            return []
        self.advance()
        d.dungeon_units.clear()
        return [build_npc_leave(enemy['actor']),*self.sync_panel()]

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == DONE:
            return d.c.instances._leave(f'shaolin-doubt:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        if step == PROTECT:
            return [*packets,*self.fight()]
        world = d.c.npcs
        if self.walk:
            packets.extend(self.walk.poll(d.clock()-self.walk_started))
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            self.walk = None
            return [*packets,*self.sync_panel()]
        sample = world._refresh_native_position()
        if step == CROSS:
            return [*packets,*self.cross(sample)] if sample else packets
        if step in AREAS:
            x,y,radius = AREAS[step]
            area = dict(shape='AREA_SHAPE_CIRCLE',x=x,y=y,radius=radius)
            if not sample or sample['position'][3] != 0 or not contains_row(area,sample['physical_position']):
                return packets
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        walking = {OBSERVE:('12',), HIDE:('18',), RESCUE:('9','10','11')}.get(step,())
        if walking:
            self.walk = SceneTracks(d,{slot:self.tracks[slot] for slot in walking})
            self.walk_started = d.clock()
            packets.extend(self.walk.poll(0))
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(cue) for cue in (649810,649319,648909)]
        if self.step == PROTECT:
            packets.append(self.d._camp())
        return packets
