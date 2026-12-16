"""苏夜来穿柱、红圈与蝴蝶，原同Store和单人LOCAL执行。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import uuid

from native_dungeon_damage import DamageRejected, POLICY, quote_npc_attack
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_unit_powers
import native_dungeon_suyelai_coils as coils
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave



MAPS = (11626, 11627)
PHASES = ('p1', 'p2', 'p3', 'done', 'closed')
FIELDS = {'token', 'round', 'serial', 'phase', 'started_ms', 'column_next_ms', 'column_deadline_ms',
          'column_round', 'column_completed', 'route_index', 'last_column', 'ground_task', 'batch',
          'nodes', 'red_next_ms', 'red', 'control', 'butterfly_next_ms', 'burst_ms',
          'color', 'color_until_ms', 'attack_next_ms', 'link_mode'}


def reset_draft(draft):
    context = draft.travel['instance']
    prior = context.get('suyelai')
    if prior is not None:
        actors = {s['actor'] for s in prior['nodes'].values()}
        for actor in actors:
            context['hp'].pop(str(actor), None)
        context['dead'] = [a for a in context['dead'] if a not in actors]
    context['suyelai'] = dict(token=uuid.uuid4().hex, round=1 if prior is None else prior['round'] + 1,
        serial=0, phase='p1', started_ms=None, column_next_ms=None, column_deadline_ms=None,
        column_round=0, column_completed=0, route_index=0, last_column=None,
        ground_task=None, batch=0, nodes={}, red_next_ms=None, red=None, control=None,
        butterfly_next_ms=None, burst_ms=None, color=None, color_until_ms=None,
        attack_next_ms=None, link_mode='solo_no_peer')


def validate_saved(s, context):
    if type(s) is not dict or set(s) != FIELDS or context['map_id'] not in MAPS:
        raise ValueError('苏夜来存档字段/地图不符')
    if (type(s['token']) is not str or len(s['token']) != 32 or s['phase'] not in PHASES
            or s['link_mode'] != 'solo_no_peer'):
        raise ValueError('苏夜来场次或单人范围不符')
    for key in ('round', 'serial', 'column_round', 'column_completed', 'route_index', 'batch'):
        if type(s[key]) is not int or s[key] < 0:
            raise ValueError('苏夜来计数非法 ' + key)
    if s['round'] < 1 or s['column_completed'] > s['column_round'] or s['route_index'] > 4*s['column_round']:
        raise ValueError('苏夜来轮次不符')
    for key in ('started_ms', 'column_next_ms', 'column_deadline_ms', 'red_next_ms',
                'butterfly_next_ms', 'burst_ms', 'color_until_ms', 'attack_next_ms'):
        if s[key] is not None and (type(s[key]) is not int or s[key] < 0):
            raise ValueError('苏夜来时刻非法 ' + key)
    if s['last_column'] not in (None, 'A', 'B', 'C', 'D') or s['color'] not in (None, *rules()['butterfly_colors']):
        raise ValueError('苏夜来颜色/路线非法')
    if (s['color'] is None) != (s['color_until_ms'] is None):
        raise ValueError('苏夜来颜色期限不符')
    if type(s['nodes']) is not dict:
        raise ValueError('苏夜来实体集合非法')
    actors = set()
    for key, node in s['nodes'].items():
        if (type(node) is not dict or set(node) != {'key','kind','label','template','actor','position','wire','claimed','expires_ms'}
                or node['key'] != key or node['kind'] not in ('column','butterfly','coil')
                or type(node['claimed']) is not bool
                or type(node['actor']) is not int or node['actor'] <= 0 or node['actor'] in actors
                or str(node['actor']) not in context['hp']):
            raise ValueError('苏夜来实体来源非法')
        actors.add(node['actor'])
        for field in ('position','wire'):
            point = node[field]
            if (type(point) is not list or len(point) != 4
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in point)):
                raise ValueError('苏夜来实体坐标非法')
        if node['kind'] == 'coil':
            if (node['template'] != coils.TEMPLATE or node['label'] not in coils.COLORS[context['map_id']]
                    or key not in ('coil:left:'+node['label'], 'coil:right:'+node['label']) or node['expires_ms'] is not None):
                raise ValueError('千丝线圈来源不符')
            continue
        if str(node['template']) not in resources()['npcs']:
            raise ValueError('苏夜来实体模板不符')
        if node['kind'] == 'butterfly':
            if node['label'] not in rules()['butterfly_colors'] or type(node['expires_ms']) is not int:
                raise ValueError('蝴蝶颜色/自杀期限不符')
        elif node['label'] not in rules()['column_route'] or node['expires_ms'] is not None:
            raise ValueError('白柱来源不符')
    if any(n['kind']=='coil' for n in s['nodes'].values()):
        held = 0
        for color in coils.COLORS[context['map_id']]:
            left = s['nodes'].get('coil:left:'+color)
            right = s['nodes'].get('coil:right:'+color)
            if left is None or right is None or right['claimed'] and not left['claimed']:
                raise ValueError('千丝线圈两端不符')
            held += left['claimed'] and not right['claimed']
        if held > 1:
            raise ValueError('单人不能同时持有多根线')
    task = s['ground_task']
    if task is not None:
        if (type(task) is not dict or set(task) != {'kind','batch','points'} or task['batch'] != s['batch']
                or task['kind'] not in ('column','butterfly','coil','pull') or type(task['points']) is not list):
            raise ValueError('苏夜来地形任务非法')
        for point in task['points']:
            if (set(point) != {'key','label','template','x','y','layer'}
                    or any(type(point[k]) is not int for k in ('x','y','layer','template'))):
                raise ValueError('苏夜来地形点非法')
    for name in ('red','control'):
        value = s[name]
        if value is None:
            continue
        expected = {'point','due_ms'} if name == 'red' else {'at','until','receipt','source','round','kind'}
        if type(value) is not dict or set(value) != expected:
            raise ValueError('苏夜来红圈/控制字段非法')
        if name == 'control' and (value['round'] != s['round'] or value['until'] < value['at']
                or not all(type(value[k]) in (int,float) and math.isfinite(value[k]) for k in ('at','until'))):
            raise ValueError('苏夜来控制时间非法')


def damage_nodes():
    row = resources()['skills']['296255']
    f = row['fields']
    return {'296255': dict(id=296255, fields={k:f[k] for k in ('m_eLifeDamageType','m_nLifeDamageValue',
        'm_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor')},
        selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
            range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
        declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
        behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
        fixed_categories=[f['m_nCategory'+str(i)] for i in range(1,5)], original_row_sha256=row['sha256'],
        source='原296255标量；单人红圈调度LOCAL，未知Behavior未冒充恢复')}


@dataclass(frozen=True)
class SuHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = ''
    key: str = ''
    connected: bool = True
    schedule_ms: int = 0

    @property
    def receipt(self):
        return f'suyelai:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.key}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token != self.token or m.saved['round'] != self.round
                or m.saved['serial'] != self.serial or self.source is not m.boss or m.boss['hp'][0] <= 0):
            raise ValueError('苏夜来来袭场次或来源已变化')
        if self.kind == 'wrong_color' and m.saved['nodes'][self.key]['claimed']:
            raise ValueError('苏夜来蝴蝶已消费')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.ordinary_skill:
            caster, data = r._npc(self.source), r._npc_data()
            if self.kind == 'red':
                node = data['nodes'][str(self.skill_id)]
                node['selection']['distanceMax'] = max(1, node['selection']['distanceMax'],
                    math.dist(caster.position[:3], defender.position[:3]))
            plan = quote_npc_attack(self.skill_id, caster, defender, policy=POLICY, rng=r.rng,
                catalog_data=data, aggregate_combo=False, incoming=incoming,
                incoming_modifiers=incoming_modifiers, now=self.at)
        else:
            plan = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
            if not self.connected:
                plan['hits'][0]['hit'] = False
        plan.update(document_receipt=self.receipt, suyelai_kind=self.kind, connected=self.connected)
        plan['notes'] = ['原红圈因子7或独立DOCUMENT/LOCAL固定伤害，同次职业防御和完整尾段。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('苏夜来来袭缺少同Store回执')


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/miaoyue_suyelai.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    data = json.loads((Path(__file__).parent / 'static/dungeons/miaoyue_suyelai_rules.json').read_bytes())
    return {key: row['value'] for key, row in data['rules'].items()}


def unit_attributes(template):
    if template == coils.TEMPLATE:
        from native_dungeon_wanchunliu import resources as medicine
        return medicine()['npcs'][str(template)]['attributes']
    return resources()['npcs'][str(template)]['attributes']


def current(runtime):
    value = getattr(runtime, 'document_mechanics', None)
    return value if type(value) is SuYeLai else None


@dataclass(frozen=True)
class SuControl:
    owner: object
    hit: object
    until: float

    def feedback(self, packets):
        return packets


class SuYeLai:
    def project(self, npc):
        if npc.actor_id != self.boss['actor']:
            node = self.nodes.get(npc.actor_id)
            return npc if node is None else replace(npc, enemy=False, visible=node['visible'])
        s = self.saved
        floor = 0
        if s['phase'] == 'p1' and coils.unfinished(s):
            floor = (npc.max_hp * 89 + 99) // 100
        elif s['phase'] in ('p1','p2'):
            threshold = (npc.max_hp * rules()['first_column_hp_gate'] + 99) // 100
            floor = threshold if not s['column_completed'] else threshold - 1
        return replace(npc, hp_floor=floor, enemy=s['phase'] not in ('done','closed'))

    def close_state(self, state, phase):
        state.update(phase=phase, column_next_ms=None, column_deadline_ms=None, ground_task=None,
            red_next_ms=None, red=None, control=None, butterfly_next_ms=None, burst_ms=None,
            color=None, color_until_ms=None, attack_next_ms=None)
        for node in state['nodes'].values():
            node['claimed'] = True

    def prepare_stage(self, draft, *, resetting=False, rng=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        s = context['suyelai']
        hp, maximum = context['hp'][str(self.boss['actor'])]
        if s['phase'] in ('done','closed'):
            return
        if hp <= 0 or draft.powers[0][0] <= 0:
            self.close_state(s, 'done' if hp <= 0 else 'closed')
            return
        at = self.at_ms()
        if s['started_ms'] is None and hp < maximum:
            s.update(started_ms=at, column_next_ms=at+rules()['first_columns_ms'],
                red_next_ms=at+rules()['red_period_ms'], attack_next_ms=at+rules()['basic_period_ms'])
        if s['phase'] == 'p1' and not coils.unfinished(s) and hp * 100 <= maximum * rules()['phase2_percent']:
            s['phase'] = 'p2'
        if s['phase'] == 'p2' and hp * 100 < maximum * rules()['butterfly_percent']:
            s.update(phase='p3', column_next_ms=None, column_deadline_ms=None, ground_task=None,
                butterfly_next_ms=at)
            for node in s['nodes'].values():
                if node['kind'] == 'column':
                    node['claimed'] = True

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        s = draft.travel['instance']['suyelai']
        if hit.kind == 'red_bind':
            s['red'] = dict(point=list(hit.position), due_ms=round(hit.at*1000)+rules()['red_bind_ms'])
            s['red_next_ms'] = round(hit.at*1000)+rules()['red_period_ms']
        elif hit.kind == 'red':
            s['red'] = None
        elif hit.kind == 'wrong_color':
            s['nodes'][hit.key]['claimed'] = True
        elif hit.kind == 'burst':
            s['burst_ms'] = None
        elif hit.kind == 'basic':
            s['attack_next_ms'] = round(hit.at*1000)+rules()['basic_period_ms']
        if control is not None:
            s['control'] = dict(at=hit.at, until=control.until, source=hit.source_actor,
                receipt=hit.receipt, round=hit.round, kind=hit.kind)
        s['serial'] += 1
        self.prepare_stage(draft)
        return None

    def prepare_control(self, hit, plan, incoming):
        if hit.kind not in ('red_bind','wrong_color') or not hit.connected or plan['killed']:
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
                if any(a['kind'] in ('cancel_incoming_control','prevent_control') for a in stage.transition.batch.actions):
                    return None
        for lease in state.get('status', {}).get('career_effect_leases', {}).values():
            if (lease['target'] == entry.actor and tuple(lease['scope']) == self.bound_scope
                    and hit.at < lease['until'] and lease.get('modifiers', {}).get('immune_control')):
                return None
        duration = rules()['red_bind_ms' if hit.kind == 'red_bind' else 'wrong_color_stun_ms']
        return SuControl(self, hit, hit.at + duration/1000)

    def install_control(self, control):
        if control.owner is not self or control.hit.receipt not in self.r.context['casts']:
            raise ValueError('苏夜来控制缺少同Store')
        if self.bound():
            self.r.c.active[0].entry_skills.cancel('suyelai_control')
        return self.r._notice('被丝线束缚，可用已付费解控。')

    def reject_cast(self, skill):
        if self.pending is not None or self.expired():
            return '苏夜来正在提交或截止结算'
        if not self.bound():
            return None
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        entry = self.r.c.active[0].entry_skills
        if skill in ESCAPES or input_owned(entry, skill):
            return None
        from native_dungeon_damage import catalog_from_profile
        row = catalog_from_profile(self.r.c.profile)['nodes'].get(str(skill))
        if row is not None and row['fixed_categories'][0] == 9:
            return None
        return '苏夜来束缚，等待结束或使用解控'

    def accepted(self, key, cast):
        if not cast['charged'] or not cast['accepted'] or self.seen.get(key) is cast:
            return []
        self.seen[key] = cast
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        if self.bound() and (key[0] in ESCAPES or input_owned(self.r.c.active[0].entry_skills, key[0])):
            return self.marker('paid_escape', lambda d: d.travel['instance']['suyelai'].update(control=None))
        return []

    def issue(self, kind, key, point, due, *, connected=True):
        skill = rules()['basic_skill'] if kind == 'basic' else 296255
        ordinary = skill if kind in ('basic','red') and connected else 0
        damage = {'wrong_color':rules()['wrong_color_damage'], 'burst':rules()['butterfly_explosion_damage']}.get(kind, 0)
        hit = SuHit(self, self.saved['serial'], (self.boss['actor'],), tuple(point), damage if connected else 0,
            skill_id=skill, source_actor=self.boss['actor'], ordinary_skill=ordinary, at=self.r.clock(),
            token=self.token, round=self.saved['round'], kind=kind, key=key, connected=connected, schedule_ms=due)
        from native_juezhi_event_read import capture
        capture(self, hit)
        self.issued = hit
        return self.r._attack(hit.position, environment=hit)

    def expired(self):
        if not self.active():
            return False
        s = self.saved
        column = s['column_deadline_ms']
        burst = s['burst_ms']
        return (column is not None and self.at_ms() >= column
            or burst is not None and self.at_ms() >= burst)

    def cancel_uncommitted(self):
        if self.pending is not None:
            if self.r.store.state is not self.pending['before']:
                raise ValueError('苏夜来截止不能撤销已提交尾段')
            self.pending = None
        self.issued = self.read = self.read_signature = None
        self.r.c.active[0].entry_skills.cancel('suyelai_deadline')
        return self.r._clear_casts()

    def poll_deadline(self):
        if self.pending is not None and self.pending['kind'] in ('failure','burst'):
            return self.retry()
        if self.issued is not None and self.issued.kind == 'burst':
            return self.r._attack(self.issued.position, environment=self.issued)
        if not self.expired():
            return []
        packets = self.cancel_uncommitted()
        if self.saved['column_deadline_ms'] is not None and self.at_ms() >= self.saved['column_deadline_ms']:
            from native_dungeon_failure import prepare, commit
            at = self.r.clock()
            def stage(draft):
                self.close_state(draft.travel['instance']['suyelai'], 'closed')
                draft.travel['instance']['suyelai']['serial'] += 1
            proposal = prepare(self.r, self, f'suyelai:{self.token}:{self.saved["round"]}:column_failure',
                '白柱穿线25秒窗口已结束', stage=stage)
            return packets + self.seal(proposal['draft'], lambda: commit(proposal, at=at)+self.cleanup(), kind='failure')
        sample = self.r._sample()
        if sample is None:
            return packets
        return packets + self.issue('burst', str(self.saved['batch']), sample[0], self.saved['burst_ms'])

    def prepare_ground(self, kind):
        batch = self.saved['batch'] + 1
        layer = self.boss['spawn_physical'][3]
        if kind == 'coil':
            points = coils.points(self.r.context['map_id'], self.boss['spawn_physical'])
        elif kind == 'column':
            points = [dict(key=f'column:{batch}:{p["key"]}', label=p['key'], template=p['template'],
                x=p['x'], y=p['y'], layer=layer) for p in resources()['points'][str(self.r.context['map_id'])]]
        else:
            colors = rules()['butterfly_colors'] * rules()['butterfly_copies_per_color']
            x, y = self.boss['spawn_physical'][:2]
            points = [dict(key=f'butterfly:{batch}:{i}', label=color, template=rules()['butterfly_templates'][color],
                x=round(x+rules()['butterfly_radius_cm']*math.cos(math.tau*i/len(colors))),
                y=round(y+rules()['butterfly_radius_cm']*math.sin(math.tau*i/len(colors))), layer=layer)
                for i, color in enumerate(colors)]
        def change(draft):
            s = draft.travel['instance']['suyelai']
            s.update(batch=batch, ground_task=dict(kind=kind, batch=batch, points=points))
            if kind != 'coil':
                s['column_next_ms' if kind == 'column' else 'butterfly_next_ms'] = None
        return self.marker('ground_' + kind, change)

    def start_nodes(self):
        task, at = self.saved['ground_task'], self.at_ms()
        if task['kind'] == 'pull':
            return self.coils.pulled(task)
        def change(draft):
            context = draft.travel['instance']
            s = context['suyelai']
            for node in s['nodes'].values():
                if node['kind'] != 'coil':
                    node['claimed'] = True
            for point in task['points']:
                key = point['key']
                identity = f'{self.r.instance}:{self.token}:{self.saved["round"]}:{key}'
                actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
                maximum = int(unit_attributes(point['template'])['nMAX_HP'])
                s['nodes'][key] = dict(key=key, kind=task['kind'], label=point['label'], template=point['template'],
                    actor=actor, claimed=False, expires_ms=at+rules()['butterfly_lifetime_ms'] if task['kind']=='butterfly' else None,
                    **copy.deepcopy(self.ground[key]))
                context['hp'][str(actor)] = [maximum, maximum]
            s['ground_task'] = None
            if task['kind'] == 'column':
                s.update(column_round=s['column_round']+1, route_index=0, last_column=None,
                    column_deadline_ms=at+rules()['column_window_ms'])
            elif task['kind'] == 'butterfly':
                s.update(burst_ms=at+rules()['butterfly_explosion_ms'],
                    butterfly_next_ms=at+rules()['butterfly_period_ms'])
        def install():
            self.cancel_ground()
            packets = self.refresh_nodes()
            if task['kind'] == 'coil':
                packets += self.r._notice('千丝线阵，先拿左圈再到右侧同色圈，超过10米拉回右端。')
            return packets
        return self.marker('spawn_' + task['kind'], change, install)

    def node(self, spec):
        attrs = unit_attributes(spec['template'])
        hp = tuple(self.r.context['hp'][str(spec['actor'])])
        dp = int(attrs['nMAX_DINGLI'])
        name = coils.name(spec) if spec['kind']=='coil' else attrs['szName']
        row = dict(boss_id=3, template_id=spec['template'], name=name, level=int(attrs['nLevel']),
            max_hp=hp[1], skills=[], position=dict(zip(('x','y','z','layer'), spec['wire'])),
            original_definition=dict(attributes=copy.deepcopy(attrs)))
        return dict(actor=spec['actor'], key=spec['key'], row=row, hp=hp, dingli=(dp,dp),
            physical=tuple(spec['position']), wire=tuple(spec['wire']), spawn_physical=tuple(spec['position']),
            spawn_wire=tuple(spec['wire']), visible=False, enemy=False, service=False, target_is_boss=False,
            aggro=False, phase=0, step=None, next_attack=0, last_move=self.r.clock(), skill_ready={}, skill_index=0,
            owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='LOCAL static direction')

    def touch_column(self, spec):
        label = spec['label']
        s = self.saved
        if s['last_column'] == label or rules()['column_route'][s['route_index'] % 4] != label:
            return []
        def change(draft):
            state = draft.travel['instance']['suyelai']
            state['route_index'] += 1
            state['last_column'] = label
            if state['route_index'] == len(rules()['column_route']) * state['column_round']:
                state.update(column_completed=state['column_round'], column_deadline_ms=None,
                    column_next_ms=self.at_ms()+rules()['column_repeat_ms'])
                for node in state['nodes'].values():
                    node['claimed'] = True
        return self.marker('column_' + label, change, self.refresh_nodes)

    def touch_butterfly(self, spec, point):
        s, at = self.saved, self.at_ms()
        if s['color'] is not None and s['color'] != spec['label']:
            return self.issue('wrong_color', spec['key'], point, at)
        healing = s['color'] is not None
        def change(draft):
            state = draft.travel['instance']['suyelai']
            state['nodes'][spec['key']]['claimed'] = True
            state.update(color=spec['label'], color_until_ms=at+rules()['color_buff_ms'])
            if healing:
                hp, maximum = draft.powers[0]
                draft.powers[0] = (min(maximum, hp+maximum*rules()['same_color_heal_percent']//100), maximum)
        def install():
            self.r.effect.powers[0] = self.r.store.state.powers[0]
            return self.refresh_nodes()+[build_unit_powers(self.r.mall.actor, hp=self.r.store.state.powers[0])]
        return self.marker('same_color_heal' if healing else 'color_pickup', change, install)

    def poll(self):
        if self.expired():
            return self.poll_deadline()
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
        if self.saved['ground_task'] is None and self.ground_batch is not None:
            self.cancel_ground()
        packets = self.refresh_nodes()
        if self.issued is not None:
            return packets+self.r._attack(self.issued.position, environment=self.issued)
        s, at = self.saved, self.at_ms()
        if s['started_ms'] is not None and s['batch']==0:
            return packets+self.prepare_ground('coil')
        if s['color_until_ms'] is not None and at >= s['color_until_ms']:
            return packets+self.marker('color_expired', lambda d: d.travel['instance']['suyelai'].update(color=None,color_until_ms=None))
        expired = [k for k,n in s['nodes'].items() if not n['claimed'] and n['expires_ms'] is not None and at >= n['expires_ms']]
        if expired:
            def retire(draft):
                for key in expired:
                    draft.travel['instance']['suyelai']['nodes'][key]['claimed'] = True
            return packets+self.marker('butterfly_retired', retire, self.refresh_nodes)
        events = []
        for name in ('column_next_ms','butterfly_next_ms','red_next_ms','attack_next_ms'):
            due = s[name]
            if due is None:
                continue
            if name == 'attack_next_ms' and math.dist(point[:3], self.boss['physical'][:3]) > rules()['basic_radius_cm']:
                continue
            if name in ('column_next_ms','butterfly_next_ms') and s['ground_task'] is not None:
                continue
            events.append((due,name))
        if s['red'] is not None:
            events.append((s['red']['due_ms'],'red'))
        event = min(events, default=None)
        if event is not None and event[0] <= at:
            due, kind = event
            if kind in ('column_next_ms','butterfly_next_ms'):
                return packets+self.prepare_ground('column' if kind=='column_next_ms' else 'butterfly')
            if kind == 'red_next_ms':
                return packets+self.issue('red_bind','',point,due)
            if kind == 'attack_next_ms':
                return packets+self.issue('basic','',point,due)
            return packets+self.issue('red','',point,due, connected=self.near(point,
                dict(position=s['red']['point']), rules()['red_radius_cm']))
        if s['ground_task'] is not None:
            self.poll_ground()
            return packets+(self.start_nodes() if self.ground else [])
        if not self.bound():
            if any(coils.pairs(s)):
                return packets+self.coils.poll(point)
            for spec in s['nodes'].values():
                radius = rules()['column_radius_cm' if spec['kind']=='column' else 'butterfly_touch_cm']
                if not spec['claimed'] and self.near(point,spec,radius):
                    return packets+(self.touch_column(spec) if spec['kind']=='column' else self.touch_butterfly(spec,point))
        return packets

    def snapshot(self):
        state = copy.deepcopy(self.saved)
        route = rules()['column_route'] * state['column_round']
        next_label = route[state['route_index']] if state['column_deadline_ms'] is not None else None
        points = resources()['points'][str(self.r.context['map_id'])]
        return dict(kind='miaoyue_suyelai', **state, title='苏夜来', operations=[],
            pending=self.pending is not None, mode='LOCAL_solo', shared_verified=False,
            participants=[self.r.mall.actor], route_points=copy.deepcopy(points), next_column=next_label,
            geometry=self.coils.geometry(state,next_label),
            text=('单人从左侧拿一根线，靠近同色右圈1.5米配对。完成全部配对解除89%保底并开放穿柱。'
                  if any(coils.pairs(state)) else '本人依次接近A/B/C/D原白柱，下一轮重复次数增加。同色蝴蝶回血，异色受伤。'),
            unfinished=resources()['unfinished'])



    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('苏夜来原模板不符')
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.nodes, self.ground, self.seen = {}, {}, {}
        self.ground_query = self.ground_batch = None
        self.history = []
        self.coils = coils.Coils(self)
        self.closed = False


    @property
    def saved(self):
        return self.r.context['suyelai']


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


    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('suyelai_pending')


    def store_committed(self):
        # 原finish_phase/installed仍需读取本批节点及HP，下一poll才同步显隐。
        return None


    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('苏夜来已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()


    def retry(self):
        p = self.pending
        if (self.r.store.state is not p['before'] or self.saved['serial'] != p['serial']
                or self.token != p['token'] or self.saved['round'] != p['round'] or vars(p['draft']) != p['content']):
            raise ValueError('苏夜来原before/draft/完整内容已变化')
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
            raise ValueError('苏夜来安装尾段未提交原draft')
        if p['hit'] is not None:
            hit, plan = p['hit'], p['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, key=hit.key, at=hit.at,
                schedule_ms=hit.schedule_ms, committed_at=self.r.clock(), connected=hit.connected,
                damage=plan['damage'], incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'])
            self.history.append(row)
            self.r.emit('suyelai_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is p:
            self.pending = None
        self.issued = None
        if not self.closed:
            self.sync_nodes()
        return packets


    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('苏夜来原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('苏夜来原玩家阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')


    def marker(self, kind, change, install=None):
        at = self.at_ms()
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        context = draft.travel['instance']
        receipt = f'suyelai:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context['casts'] = (context['casts'] + [receipt])[-256:]
        context['suyelai']['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.sync_nodes()
            self.r.emit('suyelai_marker_committed', marker_kind=kind, receipt=receipt,
                phase=self.saved['phase'], captured_ms=at)
            return [] if install is None else install()
        return self.seal(draft, finish, kind=kind)


    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft, finish, kind=hit.kind, hit=hit, plan=plan)


    def bound(self):
        from native_career_action_read import now
        control = self.saved['control']
        return self.active() and control is not None and now(self.r) < control['until']


    def open_stage(self, job, position):
        return None, []


    def inside(self, job, position):
        return None


    def block(self, job, position, plan):
        return None


    def ground_points(self):
        return [{k: p[k] for k in ('key','x','y','layer')} for p in self.saved['ground_task']['points']]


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
            raise ValueError('苏夜来地形场景不符')
        values = {row['key']: row for row in answer['points']}
        ground = {}
        for point in points:
            row = values[point['key']]
            if not row['ok']:
                return
            if ((row['x'], row['y']) != (point['x'], point['y'])
                    or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('苏夜来地形坐标不符')
            ground[point['key']] = dict(position=[row['x'], row['y'], row['physical_z'], point['layer']],
                wire=[row['x'], row['y'], round(row['wire_z']), point['layer']])
        self.ground = ground


    def sync_nodes(self):
        self.boss['hp'] = tuple(self.r.context['hp'][str(self.boss['actor'])])
        for spec in self.saved['nodes'].values():
            node = self.nodes.get(spec['actor'])
            if node is not None:
                node['hp'] = tuple(self.r.context['hp'][str(spec['actor'])])


    def refresh_nodes(self):
        packets = self.coils.sync()
        for spec in self.saved['nodes'].values():
            actor = spec['actor']
            if spec['claimed']:
                node = self.nodes.pop(actor, None)
                if node is not None:
                    if self.r.dungeon_units.pop(actor) is not node:
                        raise ValueError('苏夜来退休registry身份不符')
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
            node['enemy'] = visible and False
        return packets


    def near(self, point, spec, radius):
        origin = spec['position']
        return (point[3] == origin[3] and abs(point[2] - origin[2]) <= rules()['height_cm']
                and math.hypot(point[0] - origin[0], point[1] - origin[1]) <= radius)


    def cleanup(self, *, send_leave=True):
        self.cancel_ground()
        packets = self.coils.clear()
        for actor, node in self.nodes.items():
            if self.r.dungeon_units.pop(actor) is not node:
                raise ValueError('苏夜来清理registry身份不符')
            if node['visible']:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.nodes.clear()
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('suyelai_cleanup')
        return packets if send_leave else []
