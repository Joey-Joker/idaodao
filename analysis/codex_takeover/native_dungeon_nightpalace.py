"""夜探郡王府。两段潜入使用地图原巡逻点，暴露重回第一段，结算仍按同一话本实例去重。"""
import copy
from dataclasses import replace
import math
import time
from uuid import uuid4

from native_career_action_read import now as action_now
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import (_npc_ground_path, build_npc_walk_speed, build_npc_stop,
                                    build_unit_dead, build_unit_powers)
from native_dungeon_units import position, prepare_death, request_target
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe


# 原地图90134、90011各取离出生点最近的起点和同组另一端。途中取实测地面高度。
ENDS = {1:(166359,317504), 2:(166261,329708)}
TARGETS = (20907006,20907008,20907010)


class NightPalace:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        self.stage = self.boss['row']['boss_id']
        self.token = uuid4().hex
        self.serial = int(self.token,16)
        self.next_damage = 0.
        self.closed = False
        self.start = runtime.clock()
        self.pending = self.route = self.suspicion = self.swing = None
        self.exposed = self.wait_clear = False
        self.next_swing = 0.
        self.swings = 0
        self.turn = 0
        attrs = self.boss['row']['original_definition']['attributes']
        self.origin = self.boss['spawn_physical']
        self.direction = self.boss['owned_facing_radians']
        if self.stage == 3:
            if self.boss['hp'][0] < self.boss['hp'][1]:
                self.boss['aggro'] = True
        else:
            x,y,z,layer = self.origin
            dx,dy = ENDS[self.stage]
            self.direction = math.atan2(dy-y,dx-x)
            self.speed = int(attrs['nPatrolSpeed'])
            self.angle = int(attrs['nFrontViewAngle'])
            self.radius = int(attrs['nPromptAlertRange'])
            self.alert = int(attrs['nAlertRange'])
            self.delay = int(attrs['nPromptAlertTime'])
            self.interval = float(attrs['fAlertInterval'])
            self.spell = int(attrs['nEnterAlertSpell'])
            self.pillars = ((x+400,y-600,z,layer), (x-400,y-1550,z,layer))

    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.r.document_mechanics is self and self.boss['hp'][0] > 0
                and self.r.store.state.powers[0][0] > 0)

    def open_stage(self, job, player):
        return None, []

    def inside(self, job, player):
        return None

    def block(self, job, player, plan):
        return None

    def torch(self, point, now):
        a = self.direction + .65*math.sin((now-self.start)*math.pi/3)
        return (point[0]+1100*math.cos(a),point[1]+1100*math.sin(a),*point[2:])

    def hidden(self, source, player):
        dx,dy = player[0]-source[0],player[1]-source[1]
        length = dx*dx+dy*dy
        if not length:
            return False
        for x,y,_,_ in self.pillars:
            t = ((x-source[0])*dx+(y-source[1])*dy)/length
            if 0 < t < 1 and math.hypot(source[0]+t*dx-x,source[1]+t*dy-y) <= 110:
                return True
        return False

    def sight(self, player, now):
        point = position(self.boss,now)[0]
        if player[3] != point[3] or abs(player[2]-point[2]) > 300:
            return 'clear'
        distance = math.dist(player[:2],point[:2])
        angle = math.atan2(player[1]-point[1],player[0]-point[0])
        facing = math.cos(angle-self.direction)
        if self.stage != 3 and self.hidden(point,player):
            return 'clear'
        if self.stage == 2 and math.dist(player[:2],self.torch(point,now)[:2]) <= 1100:
            return 'lit'
        if 50 < distance <= 300 and facing <= -.5:
            return 'back'
        if self.stage != 3 and distance <= self.radius and (
                distance <= 50 or facing >= math.cos(math.radians(self.angle/2))):
            return 'front' if distance <= self.alert else 'warning'
        return 'clear'

    def project(self, c):
        if c.actor_id != self.boss['actor']:
            return c
        if self.stage == 3:
            return c if self.swings else replace(c,hp_floor=max(c.hp_floor,1))
        sample = self.r._sample()
        if not self.exposed and sample and self.sight(sample[0],action_now(self.r)) == 'back':
            return c
        return replace(c,hp_floor=c.hp)

    def hit_committed(self, node):
        if self.stage != 3 and node is self.boss and node['hp'][0]:
            sample = self.r._sample()
            if not sample or self.sight(sample[0],self.r.clock()) != 'back':
                self.exposed = True
        return []

    def ground(self, now):
        r = self.r
        if self.pending is None:
            if self.exposed:
                pos = r.rows[0]['position']
                points = [dict(key='return',x=pos['x'],y=pos['y'],layer=pos['layer'])]
            else:
                x,y,_,layer = self.origin
                dx,dy = ENDS[self.stage]
                size = math.ceil(math.hypot(dx-x,dy-y)/400)
                points = [dict(key=f'path{i}',x=round(x+(dx-x)*i/size),
                               y=round(y+(dy-y)*i/size),layer=layer) for i in range(1,size+1)]
            ticket = r.terrain.request(r.scene,r.mall.actor,10899,points,self.boss['wire'][2])
            if ticket is not None:
                self.pending = dict(id=ticket,until=now+3,keys=[p['key']for p in points],points=None)
            return None
        q = self.pending
        if q['points'] is not None:
            return q['points']
        result = r.terrain.take(q['id'])
        if result is None and now < q['until']:
            return None
        if result is None or result['scene'] != r.scene:
            self.cancel_ground()
            return None
        by_key = {p['key']:p for p in result['points'] if p['ok']}
        if by_key.keys() != set(q['keys']):
            self.pending = None
            return None
        q['points'] = [by_key[k] for k in q['keys']]
        return q['points']

    def cancel_ground(self):
        if self.pending and self.pending['points'] is None:
            self.r.terrain.cancel_height(self.pending['id'])
        self.pending = None

    def walk(self, now):
        b = self.boss
        if self.route is None:
            points = self.ground(now)
            if points is None:
                return []
            path = [self.origin]+[(p['x'],p['y'],p['physical_z'],p['layer'])for p in points]
            wires = [b['spawn_wire']]+[(round(p['x']),round(p['y']),round(p['wire_z']),p['layer'])for p in points]
            self.route = path,wires
            self.pending = None
        if b['step']:
            b['physical'],b['wire'] = position(b,now)
            if now < b['step']['end_at']:
                return []
            self.turn += 1
        path,wires = self.route
        if self.turn%2:
            path,wires = path[::-1],wires[::-1]
        self.direction = math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0])
        b['owned_facing_radians'] = self.direction
        lengths = [math.dist(a[:3],p[:3])for a,p in zip(path,path[1:])]
        b['step'] = dict(begin=now,end_at=now+sum(lengths)/self.speed,path=path,wires=wires,lengths=lengths)
        return [build_npc_walk_speed(b['actor'],self.speed),
                _npc_ground_path(b['actor'],wires,self.direction,speed=self.speed)]

    def restart(self, now):
        from native_dungeon_runtime import actor_id
        r = self.r
        if self.pending and self.pending['keys'] != ['return']:
            self.cancel_ground()
        points = self.ground(now)
        if points is None:
            return []
        draft = copy.deepcopy(r.store.state)
        ctx = draft.travel['instance']
        actors = {actor_id(r.instance,i) for i in (1,2)}
        ctx['dead'] = [a for a in ctx['dead'] if a not in actors]
        for a in actors:
            ctx['hp'].pop(str(a),None)
        packets = r._spawn(r.rows[0],points[0],reset_health=True,store_draft=draft)
        r.index = 0
        r.document_mechanics.wait_clear = True
        return [build_npc_leave(self.boss['actor']),*packets,
                *r._notice('！潜入暴露。请返回第一处，从赵宗保背后重新暗杀。')]

    def patrol(self, player, now):
        if self.exposed:
            return self.restart(now)
        packets = self.walk(now)
        view = self.sight(player,now)
        if view in ('back','clear'):
            self.wait_clear = False
            self.suspicion = None
        elif not self.wait_clear:
            if view == 'lit' or (self.suspicion is not None and
                    now-self.suspicion >= (self.interval if view == 'front' else self.delay)):
                self.exposed = True
                packets += self.r._notice('！火把照到你了。' if view == 'lit' else '！巡逻守卫发现了你。')
            elif self.suspicion is None:
                self.suspicion = now
                self.r.flow = (self.r.flow+1)&65535
                packets.append(build_cast_visual_probe(self.spell,self.boss['actor'],self.r.flow,
                                                      routine=0x101,caster_direction=self.direction))
                packets += self.r._notice('？守卫起疑，退到柱后或绕出视野。')
        return packets

    def contacts(self, player):
        q = self.swing
        if not self.active() or q is None or self.r.clock() < q['due']:
            return ()
        p = q['center']
        angle = math.atan2(player[1]-p[1],player[0]-p[0])
        if (player[3] == p[3] and math.dist(player[:3],p[:3]) <= 600
                and math.cos(angle-q['direction']) >= 0):
            return (self.boss['actor'],)
        return ()

    def end_swing(self, now):
        self.swings += 1
        self.swing = None
        self.next_swing = now+5

    def accepted(self, key, cast):
        q = self.swing
        if (q is None or key in q['prior'] or not cast['charged'] or not cast['accepted']
                or self.r.clock() >= q['due'] or request_target(cast['request']) != self.boss['actor']):
            return []
        from native_career_motion_owner import _catalog
        motion = _catalog()['rows'].get(key[0])
        if not motion or motion.get('kind') != 'native_rush':
            return []
        sample = self.r._sample()
        if (not sample or sample[0][3] != q['center'][3]
                or math.dist(sample[0][:3],q['center'][:3]) > 300):
            return []
        self.end_swing(self.r.clock())
        return self.r._notice('突进打断偃月刀。')

    def duel(self, player, now):
        r,b = self.r,self.boss
        if self.swing is not None:
            if now < self.swing['due']:
                return []
            packets = []
            actors = self.contacts(player)
            if actors:
                serial = self.serial
                packets = r._attack(player,environment=HazardHit(self,serial,actors,player,
                    max(1,r.store.state.powers[0][1]//2),skill_id=71280,
                    environment_note='赵允弼偃月刀正面命中按最大气血一半结算。'))
                if self.serial == serial:
                    return packets
            self.end_swing(r.clock())
            return packets
        if not b['aggro']:
            angle = math.atan2(player[1]-self.origin[1],player[0]-self.origin[0])
            if math.cos(angle-self.direction) < .5:
                return []
            return None
        if (now < self.next_swing or b['step'] or b.get('battle_sequence') or
                math.dist(b['physical'][:3],player[:3]) > 600):
            return None
        r._cancel_walk_query()
        p = b['physical']
        self.direction = math.atan2(player[1]-p[1],player[0]-p[0])
        self.swing = dict(center=p,prior=set(r.casts),due=now+2,direction=self.direction)
        return [build_npc_stop(b['actor'],b['wire'],self.direction),
                *r._notice('偃月刀起手！两秒内对他突进至三米内打断，或绕出正面六米。')]

    def can_stab(self, player, now):
        return (not self.exposed and (self.stage != 3 or not self.boss['aggro'])
                and not (self.r.intros and self.r.intros.blocked(self.stage))
                and self.sight(player,now) == 'back')

    def interact(self, command):
        r,b = self.r,self.boss
        sample = r._sample()
        if (not self.active() or not sample or command['operation'] != 'night:stab'
                or command['mechanic_token'] != self.token or command['mechanic_round'] != self.turn
                or not self.can_stab(sample[0],r.clock())):
            raise ValueError('本次暗杀窗口已关闭，请重新绕到目标背后。')
        draft = copy.deepcopy(r.store.state)
        ctx = draft.travel['instance']
        hp = ctx['hp'][str(b['actor'])]
        hp[0] = max(0,hp[0]-hp[1]//2) if self.stage == 3 else 0
        ctx['casts'] = (ctx['casts']+[f'night:{self.token}:stab'])[-256:]
        rng = copy.deepcopy(r.rng)
        if hp[0] == 0:
            prepare_death(r,draft,b,rng)
        packets = r._commit(draft)
        r.rng.setstate(rng.getstate())
        b['hp'] = tuple(hp)
        b['aggro'] = True
        packets.append(build_unit_powers(b['actor'],hp=b['hp']))
        if hp[0] == 0:
            r.next_stage = r.clock()+3
            packets.append(build_unit_dead(b['actor'],timestamp=int(time.time())))
            return packets+r._notice(b['row']['name']+'已暗杀。')
        return packets+r._notice('龙鳞刺偷袭得手，赵允弼气血减半，转入正面单挑。')

    def snapshot(self):
        if not self.active():
            return None
        sample = self.r._sample()
        if not sample:
            return None
        now = self.r.clock()
        player = sample[0]
        p = position(self.boss,now)[0]
        sites = []
        ops = []
        geometry = dict(kind='night', player=player,sites=sites,guard=p,direction=self.direction)
        if self.stage != 3:
            geometry.update(radius=self.radius,angle=self.angle,route=[self.origin,ENDS[self.stage]])
            for i,point in enumerate(self.pillars):
                sites.append(dict(key='pillar'+str(i),label='柱',position=point,radius=110,kind='column'))
            if self.stage == 2:
                sites.append(dict(key='torch',label='火把',position=self.torch(p,now),radius=1100,kind='yellow'))
            status = '！' if self.exposed else '？' if self.suspicion is not None else '巡逻'
            text = status+' · 避开红色视野，绕到背后三米内暗杀。'
            if self.stage == 2:
                text += '火把照到立即暴露。'
        elif self.swing:
            geometry.update(radius=600,angle=180)
            text = f'偃月刀还剩{max(0,self.swing["due"]-now):.1f}秒，突进打断或绕背。'
        elif self.boss['aggro']:
            text = '单挑赵允弼，三成气血及以下无法回复。'
        else:
            text = '从背后三米内使用龙鳞刺，偷袭后立即转正面单挑。'
        if self.stage != 3 or not self.boss['aggro']:
            ops.append(dict(id='night:stab',label='龙鳞刺' if self.stage==3 else '暗杀',
                            enabled=self.can_stab(player,now)))
        geometry['guidance'] = text
        return dict(token=self.token,round=self.turn,title=self.boss['row']['name'],
                    text=text,operations=ops,geometry=geometry)

    def cleanup(self):
        self.closed = True
        self.cancel_ground()
        self.swing = None
        return []
