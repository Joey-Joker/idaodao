"""移花接玉的原分身和本体招式。格挡以该场已报价并写入的真实命中为准。"""
import copy
from functools import lru_cache
import math
from xml.etree import ElementTree
from pathlib import Path

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_huawuque_final import BURSTS, CROSS, CUE, LEAVES, SECTORS, STUN_LABEL, TRIPLE, WuquePatterns
from native_dungeon_huawuque_realm import near
from native_dungeon_units import position as unit_position


TEMPLATES = {202581: (20260327, 20260328), 202582: (20260306, 20260307, 20260308, 20260309, 20260310)}
OFFSETS = {20260327: 2256525628, 20260328: 2256534138, 20260306: 2256350550, 20260307: 2256359050,
           20260308: 2256367550, 20260309: 2256376050, 20260310: 2256384550}
CENTERS = {202581: (59696, 139062), 202582: (59706, 139057)}
MARK_SKILLS = {202581: 20261601, 202582: 20261533}
REAR_SENSORS = {202581: 58590, 202582: 58541}
CLONE_ATTIRE, FLUTE_BORN, NPC_MARK, PLAYER_MARK = 58501, 58583, 58518, 58517
FOLLOW_SPEED = 200
LANDING, COUNTER_ENTRY, COUNTER_HIT, WEAK_CAST = 20261562, 20261530, 20261531, 20261565
GUARD_PROMPT, GUARD_BLOCKED, GUARD_RETALIATE = 58514, 58515, 58516
GUARD_MS, COUNTER_MS, LANDING_MS = 3000, 1000, 1000
CYCLE_MS, ROUND_READY = 60100, 4000
ROTATION = {TRIPLE: (6000, 40000), CUE: (15000, 15000), SECTORS: (10000, 30000), CROSS: (10000, 30000)}
EMPTY = dict(ready={}, burst=None, guard_round=0, counter=0, landed=False)
SOURCE_DIR = Path(__file__).parent / 'static/dungeons/reference_mechanics/yihua_huawuque_source_draft_20261201/original'


@lru_cache(maxsize=len(OFFSETS))
def clone_attributes(template):
    path = SOURCE_DIR / f'npc_{template}_{OFFSETS[template]}.xml'
    return ElementTree.fromstring(path.read_bytes().split(b'>', 1)[0] + b'/>').attrib


def validate_saved(phase):
    state = phase['combat']
    if (type(state) is not dict or set(state) != set(EMPTY) or type(state['ready']) is not dict
            or any(k not in map(str, ROTATION) or type(t) is not int or t < phase['entered']
                   for k, t in state['ready'].items())
            or type(state['landed']) is not bool or type(state['guard_round']) is not int
            or not 0 <= state['guard_round'] <= phase['serial'] or type(state['counter']) is not int
            or state['counter'] and (state['guard_round'] != phase['serial'] or not state['guard_round']
                                     or state['counter'] < phase['entered'] + COUNTER_MS)):
        raise ValueError('无缺公子分身阶段本体招式存档不符')
    b = state['burst']
    if b is not None and (type(b) is not dict or set(b) != {'root', 'at', 'direction', 'step'}
            or type(b['root']) is not int or b['root'] not in BURSTS or type(b['at']) is not int
            or b['at'] < phase['entered'] or type(b['direction']) not in (int, float) or not math.isfinite(b['direction'])
            or type(b['step']) is not int or not 0 <= b['step'] < len(BURSTS[b['root']])):
        raise ValueError('无缺公子分身阶段读条存档不符')


