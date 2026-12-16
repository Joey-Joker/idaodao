"""血衣楼冶儿。阶段表决定五行，玩家站位同时改变双方气血伤害。"""
from dataclasses import replace
from hashlib import sha256
from math import dist
from uuid import uuid4

from native_dungeon_hazard import HazardHit
from native_dungeon_reference import encounter, phase, thresholds
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn


BOSSES = {10200: 20901201, 10298: 20902272, 10299: 20902201}
# 地图1394至1398依次为金木水火土，这里按阶段表把水放在木之前。
TEMPLATES = (20901011,20901013,20901012,20901014,20901015)
SOLO_TEMPLATES = (20902273,20902275,20902274,20902276,20902277)
# 三份首领 AI 共用此场地坐标。五个位置按相生次序离线排布，每轮只开放另外四种属性。
CENTER = (211443, 31290)
OFFSETS = ((0,-900), (856,-278), (529,728), (-529,728), (-856,-278))
COLORS = ('column','blue','green','red','yellow')
RADIUS = 300


class BloodTowerYeer:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        self.mid = runtime.context['map_id']
        self.cuts = thresholds(self.mid, 3)
        self.templates = SOLO_TEMPLATES if self.mid == 10298 else TEMPLATES
        self.elements = [r['description'] for r in encounter(self.mid, 3)['phase_rows'][:-1]]
        if self.elements != list('金水木火土'):
            raise ValueError('血衣楼冶儿五行顺序与阶段表不符')
        self.serial = uuid4().int
        self.next_damage = 0.
        self.shown = None
        self.points = []
        self.visible = []
        self.ticket = None

    def active(self):
        return (self.r.active() and self.r.boss is self.boss and self.boss['aggro']
                and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0)

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def stage(self):
        return phase(self.mid, 3, *self.boss['hp'])

    def relation(self, i):
        if (i+1) % 5 == self.shown:
            return '相生'
        if (i+2) % 5 == self.shown:
            return '相克'
        return '反伤'

    def standing(self, p):
        if self.shown is None or self.shown == 5 or self.shown != self.stage():
            return None
        for i, (center, _) in enumerate(self.points):
            if (i != self.shown and p[3] == center[3] and abs(p[2]-center[2]) <= 300
                    and dist(p[:2],center[:2]) <= RADIUS):
                return i
        return None

    def project(self, npc):
        if npc.actor_id != self.boss['actor'] or not npc.hp or 'bloodtower_elements' in npc.adapter_notes:
            return npc
        stage = phase(self.mid, 3, npc.hp, npc.max_hp)
        if stage == len(self.cuts):
            return npc
        floor = npc.max_hp * self.cuts[stage] // 100
        if self.shown != stage:
            floor = npc.hp if stage else min(npc.hp, floor + 1)
        sample = self.r._sample()
        i = self.standing(sample[0]) if sample else None
        ratio = 1.
        if i is not None:
            ratio = {'相生': .3, '相克': 1.5, '反伤': 1.}[self.relation(i)]
        return replace(npc, hp_floor=max(npc.hp_floor, floor),
                       hp_damage_multiplier=npc.hp_damage_multiplier*ratio,
                       outgoing_hp_multiplier=npc.outgoing_hp_multiplier*ratio,
                       adapter_notes=(*npc.adapter_notes,'bloodtower_elements'))

    def contacts(self, point):
        i = self.standing(point)
        if (self.active() and i is not None and self.relation(i) == '反伤'
                and self.r.clock() >= self.next_damage):
            return (self.boss['actor'],)
        return ()

    def ground(self, now):
        r = self.r
        if self.ticket is None:
            layer = self.boss['spawn_physical'][3]
            points = [dict(key=f'element{i}',x=CENTER[0]+dx,y=CENTER[1]+dy,layer=layer)
                      for i,(dx,dy) in enumerate(OFFSETS)]
            self.ticket = r.terrain.request(r.scene, r.mall.actor, self.mid, points, self.boss['spawn_wire'][2])
            self.deadline = now + 2
            return
        answer = r.terrain.take(self.ticket)
        if answer is None:
            if now >= self.deadline:
                r.terrain.cancel_height(self.ticket)
                self.ticket = None
            return
        self.ticket = None
        if answer.get('timeout') or str(answer['scene']) != str(r.scene):
            return
        points = {p['key']:p for p in answer['points'] if p['ok']}
        if len(points) != 5:
            return
        for i in range(5):
            p = points[f'element{i}']
            self.points.append(((p['x'],p['y'],p['physical_z'],p['layer']),round(p['wire_z'])))

    def hint(self):
        if self.shown == 5:
            return '冶儿气血已到5%，五行光圈散去。'
        safe, burst = self.elements[self.shown-1], self.elements[self.shown-2]
        return (f'冶儿属{self.elements[self.shown]}。进{safe}圈相生，双方伤害为平时的30%。'
                f'进{burst}圈相克，双方伤害为平时的150%。另两圈每秒反伤6%。')

    def switch(self, stage, now):
        packets = [build_npc_leave(a) for a in self.visible]
        self.visible.clear()
        self.shown = stage
        self.next_damage = now + 1
        if stage != 5:
            for i, (p, z) in enumerate(self.points):
                if i == stage:
                    continue
                key = f'{self.r.instance}:{self.serial}:yeer:{stage}:{i}'
                actor = (2 << 48) | int.from_bytes(sha256(key.encode()).digest()[:6], 'big')
                name = self.elements[i]+'·'+self.relation(i)
                packets.append(build_npc_spawn(NpcSpawn(actor,self.templates[i],*p[:2],z,layer=p[3],name=name,level=155)))
                self.visible.append(actor)
        return packets + self.r._notice(self.hint())

    def poll(self):
        if not self.active():
            return self.cleanup()
        sample = self.r._sample()
        if not sample or sample[0][3] != self.boss['physical'][3]:
            return []
        now, stage = self.r.clock(), self.stage()
        if not self.points and stage < 5:
            self.ground(now)
            if not self.points:
                return []
        if self.shown != stage:
            return self.switch(stage, now)
        contacts = self.contacts(sample[0])
        if not contacts:
            return []
        damage = max(1,self.r.store.state.powers[0][1]*6//100)
        return self.r._attack(sample[0],environment=HazardHit(
            self,self.serial,contacts,tuple(sample[0]),damage,source_actor=self.boss['actor'],
            environment_note='冶儿错圈按单人规则每秒扣6%最大气血。'))

    def snapshot(self):
        if not self.active() or self.shown is None or self.shown != self.stage():
            return None
        sample = self.r._sample()
        if not sample:
            return None
        text = self.hint()
        geometry = None
        if self.shown != 5:
            i = self.standing(sample[0])
            status = '圈外，双方伤害100%' if i is None else '当前站位 · '+self.elements[i]+self.relation(i)
            sites = [dict(key=self.elements[j], label=self.elements[j]+'·'+self.relation(j),
                          kind=COLORS[j],position=p,radius=RADIUS)
                     for j,(p,_) in enumerate(self.points) if j != self.shown]
            geometry = dict(kind='bloodtower_elements', sites=sites, player=sample[0], guidance=status)
        return dict(kind='bloodtower_yeer',title='冶儿 · 五行',text=text,geometry=geometry,operations=[])

    def cleanup(self):
        if self.ticket is not None:
            self.r.terrain.cancel_height(self.ticket)
            self.ticket = None
        packets = [build_npc_leave(a) for a in self.visible]
        self.visible.clear()
        self.points.clear()
        self.shown = None
        return packets
