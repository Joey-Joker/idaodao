"""挑战绝智十三箭。原文阈值与LOCAL参数分别列在juezhi_arrows.json。"""
import copy
from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path

from native_dungeon_hazard import HazardHit


@lru_cache(maxsize=1)
def rules():
    return json.loads((Path(__file__).parent / 'static/dungeons/juezhi_arrows.json').read_bytes())


def eligible(map_id, hp):
    return map_id == 11621 and hp[0] * 5 < hp[1]


def connected(origin, direction, position):
    local = rules()['local']
    dx, dy = position[0] - origin[0], position[1] - origin[1]
    along = dx * math.cos(direction) + dy * math.sin(direction)
    across = abs(-dx * math.sin(direction) + dy * math.cos(direction))
    return (origin[3] == position[3] and math.dist(origin[:3], position[:3]) <= local['range_cm']
            and 0 <= along <= local['range_cm'] and across <= local['half_width_cm'])


@dataclass(frozen=True)
class Aim:
    index: int
    at: float
    token: str
    round: int
    scope: tuple
    source: object
    actor: int
    origin: tuple
    direction: float
    sample: dict
    receipt: str

    def record(self):
        return dict(index=self.index, at=self.at, round=self.round, source=self.actor,
                    origin=self.origin, direction=self.direction, sample=copy.deepcopy(self.sample),
                    receipt=self.receipt)


@dataclass(frozen=True)
class ArrowHit(HazardHit):
    aim: Aim = None
    at: float = 0.
    impact_sample: dict = None
    connected: bool = False

    @property
    def receipt(self):
        return f'juezhi-arrows:{self.aim.token}:{self.aim.round}:{self.aim.index}:impact'

    def validate(self):
        arrows = self.controller.combo.arrows
        arrows.validate(self.aim)
        if arrows.aim is not self.aim or self.controller.combo.serial != self.serial:
            raise ValueError('绝智箭命中不属于原锁向或提案代次')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan['hits'][0]['hit'] = self.connected
        plan['notes'] = ['LOCAL十三箭独立命中与最大HP比例，沿原职业来袭防御。']
        plan['juezhi_arrow'] = dict(index=self.aim.index, aim_at=self.aim.at, impact_at=self.at,
            source=self.source_actor, original_skill=None, carrier_skill=self.skill_id,
            origin=self.aim.origin, direction=self.aim.direction)
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('绝智箭缺少本人成功Store凭据')