class WuqueMiddle(WuquePatterns):
    stage_name = 'middle'

    def __init__(self, mechanic):
        super().__init__(mechanic)
        self.guard_shown = False
        self.counter_flow = None
        self.marked = set()

    @property
    def saved(self):
        return self.m.saved.get('combat', EMPTY)

    @property
    def since(self):
        return self.m.saved['entered']

    def active(self):
        return self.m.saved is not None and self.m.active()

    def draft(self):
        draft = copy.deepcopy(self.r.store.state)
        return draft, draft.travel['instance']['huawuque'].setdefault('combat', copy.deepcopy(EMPTY))

    def guard_until(self, phase):
        return phase['next_wave'] - CYCLE_MS + GUARD_MS if phase['waves'] else 0

    def stage_block(self, draft, plan):
        phase = draft.travel['instance'].get('huawuque')
        if (phase is None or plan['caster'] != self.m.actor or plan['target'] != self.boss['actor']
                or not any(h['hit'] and h['blocked'] for h in plan['hits'])):
            return
        now = self.m.wall_ms()
        until = self.guard_until(phase)
        if not until - GUARD_MS <= now < until:
            return
        combat = phase.setdefault('combat', copy.deepcopy(EMPTY))
        if combat['guard_round'] != phase['serial']:
            combat.update(guard_round=phase['serial'], counter=now + COUNTER_MS)

    def stage_hit(self, draft, hit, control):
        combat = draft.travel['instance']['huawuque'].setdefault('combat', copy.deepcopy(EMPTY))
        if hit.skill_id == LANDING:
            combat['landed'] = True
        elif hit.skill_id == COUNTER_HIT:
            combat['counter'] = 0
        else:
            self.advance_burst(combat)

    def holding(self):
        return self.active() and (self.saved['burst'] is not None or self.saved['counter'] > 0
                                  or self.m.wall_ms() < self.guard_until(self.m.saved))

    def clone_marks(self):
        actor = self.m.actor
        live = {slot for _, slot in self.m.nodes}
        packets = [build_buff_remove(actor, PLAYER_MARK + 2 * s, PLAYER_MARK + 2 * s) for s in sorted(self.marked - live)]
        for slot in sorted(live - self.marked):
            buff = PLAYER_MARK + 2 * slot
            packets.append(self.m.cast_visual(MARK_SKILLS[self.m.mid] + slot, self.boss['actor'], target=actor))
            packets.append(build_buff_add(actor, buff, self.boss['actor'], buff, 0, run_forever=True))
        self.marked = live
        return packets

    def guard_flags(self, now):
        up = now < self.guard_until(self.m.saved)
        if self.guard_shown == up:
            return []
        self.guard_shown = up
        actor = self.boss['actor']
        if not up:
            return [build_buff_remove(actor, GUARD_PROMPT, GUARD_PROMPT)]
        return [self.m.cast_visual(COUNTER_ENTRY, actor), build_buff_add(actor, GUARD_PROMPT, actor, GUARD_PROMPT,
                                                                 self.guard_until(self.m.saved) - now)]

    def landing(self, now, point):
        due = self.since + LANDING_MS
        if now < due:
            return []
        if now < self.since + ROUND_READY and point is not None and near(self.boss['physical'], point, 300, 5000):
            packets = self.hit(self.boss, LANDING, due, point, self.boss['owned_facing_radians'])
            if packets or not self.active() or self.saved['landed']:
                return packets
        draft, state = self.draft()
        state['landed'] = True
        return self.r._commit(draft)

    def return_counter(self, now, point):
        due = self.saved['counter']
        actor = self.boss['actor']
        if now < due:
            if self.counter_flow is not None:
                return []
            direction = self.boss['owned_facing_radians']
            packets = [self.stop_boss(direction),
                       build_buff_add(actor, GUARD_BLOCKED, actor, GUARD_BLOCKED, due - now),
                       build_buff_add(actor, GUARD_RETALIATE, actor, GUARD_RETALIATE, due - now),
                       self.m.cast_visual(COUNTER_HIT, actor, routine=0x21, direction=direction)]
            self.counter_flow = self.r.flow
            return packets
        if point is not None and now <= due + 500 and near(self.boss['physical'], point, 3000, 5000):
            packets = self.hit(self.boss, COUNTER_HIT, due, point, self.boss['owned_facing_radians'])
            if not self.active():
                return packets
            if self.saved['counter']:
                return packets
        else:
            draft, state = self.draft()
            state['counter'] = 0
            packets = self.r._commit(draft)
        return packets + self.finish_counter(0x400)

    def finish_counter(self, routine):
        if self.counter_flow is None:
            return []
        flow, self.counter_flow = self.counter_flow, None
        actor = self.boss['actor']
        return [self.m.cast_visual(COUNTER_HIT, actor, routine=routine, flow=flow),
                build_buff_remove(actor, GUARD_BLOCKED, GUARD_BLOCKED),
                build_buff_remove(actor, GUARD_RETALIATE, GUARD_RETALIATE)]

    def start(self, root, now, point):
        x, y, _, _ = unit_position(self.boss, self.r.clock())[0]
        direction = math.atan2(point[1] - y, point[0] - x)
        draft, combat = self.draft()
        combat['ready'][str(root)] = now + ROTATION[root][1]
        if root in BURSTS:
            combat['burst'] = dict(root=root, at=now, step=0, direction=direction)
        packets = self.r._commit(draft)
        if root in BURSTS:
            packets.append(self.stop_boss(direction))
        return packets + [self.m.cast_visual(root, self.boss['actor'], direction=direction)]

    def flags(self, now):
        return self.sync_buffs({}, now)

    def poll(self, now, point):
        if not self.active():
            return []
        s = self.m.saved
        combat = self.saved
        packets = self.guard_flags(now)
        if packets:
            return packets + self.flags(now)
        if not combat['landed'] and now >= self.since + LANDING_MS:
            return self.landing(now, point) + self.flags(now)
        if combat['counter']:
            return self.return_counter(now, point) + self.flags(now)
        if now < s['weak_until']:
            return self.cancel_burst() + self.flags(now)
        if combat['burst'] is not None:
            return self.burst(now, point) + self.flags(now)
        if point is not None and s['serial'] and now >= self.guard_until(s) and self.boss['aggro'] and 'battle_sequence' not in self.boss:
            entry = self.r.c.active[0].entry_skills
            if (not (entry and entry.controlled(self.boss['actor'], include_npc_suppression=False))
                    and near(self.boss['physical'], point, 6600, 5000)):
                for root, (offset, _) in ROTATION.items():
                    if now >= combat['ready'].get(str(root), self.since + offset):
                        return self.start(root, now, point) + self.flags(now)
        return self.flags(now)

    def clear(self):
        actor = self.boss['actor']
        if self.stun_shown and self.r.document_control.label == STUN_LABEL:
            self.r.document_control.clear()
        packets = self.cancel_burst() + self.finish_counter(0x200) + self.sync_buffs({}, self.m.wall_ms(), clear=True)
        if self.guard_shown:
            packets.append(build_buff_remove(actor, GUARD_PROMPT, GUARD_PROMPT))
            self.guard_shown = False
        packets.extend(build_buff_remove(self.m.actor, PLAYER_MARK + 2 * s, PLAYER_MARK + 2 * s) for s in sorted(self.marked))
        self.marked.clear()
        return packets
