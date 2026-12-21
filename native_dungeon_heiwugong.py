"""普通雨夜镇天牢武煞。单人队伍共用饮血解毒和三人运功。"""
import copy
from dataclasses import replace
from hashlib import sha256
import json
import math
from pathlib import Path
from uuid import uuid4

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_failure import prepare as prepare_failure, commit as commit_failure
from native_dungeon_hazard import HazardHit
from native_dungeon_reference import thresholds
from native_dungeon_yaoyue_cold import LEARN, RESCUE
from native_dungeon_zhangjing import auxiliary_node, spawn_packets
from native_raid_actor_protocol import build_stop
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe, decode_cast_request
from skill_support import build_cast_failure


SAFE = 900
ORBIT = 700
BLADE = 200
CHANNEL = 1.5
GRAB = 5
KILLER = json.loads((Path(__file__).parent/'static/dungeons/heiwugong_killer.json').read_bytes())


class Heiwugong:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        self.token = uuid4().hex
        self.serial = int(self.token, 16)
        self.closed = self.failed = False
        self.center = self.boss['spawn_physical']
        self.gate = self.boss['hp'][1]*thresholds(11512, 2)[0]//100
        self.started = self.next_grab = self.deadline = self.release = None
        self.next_damage = self.next_tick = self.immune = 0.
        self.round = self.poison = 0
        self.sick = set()
        self.seen = set()
        self.killer = self.pending = None
        self.summons = 0
        self.next_summon = 0.

    def active(self):
        r = self.r
        return (not self.closed and not self.failed and r.active() and r.document_mechanics is self
                and r.boss is self.boss and self.boss['hp'][0] > 0 and r.store.state.powers[0][0] > 0)

    def open_stage(self, job, player):
        return None, []

    def inside(self, job, player):
        return None

    def block(self, job, player, plan):
        return None

    def project(self, c):
        if c.actor_id == self.boss['actor'] and (not self.round or self.deadline is not None):
            floor = self.gate if c.hp > self.gate else 1
        elif self.killer and c.actor_id == self.killer['actor'] and c.hp > c.max_hp//5:
            floor = c.max_hp//5
        else:
            return c
        return replace(c, hp_floor=max(c.hp_floor, floor))

    def summon(self, now):
        r = self.r
        if self.killer:
            if self.killer['hp'][0]:
                return []
            if self.next_summon is None:
                self.next_summon = now+6
        if now < self.next_summon:
            return []
        if self.pending is None:
            x, y, _, layer = self.center
            point = dict(key='killer', x=x+1000, y=y, layer=layer)
            ticket = r.terrain.request(r.scene, r.mall.actor, r.context['map_id'], [point], self.boss['spawn_wire'][2])
            if ticket is not None:
                self.pending = dict(id=ticket, until=now+3, answer=None)
            return []
        q = self.pending
        if q['answer'] is None:
            q['answer'] = r.terrain.take(q['id'])
        result = q['answer']
        if result is None and now < q['until']:
            return []
        if (result is None or result['scene'] != r.scene or len(result['points']) != 1 or
                not result['points'][0]['ok'] or result['points'][0]['key'] != 'killer'):
            r.terrain.cancel_height(q['id'])
            self.pending = None
            self.next_summon = now+1
            return []
        p = result['points'][0]
        attrs = KILLER['attributes']
        hp = int(attrs['nMAX_HP'])
        key = f'killer{self.summons}'
        actor = (2 << 48) | int.from_bytes(sha256(f'{self.token}:{key}'.encode()).digest()[:6], 'big')
        spec = dict(actor=actor, key=key, kind='killer', template=KILLER['id'],
                    position=(p['x'],p['y'],p['physical_z'],p['layer']),
                    wire=(round(p['x']),round(p['y']),round(p['wire_z']),p['layer']))
        node = auxiliary_node(spec, attrs, (hp,hp), now)
        node.update(visible=True,enemy=True,control_immune=False,control_immune_source=None)
        node['row'].update(boss_id=2,name='黑街杀手·毒免')
        packets = spawn_packets(node)
        draft = copy.deepcopy(r.store.state)
        ctx = draft.travel['instance']
        if self.killer:
            old = self.killer['actor']
            ctx['hp'].pop(str(old))
            ctx['dead'].remove(old)
        ctx['hp'][str(actor)] = [hp,hp]
        r._commit(draft)
        if self.killer:
            r.dungeon_units.pop(old)
        r.dungeon_units[actor] = self.killer = node
        self.summons += 1
        self.next_summon = self.pending = None
        return packets + r._notice('黑街杀手出现。压至两成气血后用饮血击杀，可解全队毒。')

    def drinking_committed(self, hits):
        if not self.killer or not self.active():
            return []
        actor = self.killer['actor']
        for hit in hits:
            p = hit.projection
            if (hit.result['killed'] and p.stage_eligible and p.force_crit
                    and p.original.target.actor_id == actor and actor in self.r.context['dead']):
                self.sick.clear()
                self.poison = 0
                self.immune = self.r.clock()+8
                return self.r._notice('饮血成功，全队解毒并免毒八秒。')
        return []

    def orbit(self, angle):
        x, y, z, layer = self.center
        return (x+ORBIT*math.cos(angle), y+ORBIT*math.sin(angle), z, layer)

    def wheel(self, now):
        return self.orbit((now-self.started)*math.tau/16)

    def contacts(self, player):
        now = self.r.clock()
        if (not self.active() or self.deadline is not None or now < max(self.immune, self.next_damage)
                or player[3] != self.center[3] or abs(player[2]-self.center[2]) > 300):
            return ()
        if (math.dist(player[:2],self.center[:2]) > SAFE
                or math.dist(player[:2],self.wheel(now)[:2]) <= BLADE):
            return (self.boss['actor'],)
        return ()

    def pulse(self, point, now):
        if now < max(self.next_tick, self.immune):
            return []
        wheel = self.wheel(now)
        touched = {i for i in range(4) if math.dist(wheel[:2], self.orbit(i*math.pi/2)[:2]) <= BLADE}
        packets = []
        actors = self.contacts(point)
        if actors:
            serial = self.serial
            percent = min(15, 3*(self.poison+1))
            damage = max(1, self.r.store.state.powers[0][1]*percent//100)
            packets = self.r._attack(point, environment=HazardHit(
                self, serial, actors, point, damage, skill_id=78720,
                environment_note='轮回之眼圈外或接触旋转飞轮，每层扣3%最大气血，单次上限15%。'))
            if self.serial == serial:
                return packets
            self.poison += 1
            packets.extend(self.r._notice(f'蜈蚣毒{self.poison}层，进入白圈、避开飞轮。'))
        self.sick.update(touched)
        self.next_tick = now+1
        return packets

    def can_rescue(self):
        return (self.active() and self.deadline is not None and self.release is None
                and self.r.clock()+CHANNEL <= self.deadline and len(self.sick) <= 1)

    def rescue(self):
        draft = copy.deepcopy(self.r.store.state)
        ctx = draft.travel['instance']
        receipt = f'heiwugong:{self.token}:rescue:{self.round}'
        ctx['casts'] = (ctx['casts']+[receipt])[-256:]
        packets = self.r._commit(draft)
        self.release = self.r.clock()+CHANNEL
        return packets + self.r._notice('三名未中毒的同伴正在运功解救。')

    def interact(self, command):
        if (command['operation'] != 'heiwugong:rescue' or command['mechanic_token'] != self.token
                or command['mechanic_round'] != self.round or not self.can_rescue()):
            raise ValueError('锁喉已结束、正在运功或未中毒同伴不足三名')
        return self.rescue()

    def request(self, inner):
        actor = self.r.mall.actor
        if int.from_bytes(inner[16:24], 'big') != actor:
            return []
        flow = int.from_bytes(inner[36:38], 'big')
        if flow in self.seen:
            return []
        failure = [build_cast_failure(RESCUE, flow)]
        try:
            cast = decode_cast_request(inner)
        except ValueError:
            return failure
        target = int(cast['target_raw'],16) if cast['target_type'] in (1,5) else 0
        if (not self.can_rescue() or cast['sequence_id'] not in (0, RESCUE)
                or cast['target_type'] not in (0,1,3,5,6) or cast['interact_positions']
                or cast['selected_target_id'] not in (0,actor) or target not in (0,actor)
                or not math.isfinite(cast['caster_direction']) or not math.isfinite(cast['caster_level_direction'])):
            return failure
        visual = build_cast_visual_probe(RESCUE, actor, flow, routine=0x101,
                                         caster_direction=cast['caster_direction'], target=actor)
        packets = self.rescue()
        self.seen.add(flow)
        return [visual,*packets]

    def release_skill(self):
        if self.deadline is None:
            return []
        self.deadline = self.release = None
        return [build_skill_change(RESCUE, forget=True, source_type=1),
                build_buff_remove(self.r.mall.actor, LEARN, LEARN)]

    def lock(self, now, wire):
        r = self.r
        r._cancel_walk_query()
        packets = r._interrupt_boss_stage(self.boss,now)
        self.round += 1
        self.deadline = now+GRAB
        packets.extend([build_stop(r.mall.actor, tuple(round(v) for v in wire), 0.),
                        build_skill_change(RESCUE, forget=False, source_type=1),
                        build_buff_add(r.mall.actor, LEARN, r.mall.actor, LEARN, GRAB*1000)])
        return packets + r._notice(f'蜈蚣锁喉！未中毒同伴{4-len(self.sick)}人，按 F 呼叫三人运功。')

    def locked(self):
        if not self.active():
            return self.release_skill()
        now = self.r.clock()
        if self.release is not None:
            if now < self.release:
                return []
            self.next_grab = now+14
            return self.release_skill()+self.r._notice('锁喉已解除。')
        if now < self.deadline:
            return []
        reason = '未中毒同伴不足三名' if len(self.sick)>1 else '未及时运功'
        failure = prepare_failure(self.r, self, f'heiwugong:{self.token}:failure:{self.round}',
                                  '蜈蚣锁喉，'+reason)
        return commit_failure(failure) + self.release_skill()

    def poll(self):
        if self.deadline is not None:
            return self.locked()
        if not self.active() or not self.boss['aggro']:
            return []
        sample = self.r._sample()
        if sample is None:
            return []
        now = self.r.clock()
        if self.started is None:
            self.started = now
        if self.boss['hp'][0] <= self.gate and self.next_grab is None:
            self.next_grab = now+3
        if self.next_grab is not None and now >= self.next_grab:
            return self.lock(now, sample[1])
        packets = self.summon(now)
        return packets or self.pulse(sample[0], now)

    def snapshot(self):
        if not self.active() or self.started is None:
            return None
        now = self.r.clock()
        text = f'蜈蚣毒{self.poison}层，未中毒同伴{4-len(self.sick)}/4人。'
        ops = []
        if self.deadline is not None:
            if self.release is not None:
                text += f'同伴运功中，还剩{max(0,self.release-now):.1f}秒。'
            else:
                text += f'锁喉还剩{max(0,self.deadline-now):.1f}秒。按 F 需三人运功1.5秒。'
            ops.append(dict(id='heiwugong:rescue', label='呼叫三人运功', enabled=self.can_rescue()))
        else:
            if self.next_grab is not None:
                text += f'下次锁喉还剩{max(0,self.next_grab-now):.1f}秒。'
            text += '站进白圈并绕开飞轮，饮血击杀黑街杀手为全队解毒。'
        if now < self.immune:
            text += f'免毒还剩{self.immune-now:.1f}秒。'
        sample = self.r._sample()
        geometry = None
        if sample:
            sites = [dict(key='eye',label='白圈',position=self.center,radius=SAFE,kind='column'),
                     dict(key='wheel',label='飞轮',position=self.wheel(now),radius=BLADE,kind='red')]
            for i in range(4):
                sites.append(dict(key=f'peer{i}', label=f'同伴{i+1}', position=self.orbit(i*math.pi/2),
                                  radius=95, kind='red' if i in self.sick else 'green'))
            if self.killer and self.killer['hp'][0]:
                sites.append(dict(key='killer', label='毒免', position=self.killer['physical'],
                                  radius=100,kind='yellow'))
            geometry = dict(kind='heiwugong',player=sample[0],sites=sites,guidance=text)
        return dict(token=self.token,round=self.round,title='武煞·黑蜈蚣',text=text,
                    geometry=geometry,operations=ops)

    def cleanup(self, *, send_leave=True):
        self.closed = True
        packets = self.release_skill()
        if self.pending is not None and self.pending['answer'] is None:
            self.r.terrain.cancel_height(self.pending['id'])
        self.pending = None
        if self.killer and self.killer['visible']:
            if send_leave:
                packets.append(build_npc_leave(self.killer['actor']))
            self.killer['visible'] = False
        return packets
