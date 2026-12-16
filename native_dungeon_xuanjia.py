"""玄甲首层。7次原普攻与360秒失败沿唯一Store owner提交。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import json
import math
from pathlib import Path
import uuid

from native_dungeon_damage import DamageRejected, POLICY, quote_npc_attack
from native_dungeon_hazard import HazardHit

MAPS = (11622, 11623)


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/kuishan_xuanjia_p1.json').read_bytes())


def initial(context):
    prior = context.get('xuanjia')
    return dict(token=uuid.uuid4().hex, round=1 if prior is None else prior['round'] + 1,
        phase='p1', serial=0, started_at=None, deadline=None, attacks=0,
        next_attack=None, last_attack_at=None, transition_at=None, fast_skip=False,
        failure_reason=None, followup=None)


def reset_draft(draft):
    context = draft.travel['instance']
    from native_xuanjia_followup import retire
    prior = context.get('xuanjia')
    if prior is not None:retire(draft, prior['followup'])
    context['xuanjia'] = initial(context)


def validate_saved(state, context):
    fields = {'token', 'round', 'phase', 'serial', 'started_at', 'deadline', 'attacks',
        'next_attack', 'last_attack_at', 'transition_at', 'fast_skip', 'failure_reason', 'followup'}
    if type(state) is not dict or set(state) != fields or context['map_id'] not in MAPS:
        raise ValueError('玄甲存档字段或地图不符')
    if (type(state['token']) is not str or len(state['token']) != 32
            or any(c not in '0123456789abcdef' for c in state['token'])
            or state['phase'] not in ('p1', 'p2', 'p3', 'final', 'failure_pending', 'closed')):
        raise ValueError('玄甲场次或阶段不符')
    for name in ('round', 'serial', 'attacks'):
        if type(state[name]) is not int or state[name] < 0:
            raise ValueError('玄甲计数不符 ' + name)
    if state['round'] < 1 or state['attacks'] > 7 or type(state['fast_skip']) is not bool:
        raise ValueError('玄甲轮次或普攻计数越界')
    for name in ('started_at', 'deadline', 'next_attack', 'last_attack_at', 'transition_at'):
        value = state[name]
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value < 0):
            raise ValueError('玄甲事件时刻不符 ' + name)
    if state['failure_reason'] not in (None, 'early80', 'deadline'):
        raise ValueError('玄甲失败原因不符')
    if state['started_at'] is None:
        if (state['deadline'] is not None or state['attacks'] or state['next_attack'] is not None
                or state['last_attack_at'] is not None or state['transition_at'] is not None):
            raise ValueError('玄甲未开战却带有调度')
    elif state['deadline'] != state['started_at'] + resources()['document']['deadline_seconds']:
        raise ValueError('玄甲总期限不符')
    from native_xuanjia_followup import validate_saved as validate_followup
    validate_followup(state['followup'], state, context)
    ordinary = state['phase'] in ('p1', 'final') or (state['phase'] == 'p3' and state['followup']['mode'] == 'done')
    if not ordinary and state['next_attack'] is not None:
        raise ValueError('玄甲非普攻阶段仍有普攻调度')
    if state['phase'] == 'p1' and state['started_at'] is not None and state['next_attack'] is None:
        raise ValueError('玄甲P1缺少普攻时刻')
    if state['fast_skip'] and (not 5 <= state['attacks'] < 7 or state['transition_at'] is None):
        raise ValueError('玄甲快跳计数不符')
    if state['phase'] == 'p2' and (state['attacks'] != 7 or state['fast_skip']):
        raise ValueError('玄甲普通转阶段计数不符')
    if state['phase'] == 'failure_pending' and state['failure_reason'] != 'early80':
        raise ValueError('玄甲开场失败原因不符')
    if (state['attacks'] == 0) != (state['last_attack_at'] is None):
        raise ValueError('玄甲普攻次数与最近时刻不符')
    if state['last_attack_at'] is not None and state['last_attack_at'] < state['started_at']:
        raise ValueError('玄甲普攻早于开战')
    if state['transition_at'] is not None and state['transition_at'] < state['started_at']:
        raise ValueError('玄甲转阶段早于开战')
    if state['phase'] == 'failure_pending' and (state['started_at'] is None or state['attacks'] >= 5):
        raise ValueError('玄甲提前压血失败缺少开场凭据')


def current(runtime):
    mechanic = getattr(runtime, 'document_mechanics', None)
    return mechanic if type(mechanic) is XuanJia else None


def damage_nodes():
    nodes = {}
    from native_xuanjia_followup import resources as followup_resources
    skills = {**resources()['skills'], **followup_resources()['skills']}
    for key, row in skills.items():
        if int(key) not in (239231, 239232, 239233, 239209, 239225):
            continue
        f = row['fields']
        nodes[key] = dict(id=int(key), fields={k: f[k] for k in (
            'm_eLifeDamageType', 'm_nLifeDamageValue', 'm_fLifeDamageFactor',
            'm_fLifeDamageParam', 'm_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory' + str(i)] for i in range(1, 5)],
            source='original direct skill row; followup association and scheduling are explicitly LOCAL',
            original_row_sha256=row['sha256'])
    return nodes


@dataclass(frozen=True)
class XuanjiaHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = 'ordinary'
    connected: bool = True
    attack_number: int = 0
    scheduled_at: float = 0.
    origin: tuple = ()

    @property
    def receipt(self):
        return f'xuanjia:{self.token}:{self.round}:{self.serial}:{self.kind}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token != self.token or m.saved['round'] != self.round
                or m.saved['serial'] != self.serial):
            raise ValueError('玄甲来袭场次或代次已变化')
        if self.kind == 'ordinary':
            allowed = m.saved['phase'] in ('p1', 'final') or (m.saved['phase'] == 'p3' and m.followup.saved['mode'] == 'done')
            if not allowed or self.source is not m.boss or self.source_actor != m.boss['actor']:
                raise ValueError('玄甲普攻阶段或来源不符')
        else:
            m.followup.validate_hit(self)

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.connected:
            plan = quote_npc_attack(self.skill_id, r._npc(self.source), defender, policy=POLICY,
                rng=r.rng, catalog_data=r._npc_data(), aggregate_combo=False, incoming=incoming,
                incoming_modifiers=incoming_modifiers, now=self.at)
        else:
            plan = HazardHit.quote(replace(self, ordinary_skill=0, damage=0),
                defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = False
        plan.update(document_receipt=self.receipt, xuanjia_kind=self.kind)
        plan['notes'] = ['原直接技能系数及职业Incoming；步兵绑定/米字布置与时序为LOCAL。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('玄甲来袭未同Store提交凭据')


class XuanJia:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('玄甲原模板不符')
        self.pending = None
        self.read = self.read_signature = None
        self.history = []
        self.closed = False
        self.failed = False
        self.last_phase = self.saved['phase']
        from native_xuanjia_followup import XuanjiaFollowup
        self.followup = XuanjiaFollowup(self)

    @property
    def saved(self):
        return self.r.context['xuanjia']

    @property
    def token(self):
        return self.saved['token']

    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0)

    def expired(self):
        return (self.active() and self.saved['deadline'] is not None
                and self.r.clock() >= self.saved['deadline'])

    def failure_due(self):
        return self.expired() or self.active() and self.saved['phase'] == 'failure_pending'

    def snapshot(self):
        from native_career_action_read import now as action_now
        at = action_now(self.r)
        remaining = None if self.saved['deadline'] is None else max(0., self.saved['deadline'] - at)
        text = f'开场普攻 {self.saved["attacks"]}/7。第5次前保持至少80%，第7次前压到60%以下。'
        if remaining is not None:
            text += f' 总期限剩余{remaining:.1f}秒。'
        text += self.followup.text(at)
        return dict(kind='xuanjia', **copy.deepcopy(self.saved), remaining=remaining,
            pending=self.pending is not None, title='玄甲校尉', text=text, operations=[], targets=[],
            production_deployment_eligible=False, unfinished=list(resources()['unfinished']))

    def project(self, combatant):
        if combatant.actor_id in self.followup.nodes:
            return replace(combatant, hp_floor=combatant.max_hp)
        if combatant.actor_id == self.boss['actor']:
            floor = 0 if self.saved['phase'] in ('final', 'closed') else math.ceil(combatant.max_hp * .4)
            return replace(combatant, hp_floor=floor)
        return combatant

    def validate_store(self, draft):
        if draft.travel['instance'] is None:
            return
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('xuanjia_pending')
        if self.expired() and not (self.pending is not None and self.pending['kind'] == 'failure'):
            raise DamageRejected('xuanjia_deadline')

    def prepare_stage(self, draft, *, resetting=False):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        state = context['xuanjia']
        hp, maximum = context['hp'][str(self.boss['actor'])]
        old_hp = self.r.context['hp'][str(self.boss['actor'])][0]
        from native_career_action_read import now as action_now
        at = action_now(self.r)
        if state['started_at'] is None and hp < old_hp:
            state.update(started_at=at, deadline=at + resources()['document']['deadline_seconds'],
                next_attack=at + resources()['local']['attack_interval_seconds'])
        if draft.powers[0][0] <= 0 or hp <= 0:
            state.update(phase='closed', next_attack=None)
            self.followup.prepare_close(draft)
            return
        if state['phase'] != self.saved['phase']:
            return
        if state['phase'] in ('p2', 'p3'):
            self.followup.prepare_stage(draft, at)
            return
        if state['phase'] != 'p1' or state['started_at'] is None:
            return
        count = state['attacks']
        if count < 5 and hp * 100 < maximum * 80:
            state.update(phase='failure_pending', failure_reason='early80', next_attack=None)
        elif 5 <= count < 7 and hp * 100 < maximum * 60:
            state['fast_skip'] = True
            self.followup.prepare_enter(draft, 'p3', at)
        elif count == 7 and hp * 100 < maximum * 80:
            self.followup.prepare_enter(draft, 'p2', at)

    def store_committed(self):
        self.r.c.scene_cleanup.extend(self.followup.store_committed())
        if self.saved['phase'] != self.last_phase:
            self.r.emit('xuanjia_phase_committed', phase=self.saved['phase'], attacks=self.saved['attacks'],
                fast_skip=self.saved['fast_skip'], transition_at=self.saved['transition_at'])
            self.last_phase = self.saved['phase']

    def seal(self, draft, finish, *, kind, hit=None, plan=None, incoming=None, proposal=None):
        if self.pending is not None:
            raise ValueError('玄甲已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), incoming=incoming, proposal=proposal,
            serial=self.saved['serial'], token=self.token, round=self.saved['round'],
            rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()

    def retry(self):
        pending = self.pending
        if (self.r.store.state is not pending['before'] or self.saved['serial'] != pending['serial']
                or self.token != pending['token'] or self.saved['round'] != pending['round']
                or vars(pending['draft']) != pending['content']):
            raise ValueError('玄甲封存before/draft/代次已变化')
        if pending['hit'] is not None:
            pending['hit'].validate()
        rng, flow = self.r.rng.getstate(), self.r.flow
        self.r.rng.setstate(pending['rng'])
        self.r.flow = pending['flow']
        try:
            packets = pending['finish']()
        except Exception:
            if self.r.store.state is pending['before']:
                self.r.rng.setstate(rng)
                self.r.flow = flow
            raise
        if self.r.store.state is not pending['draft']:
            raise ValueError('玄甲安装尾段未提交原draft')
        packets.extend(self.followup.finish_retired())
        hit = pending['hit']
        if hit is not None:
            plan = pending['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, skill=hit.skill_id, at=hit.at,
                committed_at=self.r.clock(), scheduled_at=hit.scheduled_at, attack_number=hit.attack_number,
                connected=hit.connected, position=hit.position, origin=hit.origin, actors=hit.actors, damage=plan['damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'], serial=hit.serial)
            self.history.append(row)
            self.r.emit('xuanjia_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is pending:
            self.pending = None
        return packets

    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('玄甲玩家伤害阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('玄甲玩家伤害阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        state = draft.travel['instance']['xuanjia']
        if hit.kind == 'ordinary':
            if state['phase'] == 'p1':
                state.update(attacks=min(7, state['attacks'] + 1), last_attack_at=hit.at)
            state['next_attack'] = hit.at + resources()['local']['attack_interval_seconds']
        else:
            self.followup.prepare_hit(hit, draft)
        state['serial'] += 1
        self.prepare_stage(draft)
        return None

    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft, finish, kind=hit.kind, hit=hit, plan=plan, incoming=incoming)

    def ordinary(self, point):
        before_store = self.r.store.state
        before_rng = self.r.rng.getstate()
        draw = self.r.rng.randrange(101)
        skill = 239231 if draw <= 33 else 239232 if draw <= 66 else 239233
        f = resources()['skills'][str(skill)]['fields']
        origin = self.boss['physical']
        distance = math.dist(point[:3], origin[:3])
        connected = (point[3] == origin[3] and f['m_nNeedsDistanceMin'] <= distance <= f['m_nNeedsDistanceMax']
            and abs(point[2] - origin[2]) <= f['m_nSelectHeight'])
        hit = XuanjiaHit(self, self.saved['serial'], (self.boss['actor'],), tuple(point), 0,
            skill_id=skill, source_actor=self.boss['actor'], ordinary_skill=skill if connected else 0,
            at=self.r.clock(), token=self.token, round=self.saved['round'], connected=connected,
            attack_number=min(7, self.saved['attacks'] + 1) if self.saved['phase'] == 'p1' else 0, scheduled_at=self.saved['next_attack'])
        from native_juezhi_event_read import capture
        try:
            capture(self, hit)
            packets = self.r._attack(point, environment=hit)
        except Exception:
            if self.pending is None and self.r.store.state is before_store:
                self.r.rng.setstate(before_rng)
                self.read = self.read_signature = None
            raise
        if self.pending is None and self.r.store.state is before_store:
            self.r.rng.setstate(before_rng)
            self.read = self.read_signature = None
        return packets


    def followup_hit(self, point, *, connected, actor, origin):
        value = self.followup.saved
        kind = 'infantry' if value['stage'] == 'p2' else 'cavalry'
        skill = 239225 if kind == 'infantry' else 239209
        hit = XuanjiaHit(self, self.saved['serial'], tuple(value['actors']), tuple(point), 0,
            skill_id=skill, source_actor=actor, ordinary_skill=skill if connected else 0,
            at=self.r.clock(), token=self.token, round=self.saved['round'], kind=kind,
            connected=connected, scheduled_at=value['due'], origin=origin)
        from native_juezhi_event_read import capture
        before = self.r.store.state
        try:
            capture(self, hit)
            return self.r._attack(point, environment=hit)
        finally:
            if self.pending is None and self.r.store.state is before:
                self.read = self.read_signature = None

    def poll_failure(self):
        pending = self.pending
        if pending is not None and pending['kind'] == 'failure':
            return self.retry()
        if not self.failure_due():
            return []
        if pending is not None:
            if self.r.store.state is not pending['before']:
                raise ValueError('玄甲失败不能撤销已提交尾段')
            self.pending = None
        self.read = self.read_signature = None
        self.r.c.active[0].entry_skills.cancel('xuanjia_failure')
        packets = self.r._clear_casts()
        at = self.r.clock()
        reason = 'deadline' if self.expired() else 'early80'
        text = '玄甲360秒封疆裂土截止' if reason == 'deadline' else '玄甲第5次普攻前低于80%'
        receipt = f'xuanjia:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:failure:{reason}'

        def stage(draft):
            state = draft.travel['instance']['xuanjia']
            state.update(phase='closed', next_attack=None, failure_reason=reason)
            self.followup.prepare_close(draft)
            state['serial'] += 1

        from native_dungeon_failure import prepare, commit
        proposal = prepare(self.r, self, receipt, text, stage=stage)

        def finish():
            result = commit(proposal, at=at)
            self.r.emit('xuanjia_failure_committed', receipt=receipt, reason=reason,
                at=at, deadline=self.saved['deadline'], attacks=self.saved['attacks'])
            result.extend(self.cleanup())
            return result

        return packets + self.seal(proposal['draft'], finish, kind='failure', proposal=proposal)

    def poll(self):
        if self.failure_due():
            return self.poll_failure()
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        sample = self.r._sample()
        if sample is None:
            return []
        point = sample[0]
        leash = int(self.boss['row']['original_definition']['attributes']['nChaseRange'])
        if self.boss['aggro'] and math.dist(point[:3], self.boss['spawn_physical'][:3]) > leash:
            return self.r._reset_leash(point)
        if self.saved['phase'] in ('p2', 'p3'):
            packets = self.followup.poll(point, sample[1])
            if packets is not None:return packets
        if (self.saved['next_attack'] is not None
                and self.r.clock() >= self.saved['next_attack']):
            return self.ordinary(point)
        return []

    def reject_cast(self, skill):
        if self.pending is not None or self.failure_due():
            return '玄甲正在提交原提案或处理本轮失败'
        return self.followup.reject_cast(skill)

    def cleanup(self, *, send_leave=True):
        self.pending = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('xuanjia_cleanup')
        return self.followup.cleanup(send_leave=send_leave)

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None
