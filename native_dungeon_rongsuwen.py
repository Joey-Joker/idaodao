"""容素问花田、花奴、隐香与严格低于10%判定，单人LOCAL候选。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import uuid

from native_dungeon_barrier import WALLS
from native_dungeon_barrier_geometry import arenas, region
from native_dungeon_damage import DamageRejected, POLICY, quote_npc_attack
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_unit_powers
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave

MAPS = (11626, 11627)
PHASES = ('p1', 'p2', 'p3_pending', 'p3', 'done', 'closed')
FIELDS = {'token', 'round', 'serial', 'phase', 'started_ms', 'field_next_ms', 'minion_next_ms',
          'heal_next_ms', 'fragrance_next_ms', 'attack_next_ms', 'flower_mark', 'ground_task',
          'nodes', 'batch', 'fragrance', 'color_cursor', 'antidotes', 'clear_ready_ms',
          'control', 'attack', 'commands', 'link_mode'}
COLORS = ('yellow', 'blue', 'red')
LABELS = dict(yellow='黄', blue='蓝', red='红')


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/miaoyue_rongsuwen.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    data = json.loads((Path(__file__).parent / 'static/dungeons/miaoyue_rongsuwen_rules.json').read_bytes())
    return {key: row['value'] for key, row in data['rules'].items()}


def reset_draft(draft):
    context = draft.travel['instance']
    previous = context.get('rongsuwen')
    if previous is not None:
        actors = {node['actor'] for node in previous['nodes'].values()}
        for actor in actors:
            context['hp'].pop(str(actor), None)
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]
    context['rongsuwen'] = dict(token=uuid.uuid4().hex, round=1 if previous is None else previous['round'] + 1,
        serial=0, phase='p1', started_ms=None, field_next_ms=None, minion_next_ms=None,
        heal_next_ms=None, fragrance_next_ms=None, attack_next_ms=None, flower_mark=None,
        ground_task=None, nodes={}, batch=0, fragrance=dict(color=None, layers=0), color_cursor=0,
        antidotes={color: 0 for color in COLORS}, clear_ready_ms=0, control=None,
        attack=None, commands=[], link_mode='solo_no_peer')


def validate_saved(state, context):
    if type(state) is not dict or set(state) != FIELDS or context['map_id'] not in MAPS:
        raise ValueError('容素问存档字段或地图不符')
    if (type(state['token']) is not str or len(state['token']) != 32 or state['phase'] not in PHASES
            or state['link_mode'] != 'solo_no_peer'):
        raise ValueError('容素问场次或单人范围不符')
    for key in ('round', 'serial', 'batch', 'color_cursor', 'clear_ready_ms'):
        if type(state[key]) is not int or state[key] < 0:
            raise ValueError('容素问计数非法 ' + key)
    if state['round'] < 1:
        raise ValueError('容素问轮次非法')
    for key in ('started_ms', 'field_next_ms', 'minion_next_ms', 'heal_next_ms',
                'fragrance_next_ms', 'attack_next_ms'):
        if state[key] is not None and (type(state[key]) is not int or state[key] < 0):
            raise ValueError('容素问持久时刻非法 ' + key)
    fragrance = state['fragrance']
    limit = rules()['fragrance_limits'][str(context['map_id'])]
    if (type(fragrance) is not dict or set(fragrance) != {'color', 'layers'}
            or type(fragrance['layers']) is not int or not 0 <= fragrance['layers'] < limit
            or fragrance['color'] not in (None, *rules()['colors'][str(context['map_id'])])
            or (fragrance['color'] is None) != (fragrance['layers'] == 0)):
        raise ValueError('容素问隐香颜色/层数不符')
    if (type(state['antidotes']) is not dict or set(state['antidotes']) != set(COLORS)
            or any(type(v) is not int or v < 0 for v in state['antidotes'].values())):
        raise ValueError('容素问解药计数非法')
    if (type(state['commands']) is not list or any(type(v) is not str for v in state['commands'])
            or len(state['commands']) != len(set(state['commands']))):
        raise ValueError('容素问操作回执非法')
    if type(state['nodes']) is not dict:
        raise ValueError('容素问节点非法')
    actors = set()
    for key, node in state['nodes'].items():
        expected = {'key', 'kind', 'color', 'template', 'actor', 'position', 'wire', 'claimed', 'next_ms', 'generation'}
        if type(node) is dict and node.get('kind') == 'p3_minion':
            expected.add('shielded')
            if type(node.get('shielded')) is not bool or (node['shielded'] and node['claimed']):
                raise ValueError('高级花奴护盾状态非法')
        if (type(node) is not dict or set(node) != expected or key != node['key']
                or node['kind'] not in ('field', 'p1_minion', 'p2_minion', 'p3_minion', 'antidote', 'dual_antidote')
                or node['color'] not in rules()['colors'][str(context['map_id'])]
                or type(node['actor']) is not int or node['actor'] <= 0 or node['actor'] in actors
                or str(node['actor']) not in context['hp'] or type(node['claimed']) is not bool
                or type(node['generation']) is not int or node['generation'] < 1):
            raise ValueError('容素问节点来源非法')
        actors.add(node['actor'])
        if node['kind'].endswith('minion'):
            template = rules()['minion_templates'][node['kind'][:2]][node['color']]
        elif node['kind'] == 'field':
            template = rules()['field_templates'][str(context['map_id'])][node['color']]
        else:
            template = rules()['antidote_templates'][node['color']]
        if type(node['template']) is not int or node['template'] != template:
            raise ValueError('容素问节点原模板不符')
        if node['kind'] == 'field':
            if type(node['next_ms']) is not int or node['next_ms'] < 0:
                raise ValueError('花田周期非法')
        elif node['next_ms'] is not None:
            raise ValueError('非花田不得带接触周期')
        for field in ('position', 'wire'):
            point = node[field]
            if (type(point) is not list or len(point) != 4
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in point)):
                raise ValueError('容素问节点位置非法')
        if not 0 <= node['wire'][2] < 2**24 or node['wire'][3] != node['position'][3]:
            raise ValueError('容素问节点地形层非法')
    for field in ('flower_mark', 'attack'):
        value = state[field]
        if value is not None and (type(value) is not dict or set(value) != {'at_ms', 'due_ms'}
                or any(type(v) is not int or v < 0 for v in value.values())
                or value['due_ms'] < value['at_ms']):
            raise ValueError('容素问读条非法 ' + field)
    task = state['ground_task']
    if task is not None:
        if (type(task) is not dict or set(task) != {'kind', 'batch', 'points'}
                or task['kind'] not in ('field', 'p1_minion', 'p2_minion', 'p3_minion')
                or type(task['batch']) is not int or task['batch'] != state['batch']
                or type(task['points']) is not list
                or len(task['points']) != len(rules()['colors'][str(context['map_id'])])):
            raise ValueError('容素问地形任务非法')
        for point, color in zip(task['points'], rules()['colors'][str(context['map_id'])]):
            if (type(point) is not dict or set(point) != {'key', 'color', 'x', 'y', 'layer'}
                    or point['color'] != color or point['key'] != f'{task["kind"]}:{task["batch"]}:{color}'
                    or any(type(point[k]) is not int for k in ('x', 'y', 'layer'))):
                raise ValueError('容素问地形点非法')
    control = state['control']
    if control is not None and (type(control) is not dict
            or set(control) != {'at', 'until', 'receipt', 'source', 'round'}
            or any(type(control[k]) not in (int, float) or not math.isfinite(control[k]) for k in ('at', 'until'))
            or control['until'] - control['at'] != rules()['weak_ms'] / 1000
            or type(control['receipt']) is not str or type(control['source']) is not int
            or control['round'] != state['round']):
        raise ValueError('容素问虚弱时刻或来源非法')
    if state['phase'] in ('done', 'closed') and any(state[key] is not None for key in
            ('field_next_ms', 'minion_next_ms', 'fragrance_next_ms', 'heal_next_ms', 'attack_next_ms',
             'flower_mark', 'ground_task', 'control', 'attack')):
        raise ValueError('容素问终态仍有预约')


def current(runtime):
    value = getattr(runtime, 'document_mechanics', None)
    return value if type(value) is RongSuWen else None


def damage_nodes():
    result = {}
    for skill in (295610, 295647, 295607):
        row = resources()['skills'][str(skill)]
        f = row['fields']
        result[str(skill)] = dict(id=skill, fields={key: f[key] for key in (
            'm_eLifeDamageType', 'm_nLifeDamageValue', 'm_fLifeDamageFactor', 'm_fLifeDamageParam', 'm_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory' + str(i)] for i in range(1, 5)],
            original_row_sha256=row['sha256'], source='original RongSuWen direct row, explicit LOCAL callbacks')
    return result


@dataclass(frozen=True)
class RongControl:
    owner: object
    hit: object
    until: float

    def feedback(self, packets):
        return packets


@dataclass(frozen=True)
class RongHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = ''
    key: str = ''
    connected: bool = True
    schedule_ms: int = 0

    @property
    def receipt(self):
        return f'rongsuwen:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.key}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token != self.token or m.saved['round'] != self.round
                or m.saved['serial'] != self.serial or self.source is not m.boss):
            raise ValueError('容素问来袭场次或首领来源已变化')
        if self.kind == 'field' and (self.key not in m.saved['nodes']
                or m.saved['nodes'][self.key]['kind'] != 'field' or m.saved['nodes'][self.key]['claimed']):
            raise ValueError('花田来袭来源已退休')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.connected:
            caster, data = r._npc(self.source), r._npc_data()
            # 花田几何已按持久地形节点捕获，首领仅承载唯一真实敌对来源及原同难度攻防。
            selection = data['nodes'][str(self.skill_id)]['selection']
            selection['distanceMax'] = max(1, selection['distanceMax'], math.dist(caster.position[:3], defender.position[:3]))
            plan = quote_npc_attack(self.skill_id, caster, defender, policy=POLICY, rng=r.rng,
                catalog_data=data, aggregate_combo=False, incoming=incoming,
                incoming_modifiers=incoming_modifiers, now=self.at)
            percent = rules()['direct_max_hp_percent'].get(self.kind, 0)
            if percent:
                additional = defender.max_hp * percent // 100
                hit = plan['hits'][-1]
                total = min(2**31 - 1, hit['incoming_damage'] + additional)
                damage = min(max(0, defender.hp - defender.hp_floor), total)
                after = (defender.hp - damage, defender.max_hp)
                hit.update(original_direct_hit=hit['hit'], hit=True, incoming_damage=total,
                    damage=damage, new_hp=after[0], local_max_hp_component=additional)
                plan.update(damage=damage, incoming_damage=total, new_hp=after, killed=after[0] == 0,
                    local_max_hp_component=additional)
                plan['feedback'] = dict(event37=[(defender.actor_id, damage, after[0], int(hit['critical']))],
                    power_sync=dict(actor=defender.actor_id, powers={0: after, 3: plan['new_dingli']}),
                    unit_dead_actor=defender.actor_id if after[0] == 0 else None)
        else:
            plan = HazardHit.quote(replace(self, damage=0, ordinary_skill=0), defender,
                incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = False
        plan.update(document_receipt=self.receipt, rongsuwen_kind=self.kind, connected=self.connected)
        plan['notes'] = ['容素问原标量因子与明确LOCAL的DoDamage百分比解释，同次职业incoming处理。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('容素问来袭缺少同Store回执')


class RongSuWen:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('容素问原模板不符')
        self.pending = self.issued = self.command = None
        self.read = self.read_signature = None
        self.nodes, self.ground, self.seen = {}, {}, {}
        self.ground_query = self.ground_batch = None
        self.history = []
        self.closed = False

    @property
    def saved(self):
        return self.r.context['rongsuwen']

    @property
    def token(self):
        return self.saved['token']

    @property
    def bound_scope(self):
        return (self.r.c.active[0].entry_skills.actor, self.r.context['map_id'], self.r.scene, self.r.instance)

    def at_ms(self, at=None):
        from native_career_action_read import now
        return round((now(self.r) if at is None else at) * 1000)

    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.r.store.state.powers[0][0] > 0)

    def project(self, npc):
        if npc.actor_id == self.boss['actor']:
            s = self.saved
            nodes = s['nodes'].values()
            # 单人高伤至少经历一次落田、隐香与高级花奴破盾击杀。
            if s['phase'] == 'p1':
                percent = 79 if any(n['kind'] == 'field' for n in nodes) else 80
            elif s['phase'] == 'p2':
                percent = 49 if s['color_cursor'] and any(n['kind'] == 'p2_minion' for n in nodes) else 50
            else:
                percent = 0 if any(n['kind'] == 'p3_minion' and n['claimed'] for n in nodes) else rules()['finish_percent']
            return replace(npc, enemy=s['phase'] not in ('done', 'closed'),
                hp_floor=max(1, (npc.max_hp * percent + 99) // 100))
        node = self.nodes.get(npc.actor_id)
        if node is None:
            return npc
        spec = self.saved['nodes'][node['key']]
        return replace(npc, visible=node['visible'], hp_floor=npc.hp if spec.get('shielded') else npc.hp_floor,
            enemy=spec['kind'].endswith('minion')
            and not spec['claimed'] and node['hp'][0] > 0)

    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('rongsuwen_pending')

    def close_state(self, state, phase):
        state.update(phase=phase, field_next_ms=None, minion_next_ms=None, fragrance_next_ms=None,
            heal_next_ms=None, attack_next_ms=None, flower_mark=None, ground_task=None,
            control=None, attack=None, fragrance=dict(color=None, layers=0))

    def prepare_stage(self, draft, *, resetting=False, rng=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        s = context['rongsuwen']
        if s['phase'] in ('done', 'closed'):
            return
        if draft.powers[0][0] <= 0:
            self.close_state(s, 'closed')
            return
        hp, maximum = context['hp'][str(self.boss['actor'])]
        if hp * 100 < maximum * rules()['finish_percent']:
            self.close_state(s, 'done')
            if self.boss['actor'] not in context['dead']:
                from native_dungeon_units import prepare_death
                prepare_death(self.r, draft, self.boss, self.r.rng if rng is None else rng,
                    at=int(self.r.store.wall_clock()))
            return
        at = self.at_ms()
        if s['phase'] == 'p1' and hp * 100 < maximum * rules()['phase_thresholds'][0]:
            s.update(phase='p2', fragrance_next_ms=at + rules()['fragrance_period_ms'],
                field_next_ms=None, flower_mark=None, ground_task=None, minion_next_ms=at)
        if s['phase'] == 'p3_pending' or (s['phase'] == 'p2' and hp * 100 < maximum * rules()['phase_thresholds'][1]):
            s.update(phase='p3', field_next_ms=at, minion_next_ms=at, ground_task=None)
        for spec in tuple(s['nodes'].values()):
            if (not spec['kind'].endswith('minion') or spec['claimed']
                    or context['hp'][str(spec['actor'])][0] > 0):
                continue
            spec['claimed'] = True
            if spec['kind'] == 'p1_minion':
                s['antidotes'][spec['color']] += 1
            else:
                key = spec['key'] + ':antidote'
                kind = 'dual_antidote' if spec['kind'] == 'p3_minion' else 'antidote'
                self.add_node(draft, key, kind, spec['color'], spec['generation'],
                    dict(position=spec['position'], wire=spec['wire']))

    def store_committed(self):
        # 原finish_phase/installed仍需读取本批节点及HP，下一poll才同步显隐。
        return None

    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('容素问已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()

    def retry(self):
        p = self.pending
        if (self.r.store.state is not p['before'] or self.saved['serial'] != p['serial']
                or self.token != p['token'] or self.saved['round'] != p['round'] or vars(p['draft']) != p['content']):
            raise ValueError('容素问原before/draft/完整内容已变化')
        if p['hit'] is not None:
            p['hit'].validate()
        rng, flow = self.r.rng.getstate(), self.r.flow
        self.r.rng.setstate(p['rng'])
        self.r.flow = p['flow']
        try:
            packets = p['finish']()
        except Exception:
            if self.r.store.state is p['before']:
                self.r.rng.setstate(rng)
                self.r.flow = flow
            raise
        if self.r.store.state is not p['draft']:
            raise ValueError('容素问安装尾段未提交原draft')
        if p['hit'] is not None:
            hit, plan = p['hit'], p['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, key=hit.key, at=hit.at,
                schedule_ms=hit.schedule_ms, committed_at=self.r.clock(), connected=hit.connected,
                damage=plan['damage'], incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'])
            self.history.append(row)
            self.r.emit('rongsuwen_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is p:
            self.pending = None
        self.issued = None
        if not self.closed:
            self.sync_nodes()
        return packets

    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('容素问原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('容素问原玩家阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')

    def marker(self, kind, change, install=None):
        at = self.at_ms()
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        context = draft.travel['instance']
        receipt = f'rongsuwen:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context['casts'] = (context['casts'] + [receipt])[-256:]
        context['rongsuwen']['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.sync_nodes()
            self.r.emit('rongsuwen_marker_committed', marker_kind=kind, receipt=receipt,
                phase=self.saved['phase'], captured_ms=at)
            return [] if install is None else install()
        return self.seal(draft, finish, kind=kind)

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        s = draft.travel['instance']['rongsuwen']
        if hit.kind == 'field':
            spec = s['nodes'][hit.key]
            spec['next_ms'] = hit.schedule_ms + rules()['field_period_ms']
            if hit.connected and s['fragrance']['color'] == spec['color']:
                s['fragrance'] = dict(color=None, layers=0)
        elif hit.kind == 'fragrance_burst':
            s['fragrance'] = dict(color=None, layers=0)
            s['fragrance_next_ms'] = hit.schedule_ms + rules()['fragrance_period_ms']
        else:
            s['attack'] = None
        if control is not None:
            s['control'] = dict(at=hit.at, until=control.until, source=hit.source_actor,
                receipt=hit.receipt, round=hit.round)
        s['serial'] += 1
        self.prepare_stage(draft)
        return None

    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft, finish, kind=hit.kind, hit=hit, plan=plan)

    def prepare_control(self, hit, plan, incoming):
        if hit.kind != 'fragrance_burst' or not hit.connected or plan['killed']:
            return None
        from native_career_incoming import Controller
        entry = self.r.c.active[0].entry_skills
        state = entry.state
        for stage in incoming.stages:
            modifiers = getattr(stage.transition, 'modifiers', {})
            if modifiers.get('immune_control') or modifiers.get('immune_all'):
                return None
            if type(stage.controller) is Controller:
                state = stage.transition.effects.state
                if any(action['kind'] in ('cancel_incoming_control', 'prevent_control')
                       for action in stage.transition.batch.actions):
                    return None
        for lease in state.get('status', {}).get('career_effect_leases', {}).values():
            if (lease['target'] == entry.actor and tuple(lease['scope']) == self.bound_scope
                    and hit.at < lease['until'] and lease.get('modifiers', {}).get('immune_control')):
                return None
        return RongControl(self, hit, hit.at + rules()['weak_ms'] / 1000)

    def install_control(self, control):
        if control.owner is not self or control.hit.receipt not in self.r.context['casts']:
            raise ValueError('容素问虚弱缺少同Store')
        if self.bound():
            self.r.c.active[0].entry_skills.cancel('rongsuwen_fragrance_weak')
        return self.r._notice('隐香过盛，虚弱五秒，可使用已付费解控。')

    def bound(self):
        from native_career_action_read import now
        control = self.saved['control']
        return self.active() and control is not None and now(self.r) < control['until']

    def reject_cast(self, skill):
        if self.pending is not None:
            return '容素问正在重试原Store提案'
        if self.expired() or self.saved['phase'] in ('done', 'closed'):
            return '容素问满层或终态正在结算'
        if not self.bound():
            return None
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        if skill in ESCAPES or input_owned(self.r.c.active[0].entry_skills, skill):
            return None
        from native_dungeon_damage import catalog_from_profile
        row = catalog_from_profile(self.r.c.profile)['nodes'].get(str(skill))
        if row is not None and row['fixed_categories'][0] == 9:
            return None
        return '隐香过盛，等待恢复或使用解控'

    def accepted(self, key, cast):
        if not cast['charged'] or not cast['accepted'] or self.seen.get(key) is cast:
            return []
        self.seen[key] = cast
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        if self.bound() and (key[0] in ESCAPES or input_owned(self.r.c.active[0].entry_skills, key[0])):
            def change(draft):
                draft.travel['instance']['rongsuwen']['control'] = None
            return self.marker('paid_escape', change, lambda: self.r._notice('隐香虚弱已解除。'))
        return []

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def ground_points(self):
        return [{k: v for k, v in p.items() if k != 'color'} for p in self.saved['ground_task']['points']]

    def cancel_ground(self):
        if self.ground_query is not None:
            self.r.terrain.cancel_height(self.ground_query)
        self.ground_query = self.ground_batch = None
        self.ground.clear()

    def poll_ground(self):
        task = self.saved['ground_task']
        if self.ground_batch != task['batch']:
            self.cancel_ground()
            self.ground_batch = task['batch']
        if self.ground:
            return
        points = self.ground_points()
        if self.ground_query is None:
            self.ground_query = self.r.terrain.request(self.r.scene, self.r.mall.actor,
                self.r.context['map_id'], points, round(self.boss['wire'][2]))
            return
        answer = self.r.terrain.take(self.ground_query)
        if answer is None:
            return
        self.ground_query = None
        if answer.get('timeout'):
            return
        if answer['scene'] != self.r.scene:
            raise ValueError('容素问地形场景不符')
        values = {row['key']: row for row in answer['points']}
        ground = {}
        for point in points:
            row = values[point['key']]
            if not row['ok']:
                return
            if ((row['x'], row['y']) != (point['x'], point['y'])
                    or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('容素问地形坐标不符')
            ground[point['key']] = dict(position=[row['x'], row['y'], row['physical_z'], point['layer']],
                wire=[row['x'], row['y'], round(row['wire_z']), point['layer']])
        self.ground = ground

    def prepare_ground(self, kind, point):
        batch = self.saved['batch'] + 1
        map_id = self.r.context['map_id']
        colors = rules()['colors'][str(map_id)]
        boss_x, boss_y, _, layer = self.boss['spawn_physical']
        if kind == 'field':
            wall_id = WALLS[map_id][1][self.boss['row']['boss_id']]
            arena = arenas()[str(map_id)][str(wall_id)]
            marked = (round(point[0]), round(point[1]))
            field_x, field_y = boss_x, boss_y
            if point[3] == layer and region(arena, marked, clearance=0) is not None:
                field_x, field_y = marked
            spacing = rules()['solo_field_spacing_cm']
            heading = 0.0
            if region(arena, (field_x + (len(colors) - 1) * spacing, field_y), clearance=0) is None:
                # 贴墙落点仍保留给第一种颜色，其余花田朝首领出生点排列。
                heading = math.atan2(boss_y - field_y, boss_x - field_x)
            step_x = spacing * math.cos(heading)
            step_y = spacing * math.sin(heading)
        points = []
        for index, color in enumerate(colors):
            if kind == 'field':
                x = field_x + index * step_x
                y = field_y + index * step_y
            else:
                angle = math.pi / 2 + math.pi * index if len(colors) == 2 else math.tau * index / 3
                if kind == 'p3_minion':
                    angle += math.pi / len(colors)
                x = boss_x + rules()['minion_radius_cm'] * math.cos(angle)
                y = boss_y + rules()['minion_radius_cm'] * math.sin(angle)
            points.append(dict(key=f'{kind}:{batch}:{color}', color=color, x=round(x), y=round(y), layer=layer))
        def change(draft):
            s = draft.travel['instance']['rongsuwen']
            s.update(batch=batch, ground_task=dict(kind=kind, batch=batch, points=points))
            if kind == 'field':
                s['flower_mark'] = None
            elif kind == 'p3_minion':
                s['minion_next_ms'] += rules()['field_cycle_ms']
            else:
                s['minion_next_ms'] += rules()['minion_cycle_ms']
        return self.marker('lock_' + kind, change)

    def add_node(self, draft, key, kind, color, generation, ground):
        context = draft.travel['instance']
        if kind.endswith('minion'):
            template = rules()['minion_templates'][kind[:2]][color]
        elif kind == 'field':
            template = rules()['field_templates'][str(context['map_id'])][color]
        else:
            template = rules()['antidote_templates'][color]
        identity = f'{self.r.instance}:{self.token}:{self.saved["round"]}:{key}'
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
        maximum = int(resources()['npcs'][str(template)]['attributes']['nMAX_HP'])
        if key in context['rongsuwen']['nodes'] or str(actor) in context['hp']:
            raise ValueError('容素问生成单位重复')
        context['rongsuwen']['nodes'][key] = dict(key=key, kind=kind, color=color, template=template,
            actor=actor, claimed=False, generation=generation,
            next_ms=self.at_ms() + rules()['field_period_ms'] if kind == 'field' else None,
            **copy.deepcopy(ground))
        if kind == 'p3_minion':
            context['rongsuwen']['nodes'][key]['shielded'] = True
        context['hp'][str(actor)] = [maximum, maximum]

    def start_nodes(self):
        task = self.saved['ground_task']
        def change(draft):
            s = draft.travel['instance']['rongsuwen']
            living = {n['color'] for n in s['nodes'].values() if n['kind'] == 'p3_minion' and not n['claimed']}
            for point in task['points']:
                if task['kind'] == 'p3_minion' and point['color'] in living:
                    continue
                self.add_node(draft, point['key'], task['kind'], point['color'], task['batch'], self.ground[point['key']])
            s['ground_task'] = None
        def install():
            self.cancel_ground()
            packets = self.refresh_nodes()
            if task['kind'] == 'p3_minion':
                packets += self.r._notice('高级花奴免伤，靠近至1.5米内在话本导航破盾，击杀后踩双解药。')
            return packets
        return self.marker('spawn_' + task['kind'], change, install)

    def node(self, spec):
        attrs = resources()['npcs'][str(spec['template'])]['attributes']
        hp = tuple(self.r.context['hp'][str(spec['actor'])])
        dp = int(attrs['nMAX_DINGLI'])
        row = dict(boss_id=2, template_id=spec['template'], name=attrs['szName'], level=int(attrs['nLevel']),
            max_hp=hp[1], skills=[], position=dict(zip(('x', 'y', 'z', 'layer'), spec['wire'])),
            original_definition=dict(attributes=copy.deepcopy(attrs)))
        return dict(actor=spec['actor'], key=spec['key'], row=row, hp=hp, dingli=(dp, dp),
            physical=tuple(spec['position']), wire=tuple(spec['wire']), spawn_physical=tuple(spec['position']),
            spawn_wire=tuple(spec['wire']), visible=False, enemy=False, service=False, target_is_boss=False,
            aggro=False, phase=0, step=None, next_attack=0, last_move=self.r.clock(), skill_ready={}, skill_index=0,
            owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='LOCAL static direction')

    def sync_nodes(self):
        self.boss['hp'] = tuple(self.r.context['hp'][str(self.boss['actor'])])
        for spec in self.saved['nodes'].values():
            node = self.nodes.get(spec['actor'])
            if node is not None:
                node['hp'] = tuple(self.r.context['hp'][str(spec['actor'])])

    def refresh_nodes(self):
        packets = []
        for spec in self.saved['nodes'].values():
            actor = spec['actor']
            if spec['claimed']:
                node = self.nodes.pop(actor, None)
                if node is not None:
                    if self.r.dungeon_units.pop(actor) is not node:
                        raise ValueError('容素问退休registry身份不符')
                    if node['visible']:
                        packets.append(build_npc_leave(actor))
                        node['visible'] = False
                continue
            if actor not in self.nodes:
                self.nodes[actor] = self.r.dungeon_units[actor] = self.node(spec)
            node = self.nodes[actor]
            visible = not spec['claimed'] and node['hp'][0] > 0
            if visible and not node['visible']:
                row = node['row']
                attrs = row['original_definition']['attributes']
                packets.extend([build_npc_spawn(NpcSpawn(actor, row['template_id'], *node['wire'][:3],
                    layer=node['wire'][3], name=row['name'], level=row['level'], hp=node['hp'],
                    camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
                    build_unit_powers(actor, hp=node['hp'], dingli=node['dingli'])])
            elif not visible and node['visible']:
                packets.append(build_npc_leave(actor))
            node['visible'] = visible
            node['enemy'] = visible and spec['kind'].endswith('minion')
        return packets

    def near(self, point, spec, radius):
        origin = spec['position']
        return (point[3] == origin[3] and abs(point[2] - origin[2]) <= rules()['height_cm']
                and math.hypot(point[0] - origin[0], point[1] - origin[1]) <= radius)

    def issue(self, kind, key, point, due, *, connected=True):
        skill = {'ordinary': 295610, 'field': 295647, 'fragrance_burst': 295607}[kind]
        hit = RongHit(self, self.saved['serial'], (self.boss['actor'],), tuple(point), 0,
            skill_id=skill, source_actor=self.boss['actor'], ordinary_skill=skill if connected else 0,
            at=self.r.clock(), token=self.token, round=self.saved['round'], kind=kind, key=key,
            connected=connected, schedule_ms=due)
        from native_juezhi_event_read import capture
        capture(self, hit)
        self.issued = hit
        return self.r._attack(hit.position, environment=hit)

    def expired(self):
        if not self.active() or self.saved['phase'] not in ('p2', 'p3_pending', 'p3'):
            return False
        if self.issued is not None and self.issued.kind != 'fragrance_burst':
            return False
        if self.pending is not None and self.pending['hit'] is not None:
            return self.pending['kind'] == 'fragrance_burst'
        if self.pending is not None and self.pending['kind'] not in ('player_phase', 'career_tick'):
            return False
        limit = rules()['fragrance_limits'][str(self.r.context['map_id'])]
        if (self.saved['fragrance']['layers'] != limit - 1
                or self.at_ms() < self.saved['fragrance_next_ms']):
            return False
        return self.pending is not None or self.next_event()[2] == 'fragrance_next_ms'

    def poll_deadline(self):
        if self.pending is not None and self.pending['kind'] == 'fragrance_burst':
            return self.retry()
        if self.issued is not None and self.issued.kind == 'fragrance_burst':
            return self.r._attack(self.issued.position, environment=self.issued)
        if not self.expired():
            return []
        sample = self.r._sample()
        if sample is None:
            return []
        if self.pending is not None:
            if self.r.store.state is not self.pending['before']:
                raise ValueError('容素问截止不能撤销已提交尾段')
            self.pending = None
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '隐香已满层，本次操作取消。')
        self.r.c.active[0].entry_skills.cancel('rongsuwen_fragrance_deadline')
        packets = self.r._clear_casts()
        return packets + self.issue('fragrance_burst', '', sample[0], self.saved['fragrance_next_ms'])

    def operations(self):
        available = self.active() and self.saved['phase'] not in ('done', 'closed')
        enabled = available and self.pending is None and self.command is None and not self.expired() and not self.bound()
        actions = [dict(id='rongsuwen_clear_' + color, label=f'消除{LABELS[color]}色花田（余{self.saved["antidotes"][color]}）',
            enabled=enabled and self.saved['antidotes'][color] > 0 and self.at_ms() >= self.saved['clear_ready_ms'])
            for color in rules()['colors'][str(self.r.context['map_id'])]]
        if self.saved['phase'] == 'p3':
            actions.insert(0, dict(id='rongsuwen_break', label='破除身边高级花奴的盾（1.5米）',
                enabled=enabled and any(n.get('shielded') for n in self.saved['nodes'].values())))
        return actions

    def geometry(self, s, at):
        sample = self.r._sample()
        if sample is None:
            return None
        zones, units, warnings = [], [], []
        for n in s['nodes'].values():
            if n['claimed']:
                continue
            kind, color = n['kind'], LABELS[n['color']]
            if kind.endswith('minion'):
                name = {'p1_minion':'初', 'p2_minion':'中', 'p3_minion':'高'}[kind]
                units.append(dict(kind=kind, position=n['position'], hp=self.r.context['hp'][str(n['actor'])],
                    radius=100, color=n['color'], label=color+name+('·盾' if n.get('shielded') else '')))
            else:
                field = kind == 'field'
                zones.append(dict(kind='circle', position=n['position'], active=True, available=not field,
                    radius=rules()['field_radius_cm' if field else 'antidote_radius_cm'],
                    label=color+('田' if field else '双药' if kind == 'dual_antidote' else '香药'),
                    detail='同色消香，持续伤害' if field else '靠近拾取'))
        if s['flower_mark']:
            warnings.append(dict(position=sample[0], radius=rules()['field_radius_cm'], label='花田',
                remaining=max(0, s['flower_mark']['due_ms']-at)/1000))
        fragrance = s['fragrance']
        limit = rules()['fragrance_limits'][str(self.r.context['map_id'])]
        guidance = f'{s["phase"].upper()} · {LABELS.get(fragrance["color"], "")}隐香 {fragrance["layers"]}/{limit}'
        if s['field_next_ms'] is not None:
            guidance += f' · 下轮花田 {max(0, s["field_next_ms"]-at)/1000:.1f}秒'
        return dict(kind='flowers', center=self.boss['spawn_physical'], player=sample[0], name='容素问',
            boss=dict(position=self.boss['physical'], hp=self.boss['hp']), zones=zones, units=units, warnings=warnings,
            guidance=guidance, legend='金圈为花田，绿圈为解药。初、中、高表示花奴等级。')

    def snapshot(self):
        at = self.at_ms()
        s = copy.deepcopy(self.saved)
        return dict(kind='miaoyue_rongsuwen', **s, title='容素问', operations=self.operations(),
            pending=self.pending is not None, mode='LOCAL_solo', shared_verified=False,
            next_fragrance_ms=None if s['fragrance_next_ms'] is None else max(0, s['fragrance_next_ms'] - at),
            warning_remaining_ms=None if s['flower_mark'] is None else max(0, s['flower_mark']['due_ms'] - at),
            geometry=self.geometry(s, at),
            text=('每分钟刷新护盾和花田。靠近高级花奴破盾，至少击杀一只，再将首领打到10%以下。踩双药可得消田药并清同色香。'
                  if s['phase'] == 'p3' else '首轮花田落地后可进二阶段，第一次叠香后可进三阶段。击杀初级花奴取消田药，同色花田或解药可消香。'),
            unfinished=resources()['unfinished'])

    def enqueue(self, command):
        if (not self.active() or self.command is not None or self.pending is not None or self.issued is not None
                or command['mechanic_token'] != self.token or command['mechanic_round'] != self.saved['round']):
            raise ValueError('容素问场次已变化或正在提交')
        self.command = copy.deepcopy(command)

    def finish_command(self, command, status, message):
        portal = self.r.c.portal
        with portal.lock:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=message)
        self.command = None

    def command_poll(self, point):
        command = self.command
        if command['command_id'] in self.saved['commands']:
            self.finish_command(command, 'executed', '本次操作已保存。')
            return []
        operation = command['operation']
        if operation == 'rongsuwen_break':
            target = next((n for n in self.saved['nodes'].values()
                if n.get('shielded') and self.near(point, n, rules()['antidote_radius_cm'])), None)
            if target is None or self.saved['phase'] != 'p3' or self.bound():
                self.finish_command(command, 'rejected', '需在带盾高级花奴1.5米内，虚弱期间不能破盾。')
                return []
            def remove_shield(draft):
                state = draft.travel['instance']['rongsuwen']
                state['nodes'][target['key']]['shielded'] = False
                state['commands'].append(command['command_id'])
            def removed():
                message = LABELS[target['color']] + '色高级花奴已破盾，击杀后踩双解药。'
                self.finish_command(command, 'executed', message)
                return self.r._notice(message)
            return self.marker('break_shield', remove_shield, removed)
        colors = rules()['colors'][str(self.r.context['map_id'])]
        color = next((c for c in colors if operation == 'rongsuwen_clear_' + c), None)
        candidates = [spec for spec in self.saved['nodes'].values() if spec['kind'] == 'field'
            and not spec['claimed'] and spec['color'] == color and self.near(point, spec, rules()['clear_radius_cm'])]
        if (color is None or not candidates or self.saved['antidotes'][color] <= 0 or self.bound()
                or self.at_ms() < self.saved['clear_ready_ms'] or self.saved['phase'] in ('done', 'closed')):
            self.finish_command(command, 'rejected', '需要同色解药、范围内花田及冷却就绪。')
            return []
        chosen = min(candidates, key=lambda n: (math.dist(point[:3], n['position'][:3]), n['key']))
        ready = self.at_ms() + rules()['clear_cooldown_ms']
        def change(draft):
            s = draft.travel['instance']['rongsuwen']
            s['nodes'][chosen['key']]['claimed'] = True
            s['antidotes'][color] -= 1
            s['clear_ready_ms'] = ready
            s['commands'].append(command['command_id'])
        def install():
            self.finish_command(command, 'executed', '同色花田已清除。')
            return self.refresh_nodes()
        return self.marker('clear_field', change, install)

    def next_event(self):
        s = self.saved
        events = []
        for name, priority in (('fragrance_next_ms', 0), ('field_next_ms', 2),
                               ('minion_next_ms', 4), ('attack_next_ms', 5), ('heal_next_ms', 6)):
            due = s[name]
            if due is not None and not (name == 'minion_next_ms' and s['ground_task'] is not None):
                events.append((due, priority, name, None))
        if s['flower_mark'] is not None and s['ground_task'] is None:
            events.append((s['flower_mark']['due_ms'], 1, 'flower_due', None))
        if s['attack'] is not None:
            events.append((s['attack']['due_ms'], 3, 'ordinary', None))
        for key, spec in s['nodes'].items():
            if spec['kind'] == 'field' and not spec['claimed']:
                events.append((spec['next_ms'], 1, 'field', key))
        return min(events, default=None, key=lambda row: (row[0], row[1], str(row[3])))

    def poll(self):
        if self.expired():
            return self.poll_deadline()
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        if self.saved['phase'] == 'done':
            packets = self.cleanup()
            packets.append(build_npc_leave(self.boss['actor']))
            self.r.boss = self.r.document_mechanics = None
            self.r.index += 1
            return packets
        sample = self.r._sample()
        if sample is None:
            return []
        point = sample[0]
        leash = int(self.boss['row']['original_definition']['attributes']['nChaseRange'])
        if self.boss['aggro'] and math.dist(point[:3], self.boss['spawn_physical'][:3]) > leash:
            return self.r._reset_leash(point)
        if self.saved['ground_task'] is None and self.ground_batch is not None:
            self.cancel_ground()
        packets = self.refresh_nodes()
        if self.issued is not None:
            return packets + self.r._attack(self.issued.position, environment=self.issued)
        s, at = self.saved, self.at_ms()
        if s['started_ms'] is None:
            if not self.boss['aggro']:
                return packets
            def start(draft):
                state = draft.travel['instance']['rongsuwen']
                state.update(started_ms=at, field_next_ms=at + rules()['first_flower_ms'] if state['phase'] == 'p1' else None,
                    minion_next_ms=at + rules()['first_flower_ms'], heal_next_ms=at + rules()['heal_period_ms'],
                    attack_next_ms=at + rules()['ordinary_period_ms'])
            return packets + self.marker('start', start)
        # 已有地形任务允许来袭期限继续推进，迟到回包不延长既有周期。
        event = self.next_event()
        if event is not None and event[0] <= at:
            due, _, kind, key = event
            if kind == 'field':
                return packets + self.issue('field', key, point, due,
                    connected=self.near(point, s['nodes'][key], rules()['field_radius_cm']))
            if kind == 'ordinary':
                maximum = resources()['skills']['295610']['fields']['m_nNeedsDistanceMax']
                return packets + self.issue('ordinary', '', point, due,
                    connected=point[3] == self.boss['physical'][3]
                    and math.dist(point[:3], self.boss['physical'][:3]) <= maximum)
            if kind == 'flower_due':
                return packets + self.prepare_ground('field', point)
            if kind == 'minion_next_ms':
                return packets + self.prepare_ground(s['phase'] + '_minion', point)
            def change(draft):
                state = draft.travel['instance']['rongsuwen']
                if kind == 'fragrance_next_ms':
                    color = state['fragrance']['color']
                    if color is None:
                        colors = rules()['colors'][str(self.r.context['map_id'])]
                        color = colors[state['color_cursor'] % len(colors)]
                        state['color_cursor'] += 1
                    state['fragrance'] = dict(color=color, layers=state['fragrance']['layers'] + 1)
                    state['fragrance_next_ms'] = due + rules()['fragrance_period_ms']
                elif kind == 'field_next_ms':
                    state['flower_mark'] = dict(at_ms=at, due_ms=at + rules()['flower_warning_ms'])
                    state['field_next_ms'] = due + rules()['field_cycle_ms']
                    for spec in state['nodes'].values():
                        if spec['kind'] == 'p3_minion' and not spec['claimed']:
                            spec['shielded'] = True
                elif kind == 'attack_next_ms':
                    state['attack'] = dict(at_ms=at, due_ms=at + rules()['ordinary_windup_ms'])
                    state['attack_next_ms'] = at + rules()['ordinary_period_ms']
                else:
                    context = draft.travel['instance']
                    hp = context['hp'][str(self.boss['actor'])]
                    living = sum(spec['kind'].endswith('minion') and not spec['claimed']
                        and context['hp'][str(spec['actor'])][0] > 0 for spec in state['nodes'].values())
                    hp[0] = min(hp[1], hp[0] + living * max(1, hp[1] // rules()['heal_divisor']))
                    state['heal_next_ms'] = due + rules()['heal_period_ms']
            return packets + self.marker(kind, change)
        if s['ground_task'] is not None:
            self.poll_ground()
            return packets + (self.start_nodes() if self.ground else [])
        for spec in s['nodes'].values():
            if (not spec['claimed'] and (spec['kind'] == 'dual_antidote'
                    or spec['kind'] == 'antidote' and s['fragrance']['color'] == spec['color'])
                    and self.near(point, spec, rules()['antidote_radius_cm'])):
                def pickup(draft):
                    state = draft.travel['instance']['rongsuwen']
                    node = state['nodes'][spec['key']]
                    if node['kind'] == 'dual_antidote':
                        state['antidotes'][node['color']] += 1
                        node['kind'] = 'antidote'
                    if state['fragrance']['color'] == node['color']:
                        state['fragrance'] = dict(color=None, layers=0)
                        node['claimed'] = True
                return packets + self.marker('antidote_pickup', pickup, self.refresh_nodes)
        if self.command is not None:
            return packets + self.command_poll(point)
        return packets

    def cleanup(self, *, send_leave=True):
        self.cancel_ground()
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '容素问场次已结束。')
        packets = []
        for actor, node in self.nodes.items():
            if self.r.dungeon_units.pop(actor) is not node:
                raise ValueError('容素问清理registry身份不符')
            if node['visible']:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.nodes.clear()
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('rongsuwen_cleanup')
        return packets if send_leave else []
