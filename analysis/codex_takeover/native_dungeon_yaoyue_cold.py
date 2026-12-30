"""寒冰刺骨与单人耗血解冻。明玉内劲保持独立的五层属性减益。"""
import copy

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_packets import build_unit_powers
from native_raid_actor_protocol import build_stop
from native_skill_cooldowns import build_skill_cooldown


FREEZE, RESCUE, LEARN = 57245, 20260431, 57230
LIMIT, FREEZE_MS, RESCUE_CD = 6, 5000, 5000


def validate_saved(s):
    if (type(s) is not dict or set(s) != {'layers', 'until', 'ready'}
            or any(type(v) is not int or v < 0 for v in s.values())
            or s['layers'] > LIMIT or (s['layers'] == LIMIT) != bool(s['until'])):
        raise ValueError('寒冰刺骨层数或解冻时刻不符')


class BitingCold:
    def __init__(self, m):
        self.m = m
        self.shown = 0

    @property
    def saved(self):
        return self.m.saved.get('cold')

    def frozen(self):
        return bool(self.m.active() and self.saved and self.m.wall_ms() < self.saved['until'])

    def stage_hit(self, saved):
        now = self.m.wall_ms()
        cold = saved.setdefault('cold', dict(layers=0, until=0, ready=0))
        if cold['until'] > now:
            return
        cold['layers'] = 1 if cold['until'] else cold['layers'] + 1
        cold['until'] = now + FREEZE_MS if cold['layers'] == LIMIT else 0

    def sync(self):
        m, actor = self.m, self.m.actor
        layers = self.saved['layers'] if m.active() and self.saved else 0
        if layers == LIMIT and not self.frozen():
            layers = 0
        if self.shown == layers:
            return []
        packets = []
        if self.shown == LIMIT:
            packets += [build_buff_remove(actor, FREEZE, FREEZE), build_buff_remove(actor, LEARN, LEARN),
                        build_skill_change(RESCUE, forget=True, source_type=1)]
            if m.active():
                packets += m.r._notice('寒冰已解，可以移动、出招和接受治疗。')
        self.shown = layers
        if layers == LIMIT:
            sample = m.r._sample()
            if sample is not None:
                packets.append(build_stop(actor, tuple(round(v) for v in sample[1]), 0.))
            duration = max(1, self.saved['until'] - m.wall_ms())
            packets += [build_buff_add(actor, FREEZE, m.boss['actor'], FREEZE, duration),
                        build_skill_change(RESCUE, forget=False, source_type=1),
                        build_buff_add(actor, LEARN, actor, LEARN, duration)]
            packets += m.r._notice('寒冰六层，冻结禁疗。按 F 消耗5%气血上限解冻，或等同伴救援。')
        elif layers:
            packets += m.r._notice(f'寒冰刺骨 {layers}/6，避开明玉功。')
        return packets

    def poll(self):
        if self.saved and self.saved['until'] and not self.frozen():
            draft = copy.deepcopy(self.m.r.store.state)
            draft.travel['instance']['yaoyue']['cold'].update(until=0, layers=0)
            return self.m.r._commit(draft) + self.sync()
        return self.sync()

    def rescue(self, cast, target, now, draft):
        m = self.m
        if (not self.frozen() or self.shown != LIMIT or now < self.saved['ready']
                or target not in (0, m.actor) or cast['selected_target_id'] not in (0, m.actor)):
            return None
        current, maximum = draft.powers[0]
        cost = max(1, maximum // 20)
        if current <= cost:
            return None
        draft.powers[0] = (current - cost, maximum)
        draft.travel['instance']['yaoyue']['cold'].update(layers=0, until=0, ready=now+RESCUE_CD)
        packets = m.r._commit(draft)
        m.r.effect.powers[0] = draft.powers[0]
        return packets + [m.visual(cast, m.actor), build_unit_powers(m.actor, hp=draft.powers[0]),
            build_skill_cooldown(dict(id=RESCUE, cd_id=RESCUE, native_cd_ms=RESCUE_CD),
                                 remaining_ms=RESCUE_CD), *self.sync()]

    def status(self):
        if not self.saved or not self.saved['layers']:
            return ''
        if self.saved['until']:
            remaining = self.saved['until'] - self.m.wall_ms()
            return f'寒冰 6/6，冻结禁疗。按 F 耗血解冻，或等同伴 {remaining/1000:.1f} 秒。' if remaining > 0 else ''
        return f'寒冰 {self.saved["layers"]}/6，避开明玉功。'
