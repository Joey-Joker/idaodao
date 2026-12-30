"""奇袭血衣楼展梦魂。索敌圈、围攻、外功增益与余烬使用同一场次。"""
import copy
from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
from uuid import uuid4

from native_career_action_read import now as action_now
from native_dungeon_barrier import WALLS
from native_dungeon_barrier_geometry import arenas, region
from native_dungeon_damage import INT32_MAX
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_npc_move, build_npc_walk_speed
from native_dungeon_reference import thresholds
from native_dungeon_units import position as npc_position
from native_dungeon_zhangjing import auxiliary_node, spawn_packets
from npc_protocol import build_npc_leave


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent/'static/dungeons/bloodtower_zhanmenghun.json').read_bytes())


class ZhanMengHun:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        mid = runtime.context['map_id']
        self.rule = resources()[str(mid)]
        self.arena = arenas()[str(mid)][str(WALLS[mid][1][1])]
        self.center = self.boss['spawn_physical']
        self.gate = self.boss['hp'][1]*thresholds(mid,1)[0]//100
        self.token = uuid4().hex
        self.serial = int(self.token,16)
        self.next_damage = 0.
        self.count = 0
        self.shape = None
        self.pending = None
        self.guards = []
        self.bomber = None
        self.root_start = self.root_end = 0.
        self.boost_end = self.embers = None
        self.boost_shown = False
        self.final_shown = False

    def active(self):
        return (self.r.active() and self.r.boss is self.boss and self.boss['aggro']
                and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0)

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def rooted(self):
        return self.active() and self.root_start <= action_now(self.r) < self.root_end

    def escape_root(self, started):
        if self.rooted() and self.root_start <= started < self.root_end:
            self.root_end = 0.
            return True
        return False

    def store_committed(self):
        if self.bomber is None:
            return
        dead = self.r.context['dead']
        if self.boost_end is None and self.bomber['actor'] in dead:
            self.boost_end = self.r.clock() + 45
        if self.embers is None and all(n['actor'] in dead for n in self.guards):
            self.embers = self.r.clock()
            self.root_end = 0.
            self.next_damage = self.embers + 1

    def project(self, c):
        if 'zhan_bloodtower' in c.adapter_notes:
            return c
        stats = c.stats
        if c.actor_id == self.boss['actor']:
            # 首轮方圆各一次。69%先处理围攻，三名斩杀者退场后进入背水。
            if self.embers is None:
                floor = self.gate + (self.count < 2)
                c = replace(c, hp_floor=max(c.hp_floor, min(c.hp, floor)))
            else:
                stats = replace(stats, external_defense=stats.external_defense*5,
                                internal_defense=stats.internal_defense*5)
        elif (c.actor_id == self.r.mall.actor and self.boost_end is not None
              and action_now(self.r) < self.boost_end and self.boss['hp'][0] > 0):
            stats = replace(stats,external_attack=tuple(min(INT32_MAX,v*5) for v in stats.external_attack))
        else:
            return c
        return replace(c,stats=stats,adapter_notes=(*c.adapter_notes,'zhan_bloodtower'))

    def safe_radius(self, now):
        return max(0, 2400 - (now - self.embers)*60)

    def contacts(self, p):
        now = self.r.clock()
        if not self.active() or now < self.next_damage or p[3] != self.boss['physical'][3]:
            return ()
        if self.embers is not None:
            return (self.boss['actor'],) if math.dist(p[:2],self.center[:2]) >= self.safe_radius(now) else ()
        if self.guards:
            return tuple(n['actor'] for n in self.guards if n['hp'][0] > 0
                         and math.dist(npc_position(n,now)[0][:3],p[:3]) <= 340)
        if not self.shape or now < self.shape['due']:
            return ()
        q = self.shape['center']
        if p[3] != q[3] or abs(p[2]-q[2]) > 300:
            return ()
        distance = (max(abs(p[0]-q[0]),abs(p[1]-q[1])) if self.shape['square']
                    else math.dist(p[:2],q[:2]))
        return (self.boss['actor'],) if distance <= 400 else ()

    def hurt(self, point, actors, percent):
        damage = max(1,self.r.store.state.powers[0][1]*percent//100)
        return self.r._attack(point,environment=HazardHit(
            self, self.serial, actors, tuple(point), damage, source_actor=actors[0],
            environment_note='展梦魂方圆、围攻和余烬按本地最大气血比例结算。'))

    def opening(self, p, now):
        if not self.shape:
            square = self.count%2 == 0
            self.shape = dict(center=p, square=square, due=now+3)
            return self.r._notice('方阵已锁定，离开方形区域。' if square else
                                  '圆阵追踪你，远离人群，最后一秒离开圆圈。')
        if not self.shape['square'] and now < self.shape['due']-1:
            self.shape['center'] = p
        if now < self.shape['due']:
            return []
        packets = []
        actors = self.contacts(p)
        if actors:
            serial = self.serial
            packets = self.hurt(p,actors,12)
            if self.serial == serial:
                return packets
        self.shape = None
        self.count += 1
        return packets

    def layout(self, point):
        # 原AI三人600、单人1000。若角色站在边界，将整组朝场内平移。
        # 原出生点在围墙外，只有双方进场封墙后才按墙内坐标约束。
        enclosed = self.r.barrier.active is not None
        for center in (point,(221600,114400,*point[2:])):
            x,y,_,layer = center
            points = [dict(key='bomber',x=round(x+1000),y=round(y),layer=layer)]
            for i,(dx,dy) in enumerate(((-600,0),(300,520),(300,-520))):
                for key,f in (('guard',1),('end',.25)):
                    points.append(dict(key=key+str(i),x=round(x+dx*f),y=round(y+dy*f),layer=layer))
            if not enclosed or all(region(self.arena,(p['x'],p['y']),0) is not None for p in points):
                return center, points
        raise ValueError('血衣楼围攻点位不在展梦魂场地')

    def summon(self, p, now):
        r = self.r
        if self.pending is None:
            center,points = self.layout(p)
            ticket = r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
            if ticket is not None:
                self.pending = dict(ticket=ticket,until=now+2,answer=None,center=center)
            return []
        q = self.pending
        if q['answer'] is None:
            q['answer'] = r.terrain.take(q['ticket'])
        result = q['answer']
        if result is None:
            if now >= q['until']:
                r.terrain.cancel_height(q['ticket'])
                self.pending = None
            return []
        if (result.get('timeout') or str(result['scene']) != str(r.scene)
                or len(result['points']) != 7 or not all(v['ok'] for v in result['points'])):
            self.pending = None
            return []
        places = {v['key']:((v['x'],v['y'],v['physical_z'],v['layer']),
                            (v['x'],v['y'],round(v['wire_z']),v['layer'])) for v in result['points']}
        nodes, packets = [], []
        draft = copy.deepcopy(r.store.state)
        ctx = draft.travel['instance']
        for i,key in enumerate(('guard0','guard1','guard2','bomber')):
            record = self.rule['bomber' if key=='bomber' else 'guard']
            attrs = record['attributes']
            hp = int(attrs['nMAX_HP'])
            actor = (2 << 48) | int.from_bytes(sha256(f'{self.token}:{key}'.encode()).digest()[:6],'big')
            pos, wire = places[key]
            spec = dict(key=key,actor=actor,kind=key,template=record['id'],position=pos,wire=wire)
            node = auxiliary_node(spec,attrs,(hp,hp),now)
            node.update(visible=True,enemy=True,control_immune=False,control_immune_source=None)
            node['row']['name'] = '自爆兵' if key=='bomber' else f'血衣斩杀者{i+1}'
            ctx['hp'][str(actor)] = [hp,hp]
            packets.extend(spawn_packets(node))
            if key!='bomber':
                to, end_wire = places[f'end{i}']
                length = math.dist(pos[:3],to[:3])
                direction = math.atan2(to[1]-pos[1],to[0]-pos[0])
                node['step'] = dict(begin=now,end_at=now+length/300,path=(pos,to),
                                    wires=(wire,end_wire),lengths=[length])
                packets.extend([build_npc_walk_speed(actor,300),
                                build_npc_move(actor,wire,end_wire,direction,speed=300)])
            nodes.append(node)
        ctx['casts'] = (ctx['casts'] + [f'zhan:{self.token}:summon'])[-256:]
        r._commit(draft)
        self.center = q['center']
        self.pending = None
        self.guards,self.bomber = nodes[:3],nodes[3]
        r.dungeon_units.update({n['actor']:n for n in nodes})
        self.root_start = r.clock()
        self.root_end = self.root_start + 5
        self.next_damage = self.root_start + 2
        return packets + r._notice('展梦魂定身五秒，解控后清三名斩杀者。击杀自爆兵获得45秒外功增益。')

    def poll(self):
        if not self.active():
            return self.cleanup()
        sample = self.r._sample()
        if not sample or sample[0][3] != self.boss['physical'][3]:
            return []
        p, now = sample[0],self.r.clock()
        if self.boss['hp'][0] > self.gate:
            return self.opening(p,now)
        self.shape = None
        if not self.guards:
            return self.summon(p,now)
        packets = []
        for n in (*self.guards,self.bomber):
            if n['step']:
                n['physical'],n['wire'] = npc_position(n,now)
                if now >= n['step']['end_at']:
                    n['step'] = None
            if n['visible'] and not n['hp'][0]:
                packets.append(build_npc_leave(n['actor']))
                n['visible'] = False
            elif not n['visible'] and n['hp'][0]:
                packets.extend(spawn_packets(n))
                n['visible'] = True
        boosted = self.boost_end is not None and now < self.boost_end
        if self.boost_shown != boosted:
            self.boost_shown = boosted
            packets.extend(self.r._notice('击杀自爆兵，外功攻击提高400%，持续45秒。' if boosted else '外功增益已结束。'))
        if self.embers is not None and not self.final_shown:
            self.final_shown = True
            packets.extend(self.r._notice('展梦魂背水，内外防御提高400%。远离场边余烬。'))
        actors = self.contacts(p)
        if actors:
            packets.extend(self.hurt(p,actors,10 if self.embers is not None else 4*len(actors)))
        return packets

    def snapshot(self):
        if not self.active():
            return None
        sample = self.r._sample()
        if not sample:
            return None
        now = self.r.clock()
        sites = []
        g = dict(kind='bloodtower_zhan',player=sample[0],sites=sites)
        if self.boss['hp'][0] > self.gate:
            if not self.shape:
                return None
            q = self.shape
            square = q['square']
            left = max(0,q['due']-now)
            text = '方阵已固定，离开红框。' if square else (
                '圆阵跟随，远离人群。' if left > 1 else '圆阵已锁定，立刻离开。')
            g.update(square=square,center=q['center'],radius=400)
            text += f' 剩余{left:.1f}秒。'
        elif self.bomber is None:
            return None
        else:
            if self.embers is not None:
                radius = self.safe_radius(now)
                g.update(center=self.center,radius=radius)
                text = f'背水防御提高400%。余烬逼近，安全半径{radius/100:.1f}米。'
            else:
                text = (f'定身还剩{self.root_end-now:.1f}秒。' if self.rooted() else '') + '优先清掉三名斩杀者。'
            for n in (*self.guards,self.bomber):
                if n['hp'][0]:
                    bomber = n is self.bomber
                    sites.append(dict(key=n['key'],position=npc_position(n,now)[0],label=n['row']['name'],
                                      radius=120 if bomber else 340,kind='yellow' if bomber else 'red'))
            if self.boost_end is None:
                text += '击杀自爆兵获得外功增益。'
            elif now < self.boost_end:
                text += f'外功攻击提高400%，还剩{self.boost_end-now:.1f}秒。'
        g['guidance'] = text
        return dict(kind='bloodtower_zhan',title='展梦魂',text=text,geometry=g,operations=[])

    def cleanup(self, *, send_leave=True):
        if self.pending is not None and self.pending['answer'] is None:
            self.r.terrain.cancel_height(self.pending['ticket'])
        self.pending = None
        self.shape = None
        self.root_end = 0.
        packets = []
        if self.bomber is not None:
            for node in (*self.guards,self.bomber):
                if node['visible']:
                    if send_leave:
                        packets.append(build_npc_leave(node['actor']))
                    node['visible'] = False
        return packets
