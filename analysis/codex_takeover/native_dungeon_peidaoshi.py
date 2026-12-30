"""裴道士P1独立草稿，使用原Runtime的Store与完整安装尾段。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import json
import math
from pathlib import Path
import uuid

from native_dungeon_damage import DamageRejected, POLICY, quote_npc_attack
from native_dungeon_hazard import HazardHit
from skill_protocol import build_cast_visual_probe

MAPS = (11622, 11623)


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/kuishan_peidaoshi_p1.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    source = json.loads((Path(__file__).parent / 'static/dungeons/kuishan_peidaoshi_p1_rules.json').read_bytes())
    return {key: row['value'] for key, row in source['rules'].items()}


def initial(context):
    prior = context.get('peidaoshi')
    return dict(token=uuid.uuid4().hex, round=1 if prior is None else prior['round'] + 1,
        phase='p1', serial=0, started_ms=None, fast_skip=False, transition_ms=None,
        red_done=False, star_due_ms=None, star_done=False, cast=None,
        ink_started=False, ink=None, rounds_done=0, marks=0, p2=None)


def reset_draft(draft):
    context = draft.travel['instance']
    context['peidaoshi'] = initial(context)


def validate_saved(state, context):
    fields = {'token', 'round', 'phase', 'serial', 'started_ms', 'fast_skip', 'transition_ms',
              'red_done', 'star_due_ms', 'star_done', 'cast', 'ink_started', 'ink', 'rounds_done', 'marks', 'p2'}
    if type(state) is not dict or set(state) != fields or context['map_id'] not in MAPS:
        raise ValueError('裴道士存档字段或地图不符')
    if (type(state['token']) is not str or len(state['token']) != 32
            or state['phase'] not in ('p1', 'p2', 'closed')):
        raise ValueError('裴道士场次或阶段不符')
    for name in ('round', 'serial', 'rounds_done', 'marks'):
        if type(state[name]) is not int or state[name] < 0:
            raise ValueError('裴道士计数不符 ' + name)
    if state['round'] < 1 or state['rounds_done'] > rules()['rounds'] or state['marks'] > rules()['death_marks'] + rules()['red_marks'] - 1:
        raise ValueError('裴道士轮次或亡层越界')
    for name in ('started_ms', 'transition_ms', 'star_due_ms'):
        if state[name] is not None and (type(state[name]) is not int or state[name] < 0):
            raise ValueError('裴道士时刻不符 ' + name)
    for name in ('fast_skip', 'red_done', 'star_done', 'ink_started'):
        if type(state[name]) is not bool:
            raise ValueError('裴道士标志不符 ' + name)
    from native_peidaoshi_p2 import validate_saved as validate_p2
    validate_p2(state['p2'], context)
    if state['phase'] == 'p2' and state['p2'] is None:
        raise ValueError('裴道士P2缺少画符状态')
    cast = state['cast']
    if cast is not None:
        if (set(cast) != {'kind', 'skill', 'start_ms', 'due_ms', 'origin', 'direction'}
                or cast['kind'] not in ('red', 'star', 'ink')
                or cast['skill'] != dict(red=rules()['red_skill'], star=rules()['star_skills'][0], ink=rules()['ink_skill'])[cast['kind']]
                or cast['due_ms'] - cast['start_ms'] != rules()[cast['kind'] + '_cast_ms']):
            raise ValueError('裴道士原读条不符')
        position(cast['origin'])
        if not math.isfinite(cast['direction']):
            raise ValueError('裴道士锁向不符')
    ink = state['ink']
    if ink is not None:
        if (set(ink) != {'number', 'start_ms', 'until_ms', 'origin', 'direction', 'contacted'}
                or ink['number'] != state['rounds_done'] + 1
                or not 1 <= ink['number'] <= rules()['rounds']
                or ink['until_ms'] - ink['start_ms'] != rules()['round_ms']
                or type(ink['contacted']) is not bool or not math.isfinite(ink['direction'])):
            raise ValueError('裴道士墨轮不符')
        position(ink['origin'])
    if state['phase'] != 'p1' and (cast is not None or ink is not None):
        raise ValueError('裴道士离开P1后仍有墨或读条')


def position(value):
    if (not isinstance(value, (tuple, list)) or len(value) != 4
            or not all(type(v) in (int, float) and math.isfinite(v) for v in value[:3])
            or type(value[3]) is not int or not 0 <= value[3] <= 255):
        raise ValueError('裴道士位置须为同层物理坐标')


def damage_nodes():
    nodes = {}
    for key, row in resources()['skills'].items():
        f = row['fields']
        nodes[key] = dict(id=int(key), fields={k: f[k] for k in (
            'm_eLifeDamageType', 'm_nLifeDamageValue', 'm_fLifeDamageFactor',
            'm_fLifeDamageParam', 'm_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'],
                distanceMax=max(f['m_nNeedsDistanceMax'], f['m_fSelectRange']),
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory' + str(i)] for i in range(1, 5)],
            source='original direct row; P1 scheduling declared separately', original_row_sha256=row['sha256'])
    return nodes


def current(runtime):
    mechanic = getattr(runtime, 'document_mechanics', None)
    return mechanic if type(mechanic) is PeiDaoShi else None


def fast_transition(hp, maximum, elapsed_ms):
    return elapsed_ms <= rules()['fast_window_ms'] and hp * 100 < maximum * rules()['threshold_percent']


def ink_group(number):
    return next(group for group in rules()['groups'] if number <= group['last_round'])


def inside_original(skill, origin, point, direction):
    from native_all_dungeon_attacks import inside_npc_shape
    f = resources()['skills'][str(skill)]['fields']
    geometry = dict(modelType=f['m_eSelectModelType'], height=f['m_nSelectHeight'],
        width=f['m_fSelectWide'], range=f['m_fSelectRange'], angle=f['m_fSelectAngle'],
        distanceOffset=f['m_fSelectDistanceOffset'], directionOffset=f['m_fSelectDirectionOffset'])
    return inside_npc_shape(geometry, origin, point, direction)


@dataclass(frozen=True)
class PeiHit(HazardHit):
    kind: str = 'red'
    key: str = ''
    at: float = 0.
    token: str = ''
    round: int = 0
    connected: bool = True
    origin: tuple = ()
    direction: float = 0.
    locked_ms: int = 0
    native_air: bool = False
    native_height: object = None

    @property
    def receipt(self):
        return f'peidaoshi:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.key}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.saved['token'] != self.token or m.saved['round'] != self.round
                or m.saved['serial'] != self.serial or self.source is None
                or self.source['hp'][0] <= 0 or self.source['actor'] != self.source_actor):
            raise ValueError('裴道士来袭场次、受方或source已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        if self.ordinary_skill and self.connected:
            self.validate()
            r = self.controller.r
            plan = quote_npc_attack(self.ordinary_skill, r._npc(self.source), defender,
                policy=POLICY, rng=r.rng, catalog_data=r._npc_data(), aggregate_combo=False,
                incoming=incoming, incoming_modifiers=incoming_modifiers, now=self.at)
        else:
            plan = HazardHit.quote(replace(self, ordinary_skill=0, damage=0),
                defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = self.connected
        plan.update(document_receipt=self.receipt, peidaoshi_kind=self.kind)
        plan['notes'] = ['裴道士原直接伤害因子及既有防御；米字取八方向并集一次结算，墨跳高为LOCAL。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('裴道士来袭缺少同Store凭据')


class PeiDaoShi:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('裴道士原模板不符')
        self.pending = None
        self.read = self.read_signature = None
        self.history = []
        self.closed = False
        self.last_phase = self.saved['phase']
        from native_peidaoshi_p2 import PeiP2
        self.p2 = PeiP2(self)

    @property
    def saved(self):
        return self.r.context['peidaoshi']

    @property
    def token(self):
        return self.saved['token']

    def at_ms(self, at=None):
        return round((self.r.clock() if at is None else at) * 1000)

    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0)

    def snapshot(self):
        if self.saved['p2'] is not None:
            return self.p2.snapshot()
        return dict(kind='peidaoshi_p1', **copy.deepcopy(self.saved), pending=self.pending is not None,
            title='裴道士', text='避开红条，墨条使用实际跳跃高度判定。', operations=[], targets=[],
            production_deployment_eligible=False, unfinished=list(resources()['unfinished']))

    def project(self, combatant):
        if self.saved['p2'] is not None:
            return self.p2.project(combatant)
        if combatant.actor_id == self.boss['actor']:
            return replace(combatant, hp_floor=rules()['boss_hp_floor'])
        return combatant

    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('peidaoshi_pending')
        self.p2.validate_store(draft)

    def prepare_stage(self, draft, *, resetting=False):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        state = context['peidaoshi']
        hp = context['hp'][str(self.boss['actor'])]
        old_hp = self.r.context['hp'][str(self.boss['actor'])]
        from native_career_action_read import now as action_now
        now = self.at_ms(action_now(self.r))
        if state['started_ms'] is None and hp[0] < old_hp[0]:
            state['started_ms'] = now
        if draft.powers[0][0] <= 0 or hp[0] <= 0:
            state['phase'] = 'closed'
            self.p2.close_draft(draft)
        elif state['phase'] == 'p1' and state['started_ms'] is not None:
            fast = fast_transition(hp[0], hp[1], now - state['started_ms'])
            below = hp[0] * 100 < hp[1] * rules()['threshold_percent']
            if below and (fast or state['rounds_done'] == rules()['rounds']):
                state.update(fast_skip=fast, transition_ms=now)
                self.p2.prepare_enter(draft, now / 1000)
        if state['phase'] != 'p1':
            state.update(cast=None, ink=None)

    def store_committed(self):
        self.r.c.scene_cleanup.extend(self.p2.store_committed())
        if self.saved['phase'] != self.last_phase:
            self.r.emit('peidaoshi_phase_committed', phase=self.saved['phase'],
                transition_ms=self.saved['transition_ms'], fast_skip=self.saved['fast_skip'])
            self.last_phase = self.saved['phase']

    def seal(self, draft, finish, *, kind, hit=None, plan=None, incoming=None):
        if self.pending is not None:
            raise ValueError('裴道士已有待提交提案')
        # prepare_stage/prepare_incoming_hit已在原安装签名之前完成全部草稿变更。
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), incoming=incoming,
            serial=self.saved['serial'], token=self.token, round=self.saved['round'],
            rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()

    def retry(self):
        pending = self.pending
        if (self.r.store.state is not pending['before'] or self.saved['serial'] != pending['serial']
                or self.token != pending['token'] or self.saved['round'] != pending['round']
                or vars(pending['draft']) != pending['content']):
            raise ValueError('裴道士封存before/draft/代次已变化')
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
            raise ValueError('裴道士完整安装尾段未提交原draft')
        hit = pending['hit']
        if hit is not None:
            plan = pending['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, key=hit.key, skill=hit.skill_id,
                at=hit.at, committed_at=self.r.clock(), connected=hit.connected,
                locked_ms=hit.locked_ms, origin=hit.origin, direction=hit.direction,
                position=hit.position, native_air=hit.native_air, native_height=hit.native_height,
                damage=plan['damage'], incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'], serial=hit.serial)
            self.history.append(row)
            self.r.emit('peidaoshi_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is pending:
            self.pending = None
        return packets

    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('裴道士原玩家伤害阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('裴道士原玩家伤害阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')

    def marker(self, kind, change, install=None):
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        context = draft.travel['instance']
        receipt = f'peidaoshi:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context['casts'] = (context['casts'] + [receipt])[-256:]
        context['peidaoshi']['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            return [] if install is None else install()
        return self.seal(draft, finish, kind=kind)

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        state = draft.travel['instance']['peidaoshi']
        if hit.kind in ('p2_red', 'p2_star'):
            self.p2.prepare_hit(draft, hit)
        elif hit.kind == 'red':
            state.update(red_done=True, star_due_ms=self.at_ms(hit.at) + rules()['star_after_first_ms'], cast=None)
        elif hit.kind == 'star':
            state.update(star_done=True, cast=None)
        elif hit.kind == 'ink_contact':
            ink = state['ink']
            if ink is None or str(ink['number']) != hit.key or ink['contacted']:
                raise ValueError('裴道士墨接触不属于原唯一轮次')
            ink['contacted'] = True
            state['marks'] += ink_group(ink['number'])['marks']
        else:
            raise ValueError('未知裴道士P1命中')
        state['serial'] += 1
        self.prepare_stage(draft)
        return None

    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft, finish, kind=hit.kind, hit=hit, plan=plan, incoming=incoming)

    def issue_hit(self, kind, skill, point, origin, direction, connected, locked_ms, *, key='', facts=None):
        hit = PeiHit(self, self.saved['serial'], (self.boss['actor'],), tuple(point), 0,
            skill_id=skill, source_actor=self.boss['actor'], ordinary_skill=skill if connected else 0,
            kind=kind, key=key, at=self.r.clock(), token=self.token, round=self.saved['round'],
            connected=connected, origin=tuple(origin), direction=direction, locked_ms=locked_ms,
            native_air=False if facts is None else facts.get('original_native_is_air') is True,
            native_height=None if facts is None else facts.get('native_height'))
        from native_juezhi_event_read import capture
        capture(self, hit)
        return self.r._attack(point, environment=hit)

    def begin_cast(self, kind):
        point = self.r._sample()[0]
        origin = self.boss['physical']
        direction = math.atan2(point[1] - origin[1], point[0] - origin[0])
        now = self.at_ms()
        skill = dict(red=rules()['red_skill'], star=rules()['star_skills'][0], ink=rules()['ink_skill'])[kind]
        cast = dict(kind=kind, skill=skill, start_ms=now, due_ms=now + rules()[kind + '_cast_ms'],
                    origin=list(origin), direction=direction)
        def change(draft):
            draft.travel['instance']['peidaoshi']['cast'] = copy.deepcopy(cast)
        def install():
            self.r.emit('peidaoshi_windup_committed', hit_kind=cast['kind'], **{k:v for k,v in cast.items() if k!='kind'})
            skills = rules()['star_skills'] if kind == 'star' else (skill,)
            return [build_cast_visual_probe(sid, self.boss['actor'], self.r.flow,
                    routine=0x21, caster_direction=direction) for sid in skills]
        return self.marker('windup_' + kind, change, install)

    def begin_round(self):
        at = self.at_ms()
        point, origin = self.r._sample()[0], self.boss['physical']
        direction = math.atan2(point[1] - origin[1], point[0] - origin[0])
        number = self.saved['rounds_done'] + 1
        ink = dict(number=number, start_ms=at, until_ms=at + rules()['round_ms'],
                   origin=list(origin), direction=direction, contacted=False)
        def change(draft):
            draft.travel['instance']['peidaoshi'].update(cast=None, ink_started=True, ink=copy.deepcopy(ink))
        def install():
            group = ink_group(number)
            self.r.emit('peidaoshi_ink_round', **ink, **group)
            return [build_cast_visual_probe(group['skill'], self.boss['actor'], self.r.flow,
                    routine=0x21, caster_direction=direction)]
        return self.marker('ink_round', change, install)

    def ink_contact(self, point):
        ink = self.saved['ink']
        group = ink_group(ink['number'])
        if ink['contacted'] or point[3] != ink['origin'][3]:
            return False, None
        from native_entry_runtime import _snapshot
        facts = _snapshot(self.r, dict(spell=0, flow=0, target=0, observe_only=True))
        height = facts.get('native_height')
        f = resources()['skills'][str(group['skill'])]['fields']
        fraction = (self.at_ms() - ink['start_ms']) / rules()['round_ms']
        along = (fraction - .5) * rules()['sweep_cm']
        dx, dy = point[0] - ink['origin'][0], point[1] - ink['origin'][1]
        forward = dx * math.cos(ink['direction']) + dy * math.sin(ink['direction'])
        lateral = -dx * math.sin(ink['direction']) + dy * math.cos(ink['direction'])
        horizontal = (abs(forward - along) <= f['m_fSelectRange'] / 2
                      and abs(lateral) <= f['m_fSelectWide'] / 2)
        # LOCAL垂直叠条，共用原水平矩形。逐条检查后取并集，同轮只结算一次。
        step = group['height_cm'] / group['strips']
        air = facts.get('original_native_is_air') is True and height is not None
        connected = horizontal and any(
            not air or height < (strip + 1) * step for strip in range(group['strips']))
        return connected, facts

    def ink_death(self, point, facts):
        from native_dungeon_failure import prepare, commit
        ink = copy.deepcopy(self.saved['ink'])
        group = ink_group(ink['number'])
        at = self.r.clock()
        receipt = f'peidaoshi:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:ink-death:{ink["number"]}'
        def stage(draft):
            state = draft.travel['instance']['peidaoshi']
            state['marks'] += group['marks']
            state['serial'] += 1
            state.update(phase='closed', ink=None, cast=None)
        proposal = prepare(self.r, self, receipt, '亡字诀达到三层', stage=stage)
        def finish():
            packets = commit(proposal, at=at)
            row = dict(receipt=receipt, kind='ink_death', key=str(ink['number']), at=at,
                locked_ms=ink['start_ms'], committed_at=self.r.clock(), position=tuple(point),
                native_air=facts.get('original_native_is_air') is True, native_height=facts.get('native_height'),
                marks=self.saved['marks'], hp_before=proposal['before'].powers[0], hp_after=proposal['draft'].powers[0])
            self.history.append(row)
            self.r.emit('peidaoshi_ink_death_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
            packets.extend(self.cleanup())
            return packets
        return self.seal(proposal['draft'], finish, kind='ink_death')

    def poll(self):
        if self.p2.expired():
            return self.p2.poll_deadline()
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
        if self.saved['phase'] == 'p2':
            return self.p2.poll()
        state, now = self.saved, self.at_ms()
        if state['phase'] != 'p1' or state['started_ms'] is None:
            return []
        cast = state['cast']
        if cast is not None:
            if now < cast['due_ms']:
                return []
            if cast['kind'] == 'ink':
                return self.begin_round()
            skills = rules()['star_skills'] if cast['kind'] == 'star' else (cast['skill'],)
            connected = any(inside_original(sid, cast['origin'], point, cast['direction']) for sid in skills)
            return self.issue_hit(cast['kind'], cast['skill'], point, cast['origin'],
                                  cast['direction'], connected, cast['start_ms'])
        ink = state['ink']
        if ink is not None:
            if now >= ink['until_ms']:
                def finish_round(draft):
                    value = draft.travel['instance']['peidaoshi']
                    value.update(rounds_done=ink['number'], ink=None)
                return self.marker('ink_round_end', finish_round)
            connected, facts = self.ink_contact(point)
            if not connected:
                return []
            group = ink_group(ink['number'])
            if state['marks'] + group['marks'] >= rules()['death_marks']:
                return self.ink_death(point, facts)
            return self.issue_hit('ink_contact', group['skill'], point, ink['origin'], ink['direction'],
                                  True, ink['start_ms'], key=str(ink['number']), facts=facts)
        if state['rounds_done'] == rules()['rounds']:
            return []
        if state['ink_started']:
            return self.begin_round()
        if not state['red_done']:
            return self.begin_cast('red') if now >= state['started_ms'] + rules()['first_red_ms'] else []
        if not state['star_done']:
            return self.begin_cast('star') if now >= state['star_due_ms'] else []
        if now >= state['started_ms'] + rules()['ink_start_ms']:
            return self.begin_cast('ink')
        return []

    def reject_cast(self, skill):
        if self.pending is not None:
            return '裴道士正在重试原Store提案'
        reason = self.p2.reject_cast(skill)
        if reason is not None:
            return reason
        state = self.saved
        if state['phase'] == 'p1' and (state['ink_started'] or state['cast'] is not None and state['cast']['kind'] == 'ink'):
            from native_roll_completion import ROLLS
            if skill in ROLLS or skill == rules()['cloud_root']:
                return '墨染乾坤期间不能翻滚或穿云'
        return None

    def cleanup(self, *, send_leave=True):
        self.pending = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('peidaoshi_cleanup')
        return self.p2.cleanup(send_leave=send_leave)

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None
