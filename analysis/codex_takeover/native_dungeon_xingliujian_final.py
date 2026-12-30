"""星流剑第四阶段的原读条与击飞。"""
import math

from native_all_dungeon_attacks import inside_npc_shape, windup_shape
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_xingliujian_shadow import THRESHOLDS
from skill_protocol import build_cast_visual_probe


RUPTURE = 20262018
RUPTURE_MS = 8000
ARMOR = (1002, 59054)
SUPPRESSION = 1005
CONTROL = '星陨碎空压制'
HITUP_DISTANCE, HITUP_MS = -1500, 1500
FAN, FAN_CHILDREN = 20262050, (20262004, 20262006, 20262011)
FAN_RANGE, FAN_HEIGHT = 2500, 3000
FAN_OPTION = dict(skill_id=FAN, minimum_range=0, maximum_range=FAN_RANGE, cooldown_ms=20000,
                  stages=(dict(skill_id=FAN, cast_ms=3000, damaging=True),))
FAN_DIRECTIONS = dict(zip(FAN_CHILDREN, (90, 270, 0)))
FAN_NODES = {str(sid): dict(id=sid, behavior_id=sid, fixed_categories=[9],
                fields=dict(m_eLifeDamageType=3, m_fLifeDamageFactor=24.),
                selection=dict(range=math.hypot(FAN_RANGE, FAN_HEIGHT))) for sid in FAN_CHILDREN}
RUPTURE_OPTION = dict(skill_id=RUPTURE, minimum_range=0, maximum_range=6000, cooldown_ms=30000,
                      stages=(dict(skill_id=RUPTURE, cast_ms=RUPTURE_MS, damaging=False),))
LAST_ATTACKS = (20262016, 20262008, 20262002)


class XingFinale:
    def __init__(self, owner):
        self.owner, self.r, self.boss = owner, owner.r, owner.boss
        self.entered = self.ground = None
        self.suppression = False

    def active(self):
        shadow = self.owner.shadow.state
        return shadow is not None and shadow['tier'] == len(THRESHOLDS)

    def rotation_open(self):
        return self.entered is not None and self.r.clock() >= self.entered + 10

    def rupture_ready(self):
        return self.r.clock() >= self.boss['skill_ready'].get(RUPTURE, 0)

    def charging(self):
        job = self.boss.get('battle_sequence')
        return job is not None and job['root'] == RUPTURE and job['open'] and self.r.clock() < self.boss['next_attack']

    def choices(self, choices):
        if self.rupture_ready():
            return [RUPTURE_OPTION]
        if not self.rotation_open():
            return []
        available = {choice['skill_id']: choice for choice in choices}
        sid0, sid1, sid2 = LAST_ATTACKS
        return [available[sid0], available[sid1], FAN_OPTION, available[sid2]]

    def select_fan(self, job):
        draw = self.r.rng.randint(0, 100)
        skill = FAN_CHILDREN[0 if draw <= 33 else 1 if draw <= 66 else 2]
        job['stages'] = (dict(job['stages'][0], skill_id=skill),)

    def inside_fan(self, job, position):
        sid = job['stages'][job['index']]['skill_id']
        shape = dict(modelType=3, range=FAN_RANGE, height=FAN_HEIGHT, angle=180, distanceOffset=0,
                     directionOffset=FAN_DIRECTIONS[sid])
        return inside_npc_shape(shape, self.boss['physical'], position, job['direction'])

    def poll(self):
        if self.entered is None and self.active():
            self.entered = self.r.clock()
        control = self.r.document_control
        if self.suppression and (control.label != CONTROL or self.r.clock() >= control.stagger_until):
            self.suppression = False
            return [build_buff_remove(self.r.mall.actor, SUPPRESSION, SUPPRESSION)]
        return []

    def open_cast(self):
        actor = self.boss['actor']
        return [build_buff_add(actor, buff, actor, buff, RUPTURE_MS) for buff in ARMOR]

    def close_cast(self):
        if self.ground is not None:
            self.r.terrain.cancel_height(self.ground['ticket'])
            self.ground = None
        return [build_buff_remove(self.boss['actor'], buff, buff) for buff in ARMOR]

    def cleanup(self):
        if not self.suppression:
            return []
        self.suppression = False
        return [build_buff_remove(self.r.mall.actor, SUPPRESSION, SUPPRESSION)]

    def hitup_path(self, direction, now):
        from native_dungeon_control import AwaitGround

        r = self.r
        sample = r._sample()
        if sample is None:
            raise AwaitGround()
        begin, wire = sample
        if self.ground is None:
            points = [dict(key=f'xing-rupture:{i}', x=round(begin[0] + math.cos(direction) * HITUP_DISTANCE * i / 3),
                           y=round(begin[1] + math.sin(direction) * HITUP_DISTANCE * i / 3), layer=begin[3])
                      for i in range(1, 4)]
            ticket = r.terrain.request(r.scene, r.mall.actor, r.context['map_id'], points, wire[2])
            if ticket is None:
                return ()
            self.ground = dict(ticket=ticket, begin=begin, deadline=now + 1.5, points=points)
            raise AwaitGround()
        request = self.ground
        reply = r.terrain.take(request['ticket'])
        if reply is None and now < request['deadline']:
            raise AwaitGround()
        if (reply is None or str(reply.get('scene')) != str(r.scene) or request['begin'][3] != begin[3]
                or math.dist(request['begin'][:3], begin[:3]) > 60):
            return ()
        rows = {p['key']: p for p in reply['points'] if p['ok']}
        path, z = [tuple(round(v) for v in wire)], begin[2]
        for q in request['points']:
            row = rows.get(q['key'])
            if (row is None or (row['x'], row['y'], row['layer']) != (q['x'], q['y'], q['layer'])
                    or not 0 <= row['wire_z'] < 2**24 or abs(row['physical_z'] - z) > 80):
                return ()
            path.append((row['x'], row['y'], row['wire_z'], row['layer']))
            z = row['physical_z']
        return tuple(path)

    def release(self, job, position, now, phase, *, only_effect):
        from native_dungeon_control import HitControl, incoming_control_prevented

        r, actor = self.r, self.boss['actor']
        direction = job['direction']
        inside = inside_npc_shape(windup_shape(RUPTURE), self.boss['physical'], position, direction)
        hit = not only_effect and inside and not incoming_control_prevented(r, r.c.active[0].entry_skills, None, now)
        path = self.hitup_path(direction, now) if hit else ()
        r.flow = (r.flow + 1) & 65535
        packets = [build_cast_visual_probe(RUPTURE, actor, r.flow, routine=0x101,
                                          caster_direction=direction, target=r.mall.actor if hit else None)]
        if hit:
            control = r.document_control
            key = r.instance, id(self.boss), RUPTURE, r.flow
            proposal = HitControl(control, key, 0, HITUP_MS / 1000, path, direction, CONTROL)
            packets = proposal.feedback(packets)
            packets.extend(control.installed(proposal))
            packets.append(build_buff_add(r.mall.actor, SUPPRESSION, actor, SUPPRESSION, HITUP_MS))
            self.suppression = True
        return [*r._finish_boss_stage(self.boss, job, now, phase), *self.close_cast(), *packets]
