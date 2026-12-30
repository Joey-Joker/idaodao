"""大宫主一阶段烬梦引、主动解控与落点爆炸。"""
from dataclasses import dataclass, replace
import hashlib
import math

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_damage import POLICY, quote_npc_attack
from native_raid_actor_protocol import build_stop
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe


JINDREAM, BLAST, GENERATOR = 20260406, 20260407, 20260422
BIND, MARKER_BUFF, MARKER_NPC = 57201, 57211, 20260203
WINDUP_MS, COOLDOWN_MS, BLAST_MS = 2000, 40000, 3000
RADIUS, BLAST_RADIUS, HEIGHT = 9999, 500, 3000
OPTION = dict(skill_id=JINDREAM, minimum_range=0, maximum_range=math.hypot(RADIUS, HEIGHT),
              cooldown_ms=COOLDOWN_MS,
              stages=(dict(skill_id=JINDREAM, cast_ms=WINDUP_MS, damaging=False),))
BLAST_DAMAGE = {'nodes': {str(BLAST): {
    'fields': {'m_eLifeDamageType': 8, 'm_fLifeDamageFactor': 24.0},
    'selection': {'range': math.hypot(BLAST_RADIUS, HEIGHT)},
}}}


def in_circle(origin, point, radius):
    return (origin[3] == point[3] and abs(origin[2] - point[2]) <= HEIGHT
            and math.hypot(origin[0] - point[0], origin[1] - point[1]) <= radius)


@dataclass(frozen=True)
class JindreamBlast:
    controller: object
    actor: int
    flow: int
    origin: tuple
    opened_at: float
    deadline: float

    skill_id = ordinary_skill = BLAST

    @property
    def source(self):
        return self.controller.m.boss

    @property
    def actors(self):
        return (self.actor,)

    @property
    def receipt(self):
        return f'yaoyue:{self.controller.r.instance}:{self.actor}:jindream'

    def validate(self):
        frost = self.controller
        if frost.blast is not self or not frost.m.active() or frost.r.clock() < self.deadline:
            raise ValueError('烬梦引爆炸与当前场次或时点不符')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        caster = replace(r._npc(self.source), position=self.origin, learned_skills=(BLAST,))
        plan = quote_npc_attack(BLAST, caster, defender, policy=POLICY, rng=r.rng,
                               catalog_data=BLAST_DAMAGE, aggregate_combo=False, incoming=incoming,
                               incoming_modifiers=incoming_modifiers, now=r.clock())
        plan.update(document_receipt=self.receipt, hazard_actors=self.actors)
        return plan

    def committed(self):
        frost = self.controller
        if self.receipt not in frost.r.context['casts']:
            raise ValueError('烬梦引爆炸缺少同Store回执')
        frost.fired = True


class YaoyueFrost:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r
        self.blast = None
        self.frozen = False
        self.fired = False

    def apply(self, point, now):
        if self.blast is not None or not in_circle(self.m.boss['physical'], point, RADIUS):
            return []
        sample = self.r._sample()
        if sample is None:
            return []
        from native_dungeon_control import incoming_control_prevented
        r, boss = self.r, self.m.boss['actor']
        serial = f'yaoyue:{r.instance}:{self.m.saved["attempt"]}:jindream:{self.m.wall_ms()}'
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(serial.encode()).digest()[:6], 'big')
        wire = tuple(round(v) for v in sample[1])
        r.flow = (r.flow + 1) & 65535
        generator_flow = r.flow
        r.flow = (r.flow + 1) & 65535
        self.blast = blast = JindreamBlast(self, actor, r.flow, point, now, now + BLAST_MS / 1000)
        self.fired = False
        self.frozen = not incoming_control_prevented(r, r.c.active[0].entry_skills, None, now)
        packets = [build_cast_visual_probe(GENERATOR, boss, generator_flow, routine=0x101),
                   build_npc_spawn(NpcSpawn(actor, MARKER_NPC, *wire[:3], layer=wire[3], level=155)),
                   build_buff_add(actor, MARKER_BUFF, boss, MARKER_BUFF, BLAST_MS),
                   build_cast_visual_probe(BLAST, actor, blast.flow, routine=0x21)]
        if self.frozen:
            target = self.m.actor
            packets += [build_stop(target, wire, 0.), build_buff_add(target, BIND, boss, BIND, BLAST_MS),
                        *r._notice('烬梦引定身，使用解控后离开脚下爆炸范围。')]
        return packets

    def bound(self):
        return (self.frozen and self.m.active()
                and (self.r.clock() < self.blast.deadline or self.r._sample() is not None))

    def escape_skill(self, skill):
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        return skill in ESCAPES or input_owned(self.r.c.active[0].entry_skills, skill)

    def accepted(self, key, cast):
        blast = self.blast
        if (not self.bound() or not self.escape_skill(key[0])
                or (cast['instance'], cast['scene']) != (self.r.instance, self.r.scene)
                or not blast.opened_at <= cast['created'] <= self.r.clock() < blast.deadline):
            return []
        return self.release()

    def release(self):
        if not self.frozen:
            return []
        self.frozen = False
        return [build_buff_remove(self.m.actor, BIND, BIND)]

    def clear(self):
        blast = self.blast
        if blast is None:
            return []
        self.blast = None
        return [*self.release(), build_cast_visual_probe(BLAST, blast.actor, blast.flow,
                  routine=0x400 if self.fired else 0x200), build_npc_leave(blast.actor)]

    def poll(self, point):
        blast = self.blast
        if blast is None or point is None or self.r.clock() < blast.deadline:
            return []
        packets = []
        if in_circle(blast.origin, point, BLAST_RADIUS):
            packets.extend(self.r._attack(point, environment=blast))
        if self.blast is None:  # 爆炸致死时，倒地路径已清理机关。
            return packets
        if not self.fired:
            packets.append(build_cast_visual_probe(BLAST, blast.actor, blast.flow, routine=0x101))
            self.fired = True
        return packets + self.clear()