class Arrows:
    def __init__(self, combo):
        self.combo, self.m, self.r = combo, combo.m, combo.r
        self.armed = False
        self.used_round = None
        self.index = 0
        self.next_at = None
        self.aim = None
        self.history = []
        self.read = self.read_signature = None

    def snapshot(self):
        return dict(armed=self.armed, used_round=self.used_round, index=self.index,
                    next_at=self.next_at, aim=None if self.aim is None else self.aim.record(),
                    local_rules=True, original_skill_verified=False)

    def after_combat(self, transition):
        # installed在finish_targets前调用，此处读取已成功Store的HP。
        if transition.payload['control'] is not None or self.used_round == self.m.state['round']:
            return
        yue = next((n for n in self.m.targets().values() if n['row']['boss_id'] == 4), None)
        if yue is not None and eligible(self.r.context['map_id'], self.r.context['hp'][str(yue['actor'])]):
            self.armed = True

    def cancel(self, reason):
        if self.armed or self.next_at is not None or self.aim is not None:
            self.history.append(dict(kind='cancel', reason=reason, at=self.r.clock(), index=self.index,
                                     round=self.m.state['round']))
        self.armed = False
        self.aim = self.next_at = None
        self.read = self.read_signature = None

    def validate(self, aim):
        if (not self.m.active() or self.m.expired() or self.m.token != aim.token
                or self.m.state['round'] != aim.round or self.m.scope() != aim.scope
                or self.m.targets().get(aim.actor) is not aim.source or aim.source['hp'][0] <= 0):
            raise ValueError('绝智箭原来源、场次或截止已变化')

    def sample(self):
        record = self.r.terrain.player_sample_record(self.r.scene, self.r.mall.actor, self.r.context['map_id'])
        if record is None:
            return None
        payload = record['sample']
        return record, tuple(payload['physical_position']) + (payload['position'][3],)

    def seal_aim(self, source, sample, position, at):
        index = 1 if self.armed else self.index + 1
        origin = tuple(source['physical'])
        receipt = f'juezhi-arrows:{self.m.token}:{self.m.state["round"]}:{index}:aim'
        aim = Aim(index, at, self.m.token, self.m.state['round'], self.m.scope(), source,
                  source['actor'], origin, math.atan2(position[1]-origin[1], position[0]-origin[0]),
                  copy.deepcopy(sample), receipt)
        draft = copy.deepcopy(self.r.store.state)
        context = draft.travel['instance']
        context['casts'] = (context['casts'] + [receipt])[-256:]

        def finish():
            self.validate(aim)
            self.r._commit(draft)
            self.armed = False
            self.used_round = aim.round
            self.index, self.aim = aim.index, aim
            self.next_at = aim.at + rules()['local']['flight_seconds']
            record = dict(kind='aim', committed_at=self.r.clock(), **aim.record())
            self.history.append(record)
            self.r.emit('juezhi_arrow_aim_committed', instance=self.r.instance, marker_kind=record['kind'], **{k:v for k,v in record.items() if k!='kind'})
            return []

        return self.combo.seal(draft, finish, kind='arrow_aim')

    def seal_hit(self, hit, draft, plan, incoming, control, finish):
        # 共用combo.pending的唯一Store预约，不进入三段combo的advance。
        original_plan = copy.deepcopy(plan)

        def finish_arrow():
            hit.validate()
            packets = finish()
            record = dict(kind='impact', index=hit.aim.index, at=hit.at, committed_at=self.r.clock(),
                aim_at=hit.aim.at, round=hit.aim.round, source=hit.source_actor,
                origin=hit.aim.origin, direction=hit.aim.direction, position=hit.position,
                aim_sample=copy.deepcopy(hit.aim.sample), impact_sample=copy.deepcopy(hit.impact_sample),
                receipt=hit.receipt, connected=hit.connected, damage=original_plan['damage'],
                incoming_damage=original_plan['incoming_damage'], hp_before=original_plan['expected_hp'],
                hp_after=original_plan['new_hp'])
            self.history.append(record)
            self.r.emit('juezhi_arrow_impact_committed', instance=self.r.instance, hit_kind=record['kind'], **{k:v for k,v in record.items() if k!='kind'})
            if self.aim is hit.aim:
                if original_plan['killed']:
                    self.cancel('player_death')
                else:
                    self.aim = None
                    self.next_at = (max(hit.at, hit.aim.at + rules()['local']['interval_seconds'])
                                    if self.index < rules()['count'] else None)
            return packets

        return self.combo.seal(draft, finish_arrow, kind='arrow_impact', hit=hit, plan=plan,
                               incoming=incoming, control=control)

    def poll(self):
        if not self.armed and (self.next_at is None or self.r.clock() < self.next_at):
            return None
        source = next((n for n in self.m.targets().values()
                       if n['row']['boss_id'] == rules()['local']['source_boss_id']), None)
        if source is None or source['hp'][0] <= 0:
            def stopped():
                self.used_round = self.m.state['round']
                self.cancel('source_down')
                return []
            return self.combo.marker_commit('arrow_source_down', stopped)
        sampled = self.sample()
        if sampled is None:
            return None
        sample, position = sampled
        at = self.r.clock()
        if self.aim is None:
            return self.seal_aim(source, sample, position, at)
        aim = self.aim
        self.validate(aim)
        contact = connected(aim.origin, aim.direction, position)
        damage = (self.r.store.state.powers[0][1] * rules()['local']['damage_numerator']
                  // rules()['local']['damage_denominator']) if contact else 0
        hit = ArrowHit(self.m, self.combo.serial, (aim.actor,), position, damage,
            skill_id=rules()['local']['carrier_skill'], source_actor=aim.actor, aim=aim,
            at=at, impact_sample=copy.deepcopy(sample), connected=contact)
        from native_juezhi_event_read import capture
        capture(self.combo, hit)
        return self.r._attack(position, environment=hit)
