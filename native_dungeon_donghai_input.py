"""东海会四盟的显形和静心凝神。临时技能和浏览器共用同一次机关结算。"""
import hashlib
import math

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe, decode_cast_request
from skill_support import build_cast_failure

REVEAL = 109056
MEDITATE = 109277
SKILLS = {REVEAL: (31012, 'reveal'), MEDITATE: (31213, 'meditate')}


def current(runtime):
    from native_dungeon_liyutang import Liyutang
    from native_dungeon_yezhiqiu import Yezhiqiu
    m = runtime.document_mechanics if runtime is not None else None
    return m if type(m) in (Liyutang, Yezhiqiu) else None


def handle_request(coordinator, mid, inner):
    if mid != 0x172 or len(inner) < 39:
        return None
    skill = int.from_bytes(inner[32:36], 'big')
    if skill not in SKILLS:
        return None
    m = current(coordinator.dungeon)
    if m is None or m.native.skill != skill:
        return [build_cast_failure(skill, int.from_bytes(inner[36:38], 'big'))]
    return m.native.request(inner)


class DonghaiInput:
    def __init__(self, mechanic, skill):
        self.m = mechanic
        self.actor = mechanic.r.mall.actor
        self.skill = skill
        self.buff, self.operation = SKILLS[skill]
        self.granted = False
        self.targets = {}
        self.cast = None
        self.commands = set()

    def end_cast(self):
        if self.cast is None:
            return []
        flow, direction, channel = self.cast
        self.cast = None
        return [build_cast_visual_probe(self.skill, self.actor, flow, routine=0x400 if channel['completed'] else 0x200,
                                        caster_direction=direction)]

    def clear(self):
        packets = self.end_cast()
        if self.granted:
            packets += [build_buff_remove(self.actor, self.buff, self.buff),
                        build_skill_change(self.skill, forget=True, source_type=1)]
            self.granted = False
        for actor, node in self.targets.items():
            packets.append(build_buff_remove(actor, 31017, 31017))
            if not node['visible']:
                packets.append(build_npc_leave(actor))
        self.targets.clear()
        return packets

    def sync(self):
        m = self.m
        if not m.active():
            return self.clear()
        packets = []
        if self.cast is not None and self.cast[2] is not m.meditation:
            packets += self.end_cast()
        if self.skill == REVEAL:
            if not m.ground or m.mode != 'reveal':
                return packets + self.clear()
            remaining = math.ceil((m.reveal['due'] - m.r.clock()) * 1000)
            if remaining <= 0:
                return packets + self.clear()
            if not self.granted:
                sample = m.r._sample()
                if sample is None or not m._reveal_position_valid(sample[0]) or m._controlled():
                    return packets
        else:
            if m.meditation is not None:
                return packets
            sample = m.r._sample() if m.moon_marker else None
            if sample is None or not m.can_meditate(sample[0]):
                return packets + self.clear()
            remaining = 0
        if self.granted:
            return packets
        packets += [build_skill_change(self.skill, forget=False, source_type=1),
                    build_buff_add(self.actor, self.buff, self.actor, self.buff, remaining, run_forever=not remaining)]
        self.granted = True
        if self.skill == REVEAL:
            # 31012 允许看见带 31017 的目标。交互成功前，战斗系统仍拒绝对潜行目标造成伤害。
            for node in (m.elite, m.boss):
                if node is not None and node['hp'][0] > 0 and not node['visible']:
                    actor = node['actor']
                    self.targets[actor] = node
                    packets += [m._spawn(node), build_buff_add(actor, 31017, actor, 31017, remaining)]
        return packets

    def request(self, inner):
        if int.from_bytes(inner[16:24], 'big') != self.actor:
            return []
        flow = int.from_bytes(inner[36:38], 'big')
        failure = [build_cast_failure(self.skill, flow)]
        try:
            req = decode_cast_request(inner)
        except ValueError:
            return failure
        m = self.m
        cid = hashlib.sha256(m.token.encode() + inner).hexdigest()[:32]
        if cid in self.commands:
            return []
        if (not self.granted or req['sequence_id'] not in (0, self.skill)
                or req['target_type'] not in (0, 1, 3, 5, 6) or req['interact_positions']
                or not math.isfinite(req['caster_direction']) or not math.isfinite(req['caster_level_direction'])):
            return failure
        view = m.state()
        if view is None or not any(o['id'] == self.operation and o['enabled'] for o in view['operations']):
            return failure + self.sync()
        explicit = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
        target = None
        if self.skill == REVEAL:
            target = explicit or req['selected_target_id']
            if not target and self.targets:
                target = next(iter(self.targets))
            if target not in self.targets or self.targets[target]['hp'][0] <= 0 or req['selected_target_id'] not in (0, target):
                return failure
        elif explicit not in (0, self.actor, m.moon_marker['actor']):
            return failure

        packets = m.interact(self.operation, m.token, view['round'], cid, native=True)
        self.commands.add(cid)
        direction = req['caster_direction']
        if self.skill == MEDITATE:
            packets += self.end_cast()
            self.cast = (flow, direction, m.meditation)
        packets.append(build_cast_visual_probe(self.skill, self.actor, flow, routine=0x100 if self.cast else 0x101,
                                               caster_direction=direction, target=target))
        packets += self.sync()
        if self.skill == REVEAL:
            packets.append(build_buff_add(target, 31013, self.actor, 31013, 5000))
        return packets
