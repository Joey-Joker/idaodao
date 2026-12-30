"""大宫主末段限时、大音希声持续伤害与超时失败。"""
import copy
from dataclasses import dataclass, replace
import math

from native_buff_protocol import build_buff_add, build_buff_remove, build_buff_update
from native_dungeon_damage import POLICY, quote_npc_attack
from native_dungeon_packets import build_npc_attack
from native_dungeon_units import position as npc_position


DURATION_MS, PULSE_MS = 60000, 1000
COUNTDOWN, AURA, DEADLINE = 57247, 57256, 57262
PULSE, WIPE = 20260438, 20260480
PULSE_RADIUS, PULSE_HEIGHT = 9999, 3000
PULSE_DAMAGE = {'nodes': {str(PULSE): {
    'fields': {'m_eLifeDamageType': 8, 'm_fLifeDamageFactor': 2.5},
    'selection': {'range': math.hypot(PULSE_RADIUS, PULSE_HEIGHT)},
}}}


def stage_rush(context, hp, maximum, now):
    saved = context['yaoyue']
    if hp == 0:
        saved.pop('rush', None)
    elif 100 * hp < 30 * maximum and 'rush' not in saved:
        saved['rush'] = dict(deadline=now + DURATION_MS, next_pulse=now + PULSE_MS, failed=False)


def validate_saved(state):
    if (type(state) is not dict or set(state) != {'deadline', 'next_pulse', 'failed'}
            or type(state['failed']) is not bool or type(state['deadline']) is not int
            or type(state['next_pulse']) is not int or state['deadline'] < DURATION_MS
            or not state['deadline'] - DURATION_MS < state['next_pulse'] <= state['deadline']):
        raise ValueError('大宫主末段计时存档不符')


@dataclass(frozen=True)
class RushPulse:
    controller: object
    due: int
    at: int
    origin: tuple

    skill_id = ordinary_skill = PULSE

    @property
    def source(self):
        return self.controller.m.boss

    @property
    def actors(self):
        return (self.controller.m.actor,)

    @property
    def receipt(self):
        rush = self.controller
        return f'yaoyue:{rush.r.instance}:{rush.m.saved["attempt"]}:rush:{self.due}'

    def validate(self):
        rush = self.controller
        state = rush.saved
        if (rush.issued is not self or not rush.m.active() or state['failed']
                or not state['next_pulse'] == self.due <= self.at < state['deadline']):
            raise ValueError('大宫主末段伤害场次或时点不符')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        caster = replace(r._npc(self.source), position=self.origin, learned_skills=(PULSE,))
        plan = quote_npc_attack(PULSE, caster, defender, policy=POLICY, rng=r.rng,
                               catalog_data=PULSE_DAMAGE, aggregate_combo=False, incoming=incoming,
                               incoming_modifiers=incoming_modifiers, now=r.clock())
        plan.update(document_receipt=self.receipt, hazard_actors=self.actors)
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('大宫主末段伤害缺少同Store回执')


class YaoyueRush:
    def __init__(self, mechanic):
        self.m, self.r = mechanic, mechanic.r
        self.layers = 0
        self.issued = None

    @property
    def saved(self):
        return self.m.saved.get('rush')

    def expired(self):
        if not self.m.active():
            return False
        state = self.saved
        return state is not None and not state['failed'] and self.m.wall_ms() >= state['deadline']

    def stage_boundary(self, context, hp):
        stage_rush(context, *hp, self.m.wall_ms())
        pulse = self.issued
        state = context['yaoyue'].get('rush')
        if (pulse is not None and state is not None and state['next_pulse'] == pulse.due
                and pulse.receipt in context['casts']):
            state['next_pulse'] += ((pulse.at - pulse.due) // PULSE_MS + 1) * PULSE_MS

    def clear(self):
        if not self.layers:
            return []
        self.layers = 0
        actor = self.m.boss['actor']
        return [build_buff_remove(actor, buff, buff) for buff in (COUNTDOWN, AURA, DEADLINE)]

    def expire(self):
        if not self.expired():
            return []
        state = self.saved
        draft = copy.deepcopy(self.r.store.state)
        current, maximum = draft.powers[0]
        draft.powers[0] = (0, maximum)
        draft.travel['instance']['yaoyue']['rush']['failed'] = True
        packets = self.r._commit(draft)
        self.r.effect.powers[0] = (0, maximum)
        boss = self.m.boss
        self.r.flow = (self.r.flow + 1) & 65535
        packets.extend(build_npc_attack(WIPE, boss['actor'], self.r.flow, routine=0x101,
            direction=boss['owned_facing_radians'], target=self.m.actor, damage=current,
            current_hp=0, maximum_hp=maximum))
        packets.extend(self.r._player_defeated())
        packets.extend(self.r._notice('末段限时已到，本轮挑战失败。'))
        self.r.emit('yaoyue_rush_expired', instance=self.r.instance, deadline_ms=state['deadline'])
        return packets

    def poll(self, point):
        state = self.saved
        if state is None:
            return []
        now = self.m.wall_ms()
        remaining = state['deadline'] - now
        if remaining <= 0:
            return self.expire()
        packets = []
        if point is not None and now >= state['next_pulse']:
            x, y, z, layer = origin = npc_position(self.m.boss, self.r.clock())[0]
            if (point[3] == layer and abs(point[2] - z) <= PULSE_HEIGHT
                    and math.hypot(point[0] - x, point[1] - y) <= PULSE_RADIUS):
                self.issued = RushPulse(self, state['next_pulse'], now, origin)
                try:
                    packets.extend(self.r._attack(point, environment=self.issued))
                finally:
                    self.issued = None
        if not self.m.active():
            return packets
        actor = self.m.boss['actor']
        layers = (remaining + 999) // 1000
        if not self.layers:
            packets += [
                build_buff_add(actor, COUNTDOWN, actor, COUNTDOWN, remaining, layers=layers),
                build_buff_add(actor, AURA, actor, AURA, remaining),
                build_buff_add(actor, DEADLINE, actor, DEADLINE, remaining),
                *self.r._notice(f'大宫主进入末段，剩余{layers}秒。'),
            ]
        elif self.layers != layers:
            packets.append(build_buff_update(actor, COUNTDOWN, COUNTDOWN, remaining, layers=layers))
        self.layers = layers
        return packets

    def snapshot(self):
        state = self.saved
        if state is None:
            return None
        return dict(state, remaining_ms=max(0, state['deadline'] - self.m.wall_ms()))
