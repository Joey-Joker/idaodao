"""李青莲文档双指标与独立单人时钟，沿原完整Store安装链。"""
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
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave

MAPS = (11628, 11629)
FIELDS = {'token', 'round', 'serial', 'phase', 'started_ms', 'deadline_ms', 'decay_ticks',
          'boss_drunkenness', 'player_drunkenness', 'drink_layers', 'penalties', 'failure',
          'jar_next_ms', 'crane_next_ms', 'drink_next_ms', 'attack_next_ms', 'drink_until_ms',
          'drink_round', 'drank_round', 'pickup_ready_ms', 'drink_ready_ms', 'held_wine',
          'interaction', 'control', 'ground_task', 'batch', 'cursors', 'nodes', 'commands', 'link_mode'}


def reset_draft(draft):
    context = draft.travel['instance']
    previous = context.get('liqinglian')
    if previous is not None:
        actors = {node['actor'] for node in previous['nodes'].values()}
        for actor in actors:
            context['hp'].pop(str(actor), None)
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]
    context['liqinglian'] = dict(token=uuid.uuid4().hex,
        round=1 if previous is None else previous['round'] + 1,
        serial=0, phase='fight', started_ms=None, deadline_ms=None, decay_ticks=0,
        boss_drunkenness=rules()['boss_initial_drunkenness'],
        player_drunkenness=rules()['player_initial_drunkenness'], drink_layers=0,
        penalties=[], failure=None, jar_next_ms=None, crane_next_ms=None,
        drink_next_ms=None, attack_next_ms=None, drink_until_ms=None,
        drink_round=0, drank_round=0, pickup_ready_ms=0, drink_ready_ms=0, held_wine=0,
        interaction=None, control=None, ground_task=None, batch=0,
        cursors=dict(jar=0, crane=0), nodes={}, commands=[], link_mode='solo_no_peer')


def validate_saved(s, context):
    if type(s) is not dict or set(s) != FIELDS or context['map_id'] not in MAPS:
        raise ValueError('李青莲存档字段或地图不符')
    if (type(s['token']) is not str or len(s['token']) != 32
            or s['phase'] not in ('fight', 'drink', 'failing', 'done', 'closed')
            or s['link_mode'] != 'solo_no_peer'):
        raise ValueError('李青莲场次或单人范围不符')
    for key in ('round', 'serial', 'decay_ticks', 'boss_drunkenness', 'player_drunkenness',
                'drink_layers', 'drink_round', 'drank_round', 'pickup_ready_ms', 'drink_ready_ms',
                'held_wine', 'batch'):
        if type(s[key]) is not int or s[key] < 0:
            raise ValueError('李青莲计数非法 ' + key)
    if (s['round'] < 1 or s['boss_drunkenness'] > rules()['boss_drunkenness_cap']
            or s['held_wine'] > rules()['held_wine_capacity'] or s['drank_round'] > s['drink_round']):
        raise ValueError('李青莲醉意或交互计数不符')
    for key in ('started_ms', 'deadline_ms', 'jar_next_ms', 'crane_next_ms',
                'drink_next_ms', 'attack_next_ms', 'drink_until_ms'):
        if s[key] is not None and (type(s[key]) is not int or s[key] < 0):
            raise ValueError('李青莲持久时刻非法 ' + key)
    if (s['started_ms'] is None) != (s['deadline_ms'] is None):
        raise ValueError('李青莲起点与期限不符')
    if s['started_ms'] is not None and s['deadline_ms']-s['started_ms'] != rules()['encounter_limit_ms']:
        raise ValueError('李青莲200秒窗口不符')
    if (type(s['penalties']) is not list or len(set(s['penalties'])) != len(s['penalties'])
            or any(v not in rules()['hp_penalty_thresholds'] for v in s['penalties'])):
        raise ValueError('李青莲阈值记录不符')
    if (type(s['commands']) is not list or any(type(v) is not str for v in s['commands'])
            or len(set(s['commands'])) != len(s['commands'])):
        raise ValueError('李青莲交互回执不符')
    if (type(s['cursors']) is not dict or set(s['cursors']) != {'jar', 'crane'}
            or any(type(v) is not int or v < 0 for v in s['cursors'].values())):
        raise ValueError('李青莲原摆点游标不符')
    if s['failure'] not in (None, 'deadline', 'boss_sober', 'player_drunk'):
        raise ValueError('李青莲失败来源不符')
    if (s['phase'] == 'failing' and s['failure'] is None
            or s['phase'] == 'done' and s['failure'] is not None):
        raise ValueError('李青莲失败锁存不符')
    if type(s['nodes']) is not dict:
        raise ValueError('李青莲节点集合不符')
    actors = set()
    for key, node in s['nodes'].items():
        if (type(node) is not dict or set(node) != {'key','kind','template','actor','position','wire',
                'claimed','expires_ms','born_ms','flight_ms','direction','endpoint','endpoint_wire','hit'}
                or node['key'] != key or node['kind'] not in ('jar','crane')
                or node['template'] != resources()['families'][str(context['map_id'])][
                    'jar' if node['kind'] == 'jar' else 'stand_crane' if node['flight_ms'] is None else 'fly_crane']
                or type(node['actor']) is not int or node['actor'] <= 0 or node['actor'] in actors
                or str(node['actor']) not in context['hp']
                or type(node['claimed']) is not bool or type(node['hit']) is not bool):
            raise ValueError('李青莲节点来源不符')
        actors.add(node['actor'])
        for name in ('position', 'wire', 'endpoint', 'endpoint_wire'):
            point = node[name]
            if name.startswith('endpoint') and node['kind'] == 'jar' and point is None:
                continue
            if (type(point) is not list or len(point) != 4
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in point)):
                raise ValueError('李青莲节点地形不符')
        if (type(node['born_ms']) is not int or type(node['expires_ms']) is not int
                or node['expires_ms'] < node['born_ms']):
            raise ValueError('李青莲节点期限不符')
        if node['kind'] == 'crane':
            if (type(node['direction']) is not list or len(node['direction']) != 2
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in node['direction'])
                    or node['flight_ms'] is not None and type(node['flight_ms']) is not int):
                raise ValueError('李青莲白鹤朝向或起飞时刻不符')
    task = s['ground_task']
    if task is not None:
        if (type(task) is not dict or set(task) != {'kind','batch','points','direction'}
                or task['batch'] != s['batch'] or task['kind'] not in ('jar','crane')):
            raise ValueError('李青莲地形任务不符')
        for point in task['points']:
            if set(point) != {'key','x','y','layer'} or any(type(point[k]) is not int for k in ('x','y','layer')):
                raise ValueError('李青莲地形请求不符')
    interaction = s['interaction']
    if interaction is not None and (type(interaction) is not dict
            or set(interaction) != {'kind','key','command','started_ms','due_ms','drink_round'}
            or interaction['kind'] not in ('pickup','drink')
            or type(interaction['due_ms']) is not int or interaction['due_ms'] < interaction['started_ms']):
        raise ValueError('李青莲交互读条不符')
    control = s['control']
    if control is not None and (type(control) is not dict
            or set(control) != {'at','until','receipt','source','round'}
            or control['round'] != s['round']
            or any(type(control[k]) not in (int,float) or not math.isfinite(control[k]) for k in ('at','until'))
            or control['until'] < control['at']):
        raise ValueError('李青莲白鹤控制不符')


def damage_nodes():
    result = {}
    for skill in (297601, 297603, 297656):
        row = resources()['skills'][str(skill)]
        f = row['fields']
        result[str(skill)] = dict(id=skill, fields={key:f[key] for key in (
            'm_eLifeDamageType','m_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory'+str(i)] for i in range(1,5)],
            original_row_sha256=row['sha256'], source='李青莲原正伤行；单人酒坛/白鹤调用与循环LOCAL')
    return result


@dataclass(frozen=True)
class LiControl:
    owner: object
    hit: object
    until: float

    def feedback(self, packets):
        return packets


@dataclass(frozen=True)
class LiHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = ''
    key: str = ''
    connected: bool = True
    schedule_ms: int = 0
    origin: tuple = ()
    direction: tuple = ()

    @property
    def receipt(self):
        return f'liqinglian:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.key}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token != self.token or m.saved['round'] != self.round
                or m.saved['serial'] != self.serial or self.source is not m.boss or m.boss['hp'][0] <= 0):
            raise ValueError('李青莲来袭场次或来源已变化')
        if self.key and m.saved['nodes'][self.key]['claimed']:
            raise ValueError('李青莲来袭实体已退休')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.ordinary_skill:
            caster, data = r._npc(self.source), r._npc_data()
            if self.kind in ('jar','crane'):
                # 命中由捕获位置与原几何确定，首领承担同难度攻防。
                selection = data['nodes'][str(self.skill_id)]['selection']
                selection['distanceMax'] = max(1, selection['distanceMax'], math.dist(caster.position[:3], defender.position[:3]))
            plan = quote_npc_attack(self.skill_id, caster, defender, policy=POLICY, rng=r.rng,
                catalog_data=data, aggregate_combo=False, incoming=incoming,
                incoming_modifiers=incoming_modifiers, now=self.at)
        else:
            plan = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = False
        plan.update(document_receipt=self.receipt, liqinglian_kind=self.kind, connected=self.connected)
        plan['notes'] = ['李青莲原伤害标量与捕获几何，同次原职业防御；单人调度LOCAL。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('李青莲来袭缺少同Store回执')


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/tianyuan_liqinglian.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    data = json.loads((Path(__file__).parent / 'static/dungeons/tianyuan_liqinglian_rules.json').read_bytes())
    return {key: row['value'] for key, row in data['rules'].items()}


def current(runtime):
    value = getattr(runtime, 'document_mechanics', None)
    return value if type(value) is LiQingLian else None


class LiQingLian:

    def damage_requirement(self):
        # 保留文档的双指标。按命中前实时醉意折算本次压血所需输出，跨血线扣醉意从下一击生效。
        state = self.saved.copy()
        self.settle_clock(state,self.at_ms())
        drunk = state['boss_drunkenness']
        limit = rules()['victory_boss_drunkenness']
        extra = max(0,60-drunk)
        if drunk<=limit:extra += 10+limit-drunk
        return drunk,extra

    def project(self, npc):
        if npc.actor_id != self.boss['actor']:
            node = self.nodes.get(npc.actor_id)
            return npc if node is None else replace(npc, enemy=False, visible=node['visible'])
        if 'liqinglian_projected' in npc.adapter_notes:return npc
        s = self.saved
        drunk,extra = self.damage_requirement()
        floor = npc.hp if not drunk or s['phase'] in ('drink', 'failing') else rules()['boss_hp_floor']
        return replace(npc, hp_floor=floor, enemy=s['phase'] not in ('done','closed'),
            hp_damage_multiplier=npc.hp_damage_multiplier*100/(100+extra),
            adapter_notes=(*npc.adapter_notes,'liqinglian_projected'))

    def close_state(self, s, phase):
        s.update(phase=phase, jar_next_ms=None, crane_next_ms=None, drink_next_ms=None,
            attack_next_ms=None, drink_until_ms=None, interaction=None, control=None,
            ground_task=None, held_wine=0)
        for node in s['nodes'].values():
            node['claimed'] = True

    def latch_failure(self, s):
        if s['failure'] is None:
            if s['boss_drunkenness'] == 0:
                s['failure'] = 'boss_sober'
            elif s['player_drunkenness'] >= rules()['player_drunkenness_failure']:
                s['failure'] = 'player_drunk'
        if s['failure'] is not None:
            s['phase'] = 'failing'

    def settle_clock(self, s, at):
        if s['phase'] in ('done','closed','failing') or s['started_ms'] is None:
            return
        if at >= s['deadline_ms']:
            s.update(phase='failing', failure='deadline')
            return
        count = max(s['decay_ticks'],(at-s['started_ms']) // rules()['decay_period_ms'])
        s['boss_drunkenness'] = max(0, s['boss_drunkenness']-(count-s['decay_ticks'])*rules()['decay_amount'])
        s['decay_ticks'] = count
        self.latch_failure(s)

    def prepare_stage(self, draft, *, resetting=False, rng=None, captured_ms=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        s = context['liqinglian']
        if s['phase'] in ('done','closed'):
            return
        if draft.powers[0][0] <= 0:
            self.close_state(s, 'closed')
            return
        hp, maximum = context['hp'][str(self.boss['actor'])]
        before_hp = self.r.context['hp'][str(self.boss['actor'])][0]
        at = self.at_ms() if captured_ms is None else captured_ms
        if s['started_ms'] is None and hp < before_hp:
            s.update(started_ms=at, deadline_ms=at+rules()['encounter_limit_ms'],
                jar_next_ms=at+rules()['jar_first_ms'], crane_next_ms=at+rules()['crane_first_ms'],
                drink_next_ms=at+rules()['drink_first_ms'], attack_next_ms=at+rules()['basic_period_ms'])
        self.settle_clock(s, at)
        for threshold in rules()['hp_penalty_thresholds']:
            if threshold not in s['penalties'] and before_hp*100 > maximum*threshold >= hp*100:
                s['penalties'].append(threshold)
                s['boss_drunkenness'] = max(0, s['boss_drunkenness']-rules()['hp_penalty_amount'])
                self.latch_failure(s)
        if s['phase'] == 'failing':
            return
        self.latch_failure(s)
        if (s['phase'] != 'failing' and s['started_ms'] is not None
                and hp*100 < maximum*rules()['victory_hp_percent']
                and s['boss_drunkenness'] > rules()['victory_boss_drunkenness']):
            self.close_state(s, 'done')
            if self.boss['actor'] not in context['dead']:
                from native_dungeon_units import prepare_death
                prepare_death(self.r, draft, self.boss, self.r.rng if rng is None else rng,
                    at=int(self.r.store.wall_clock()))

    def marker(self, kind, change, install=None):
        at = self.at_ms()
        draft = copy.deepcopy(self.r.store.state)
        context = draft.travel['instance']
        s = context['liqinglian']
        self.settle_clock(s, at)
        if s['phase'] != 'failing':
            change(draft)
        receipt = f'liqinglian:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context['casts'] = (context['casts']+[receipt])[-256:]
        s['serial'] += 1
        self.prepare_stage(draft, captured_ms=at)
        def finish():
            self.r._commit(draft)
            self.sync_nodes()
            self.r.emit('liqinglian_marker_committed', marker_kind=kind, receipt=receipt,
                phase=self.saved['phase'], captured_ms=at)
            return [] if install is None or self.saved['phase']=='failing' else install()
        return self.seal(draft, finish, kind=kind)

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        s = draft.travel['instance']['liqinglian']
        if hit.kind == 'jar':
            s['nodes'][hit.key]['claimed'] = True
            if s['interaction'] is not None and s['interaction']['key'] == hit.key:
                s['interaction'] = None
        elif hit.kind == 'crane':
            s['nodes'][hit.key]['hit'] = True
            if control is not None:
                s['interaction'] = None
        else:
            s['attack_next_ms'] = round(hit.at*1000)+rules()['basic_period_ms']
        if control is not None:
            s['control'] = dict(at=hit.at, until=control.until, source=hit.source_actor,
                receipt=hit.receipt, round=hit.round)
        s['serial'] += 1
        self.prepare_stage(draft, captured_ms=round(hit.at*1000))
        return None

    def issue(self, kind, key, point, due, *, connected=True, origin=(), direction=()):
        skill = rules()[dict(basic='basic_skill', jar='jar_explosion_skill', crane='crane_hit_skill')[kind]]
        hit = LiHit(self, self.saved['serial'], (self.boss['actor'],), tuple(point), 0,
            skill_id=skill, source_actor=self.boss['actor'], ordinary_skill=skill if connected else 0,
            at=self.r.clock(), token=self.token, round=self.saved['round'], kind=kind,
            key=key, connected=connected, schedule_ms=due, origin=tuple(origin), direction=tuple(direction))
        from native_juezhi_event_read import capture
        capture(self, hit)
        self.issued = hit
        return self.r._attack(hit.position, environment=hit)

    def expired(self):
        if not self.active():
            return False
        s = self.saved
        return s['phase'] == 'failing' or (s['phase'] not in ('done','closed')
            and s['deadline_ms'] is not None and self.at_ms() >= s['deadline_ms'])

    def poll_deadline(self):
        if self.pending is not None and self.pending['kind'] == 'failure':
            return self.retry()
        if not self.expired():
            return []
        if self.pending is not None:
            if self.r.store.state is not self.pending['before']:
                raise ValueError('李青莲截止不可撤销已提交尾段')
            self.pending = None
        self.issued = self.read = self.read_signature = None
        self.r.c.active[0].entry_skills.cancel('liqinglian_deadline')
        packets = self.r._clear_casts()
        reason = self.saved['failure'] or 'deadline'
        from native_dungeon_failure import prepare, commit
        at = self.r.clock()
        def stage(draft):
            s = draft.travel['instance']['liqinglian']
            s['failure'] = reason
            self.close_state(s, 'closed')
            s['serial'] += 1
        descriptions = dict(deadline='200秒考验已截止', boss_sober='李青莲醉意归零', player_drunk='本人醉意达到100')
        proposal = prepare(self.r, self, f'liqinglian:{self.token}:{self.saved["round"]}:failure',
            descriptions[reason], stage=stage)
        return packets+self.seal(proposal['draft'], lambda: commit(proposal, at=at)+self.cleanup(), kind='failure')

    def near(self, point, origin, radius):
        return (point[3] == origin[3] and abs(point[2]-origin[2]) <= rules()['geometry_height_cm']
            and math.hypot(point[0]-origin[0], point[1]-origin[1]) <= radius)

    def prepare_ground(self, kind):
        s = self.saved
        source_kind = 'jar' if kind == 'jar' else 'stand_crane'
        original = resources()['points'][str(self.r.context['map_id'])][source_kind]
        point = original[s['cursors'][kind] % len(original)]
        batch = s['batch']+1
        key = f'{kind}:{batch}'
        points = [dict(key=key, x=point['x'], y=point['y'], layer=point['layer'])]
        direction = None
        if kind == 'crane':
            dx, dy = self.boss['spawn_physical'][0]-point['x'], self.boss['spawn_physical'][1]-point['y']
            distance = math.hypot(dx, dy)
            direction = [dx/distance, dy/distance]
            points.append(dict(key=key+':end', x=round(point['x']+direction[0]*rules()['crane_flight_distance_cm']),
                y=round(point['y']+direction[1]*rules()['crane_flight_distance_cm']), layer=point['layer']))
        def change(draft):
            state = draft.travel['instance']['liqinglian']
            state.update(batch=batch, ground_task=dict(kind=kind, batch=batch, points=points, direction=direction))
            state[kind+'_next_ms'] = None
            state['cursors'][kind] += 1
        return self.marker('ground_'+kind, change)

    def start_node(self):
        task, at = self.saved['ground_task'], self.at_ms()
        kind, key = task['kind'], task['points'][0]['key']
        template = resources()['families'][str(self.r.context['map_id'])]['jar' if kind=='jar' else 'stand_crane']
        identity = f'{self.r.instance}:{self.token}:{self.saved["round"]}:{key}'
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
        maximum = int(resources()['npcs'][str(template)]['attributes']['nMAX_HP'])
        def change(draft):
            context = draft.travel['instance']
            s = context['liqinglian']
            s['nodes'][key] = dict(key=key, kind=kind, template=template, actor=actor, claimed=False,
                expires_ms=at+rules()['jar_window_ms' if kind=='jar' else 'crane_stand_ms'],
                born_ms=at, flight_ms=None, direction=copy.deepcopy(task['direction']), hit=False,
                endpoint=None if kind=='jar' else list(self.ground[key+':end']['position']),
                endpoint_wire=None if kind=='jar' else list(self.ground[key+':end']['wire']),
                **copy.deepcopy(self.ground[key]))
            context['hp'][str(actor)] = [maximum,maximum]
            s.update(ground_task=None)
            s[kind+'_next_ms'] = at+rules()[kind+'_repeat_ms']
        def install():
            self.cancel_ground()
            return self.refresh_nodes()
        return self.marker('spawn_'+kind, change, install)

    def node(self, spec):
        attrs = resources()['npcs'][str(spec['template'])]['attributes']
        hp = tuple(self.r.context['hp'][str(spec['actor'])])
        dp = int(attrs['nMAX_DINGLI'])
        row = dict(boss_id=2, template_id=spec['template'], name=attrs['szName'], level=int(attrs['nLevel']),
            max_hp=hp[1], skills=[], position=dict(zip(('x','y','z','layer'),spec['wire'])),
            original_definition=dict(attributes=copy.deepcopy(attrs)))
        return dict(actor=spec['actor'], key=spec['key'], row=row, hp=hp, dingli=(dp,dp),
            physical=tuple(spec['position']), wire=tuple(spec['wire']), spawn_physical=tuple(spec['position']),
            spawn_wire=tuple(spec['wire']), visible=False, enemy=False, service=False, target_is_boss=False,
            aggro=False, phase=0, step=None, next_attack=0, last_move=self.r.clock(), skill_ready={}, skill_index=0,
            owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='LOCAL placement direction')

    def begin_flight(self, spec):
        at = self.at_ms()
        template = resources()['families'][str(self.r.context['map_id'])]['fly_crane']
        key = spec['key']+':flight'
        identity = f'{self.r.instance}:{self.token}:{self.saved["round"]}:{key}'
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
        maximum = int(resources()['npcs'][str(template)]['attributes']['nMAX_HP'])
        def change(draft):
            context = draft.travel['instance']
            nodes = context['liqinglian']['nodes']
            nodes[spec['key']]['claimed'] = True
            nodes[key] = dict(copy.deepcopy(spec), key=key, actor=actor, template=template,
                flight_ms=at, expires_ms=at+rules()['crane_flight_ms'])
            context['hp'][str(actor)] = [maximum,maximum]
        def install():
            packets = self.refresh_nodes()
            from native_dungeon_packets import build_npc_move
            packets.append(build_npc_move(actor, spec['wire'], spec['endpoint_wire'],
                math.atan2(spec['direction'][1], spec['direction'][0]),
                speed=round(rules()['crane_flight_distance_cm']*1000/rules()['crane_flight_ms'])))
            return packets
        return self.marker('crane_fly', change, install)

    def crane_position(self, spec, at):
        fraction = min(1., max(0., (at-spec['flight_ms'])/rules()['crane_flight_ms']))
        position = [spec['position'][i]+(spec['endpoint'][i]-spec['position'][i])*fraction for i in range(3)]
        return (*position, spec['position'][3])

    def crane_contact(self, spec, point, at):
        origin = self.crane_position(spec, at)
        dx, dy = point[0]-origin[0], point[1]-origin[1]
        c, s = spec['direction']
        connected = (point[3] == origin[3] and abs(point[2]-origin[2]) <= rules()['geometry_height_cm']
            and 0 <= dx*c+dy*s <= rules()['crane_segment_cm']
            and abs(-dx*s+dy*c) <= rules()['crane_width_cm']/2)
        return connected, origin

    def unclaimed_jar(self):
        return next((node for node in self.saved['nodes'].values() if node['kind']=='jar' and not node['claimed']), None)

    def operations(self):
        s = self.saved
        at = self.at_ms()
        enabled = (self.active() and self.pending is None and self.issued is None
            and self.command is None and s['interaction'] is None and not self.bound() and not self.expired())
        jar = self.unclaimed_jar()
        return [dict(id='liqinglian_pickup', label='取酒', enabled=enabled and jar is not None
                and at < jar['expires_ms'] and at >= s['pickup_ready_ms'] and s['held_wine']==0,
                position=None if jar is None else list(jar['position']), range=rules()['interaction_distance_cm']),
            dict(id='liqinglian_drink', label='对饮', enabled=enabled and s['phase']=='drink' and at < s['drink_until_ms']
                and s['held_wine']>0 and s['drank_round']<s['drink_round'] and at>=s['drink_ready_ms'],
                position=list(self.boss['physical']), range=rules()['interaction_distance_cm'])]

    def snapshot(self):
        drunk,extra = self.damage_requirement()
        status = f'首领醉意{drunk}，压血所需输出'+(f'提高{extra}%。' if extra else '正常。')
        if self.saved['phase']=='drink':status += '吟诗中无敌，持酒靠近对饮。'
        elif drunk<60:status += '取酒后在吟诗时对饮，补至60以上。'
        return dict(kind='tianyuan_liqinglian', **copy.deepcopy(self.saved), title='李青莲',
            pending=self.pending is not None, operations=self.operations(), mode='LOCAL_solo', shared_verified=False,
            damage_requirement=dict(drunkenness=drunk,extra_percent=extra),
            text=status+'200秒内将首领气血压到50%以下，同时保持首领醉意高于50。',
            unfinished=resources()['unfinished'])

    def enqueue(self, command):
        if (not self.active() or self.command is not None or self.pending is not None or self.issued is not None
                or self.saved['interaction'] is not None
                or command['mechanic_token'] != self.token or command['mechanic_round'] != self.saved['round']):
            raise ValueError('李青莲场次已变化或正在提交')
        self.command = copy.deepcopy(command)

    def report_command(self, command_id, status, message):
        portal = self.r.c.portal
        if portal is not None:
            portal.seen[command_id] = status
            portal.last_result = dict(command_id=command_id, status=status, message=message)

    def finish_command(self, command_id, status, message):
        self.report_command(command_id, status, message)
        self.command = None

    def command_poll(self, point):
        command, s, at = self.command, self.saved, self.at_ms()
        command_id = command['command_id']
        if command_id in s['commands']:
            self.finish_command(command_id, 'executed', '本次操作已保存。')
            return []
        kind = command['operation'].removeprefix('liqinglian_')
        if (kind not in ('pickup','drink') or self.bound() or s['interaction'] is not None
                or s['phase'] not in ('fight','drink')):
            self.finish_command(command_id, 'rejected', '当前无法取酒或对饮。')
            return []
        key = ''
        if kind == 'pickup':
            node = self.unclaimed_jar()
            valid = (node is not None and at < node['expires_ms'] and at >= s['pickup_ready_ms']
                and s['held_wine']==0 and self.near(point,node['position'],rules()['interaction_distance_cm']))
            if node is not None:
                key = node['key']
        else:
            valid = (s['phase']=='drink' and at<s['drink_until_ms'] and s['held_wine']>0
                and s['drank_round']<s['drink_round'] and at>=s['drink_ready_ms']
                and self.near(point,self.boss['physical'],rules()['interaction_distance_cm']))
        if not valid:
            self.finish_command(command_id, 'rejected', '需在有效窗口靠近对象，并满足持酒与冷却条件。')
            return []
        def change(draft):
            state = draft.travel['instance']['liqinglian']
            state['commands'].append(command_id)
            state['interaction'] = dict(kind=kind, key=key, command=command_id,
                started_ms=at, due_ms=at+rules()[kind+'_cast_ms'], drink_round=state['drink_round'])
        return self.marker(kind+'_begin', change,
            lambda: self.report_command(command_id, 'executed', '开始取酒。' if kind=='pickup' else '开始对饮。') or [])

    def finish_interaction(self, point):
        s, at = self.saved, self.at_ms()
        interaction = s['interaction']
        kind = interaction['kind']
        if kind == 'pickup':
            node = s['nodes'][interaction['key']]
            valid = (not self.bound() and not node['claimed'] and at<node['expires_ms'] and s['held_wine']==0
                and self.near(point,node['position'],rules()['interaction_distance_cm']))
        else:
            valid = (not self.bound() and s['phase']=='drink' and at<s['drink_until_ms']
                and s['drink_round']==interaction['drink_round'] and s['drank_round']<s['drink_round']
                and s['held_wine']>0 and self.near(point,self.boss['physical'],rules()['interaction_distance_cm']))
        def change(draft):
            state = draft.travel['instance']['liqinglian']
            state['interaction'] = None
            if not valid:
                return
            state[kind+'_ready_ms'] = at+rules()[kind+'_cooldown_ms']
            if kind == 'pickup':
                state['nodes'][interaction['key']]['claimed'] = True
                state['held_wine'] += 1
            else:
                state['held_wine'] -= 1
                state['boss_drunkenness'] = min(rules()['boss_drunkenness_cap'], state['boss_drunkenness']+rules()['drink_boss_gain'])
                state['player_drunkenness'] += rules()['drink_player_gain']
                state['drink_layers'] += rules()['drink_player_layers_gain']
                state['drank_round'] = state['drink_round']
        return self.marker(kind+'_finish' if valid else kind+'_cancel', change, self.refresh_nodes)

    def poll_timers(self, *, has_position):
        s, at = self.saved, self.at_ms()
        if s['started_ms'] is None:
            return None
        if s['drink_until_ms'] is not None and at >= s['drink_until_ms']:
            def end_drink(draft):
                state = draft.travel['instance']['liqinglian']
                state.update(phase='fight', drink_until_ms=None, attack_next_ms=at+rules()['basic_period_ms'])
                if state['interaction'] is not None and state['interaction']['kind']=='drink':
                    state['interaction'] = None
            return self.marker('drink_end', end_drink)
        if not has_position:
            interaction = s['interaction']
            if interaction is not None and interaction['kind'] == 'pickup':
                jar = s['nodes'][interaction['key']]
                if at >= jar['expires_ms']:
                    return self.marker('pickup_cancel',
                        lambda draft: draft.travel['instance']['liqinglian'].update(interaction=None))
            elif self.command is not None and self.command['operation'] == 'liqinglian_pickup':
                jar = self.unclaimed_jar()
                if jar is None or at >= jar['expires_ms']:
                    self.finish_command(self.command['command_id'], 'rejected', '酒坛已过期，取酒已取消。')
                    return []
        if (at-s['started_ms'])//rules()['decay_period_ms'] > s['decay_ticks']:
            return self.marker('decay', lambda draft: None)
        return None

    def poll(self, *, position_ready=True):
        if self.expired():
            return self.poll_deadline()
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        if self.saved['phase'] == 'done':
            packets = self.cleanup()+[build_npc_leave(self.boss['actor'])]
            self.r.boss = self.r.document_mechanics = None
            self.r.index += 1
            return packets
        sample = self.r._sample() if position_ready else None
        point = None if sample is None else sample[0]
        if point is not None and self.boss['aggro']:
            leash = int(self.boss['row']['original_definition']['attributes']['nChaseRange'])
            if math.dist(point[:3], self.boss['spawn_physical'][:3]) > leash:
                return self.r._reset_leash(point)
        if self.saved['ground_task'] is None and self.ground_batch is not None:
            self.cancel_ground()
        packets = self.refresh_nodes()
        if packets:
            return packets
        if self.issued is not None:
            return self.r._attack(self.issued.position, environment=self.issued) if point is not None else []
        timers = self.poll_timers(has_position=point is not None)
        if timers is not None:
            return timers
        s, at = self.saved, self.at_ms()
        if point is None or s['started_ms'] is None:
            return []
        for key, node in s['nodes'].items():
            if node['claimed']:
                continue
            if at>=node['expires_ms']:
                if node['kind']=='jar':
                    return self.issue('jar',key,point,node['expires_ms'],
                        connected=self.near(point,node['position'],rules()['jar_explosion_radius_cm']), origin=node['position'])
                if node['flight_ms'] is None:
                    return self.begin_flight(node)
                return self.marker('crane_retire',
                    lambda d: d.travel['instance']['liqinglian']['nodes'][key].update(claimed=True),self.refresh_nodes)
            if node['kind']=='crane' and node['flight_ms'] is not None and not node['hit']:
                connected, origin = self.crane_contact(node,point,at)
                if connected:
                    return self.issue('crane',key,point,node['flight_ms'],origin=origin,direction=node['direction'])
        if s['interaction'] is not None and at >= s['interaction']['due_ms']:
            return self.finish_interaction(point)
        if self.command is not None and s['interaction'] is None:
            return self.command_poll(point)
        events = []
        for name in ('jar_next_ms','crane_next_ms','drink_next_ms','attack_next_ms'):
            due = s[name]
            if due is None or s['ground_task'] is not None and name in ('jar_next_ms','crane_next_ms'):
                continue
            if name=='attack_next_ms' and (s['phase']=='drink' or not self.near(point,self.boss['physical'],
                    resources()['skills'][str(rules()['basic_skill'])]['fields']['m_nNeedsDistanceMax'])):
                continue
            events.append((due,name))
        event = min(events,default=None)
        if event is not None and event[0]<=at:
            due, kind = event
            if kind in ('jar_next_ms','crane_next_ms'):
                return self.prepare_ground(kind.split('_')[0])
            if kind=='attack_next_ms':
                return self.issue('basic','',point,due)
            def drink(draft):
                state = draft.travel['instance']['liqinglian']
                state.update(phase='drink',drink_until_ms=at+rules()['drink_window_ms'],
                    drink_next_ms=at+rules()['drink_repeat_ms'],drink_round=state['drink_round']+1)
            return self.marker('drink_open',drink)
        if s['ground_task'] is not None:
            self.poll_ground()
            return self.start_node() if self.ground else []
        return []

    def prepare_control(self, hit, plan, incoming):
        if hit.kind != 'crane' or not hit.connected or not plan['hits'][0]['hit'] or plan['killed']:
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
        duration = rules()['crane_bind_ms']
        return LiControl(self, hit, hit.at + duration/1000)


    def install_control(self, control):
        if control.owner is not self or control.hit.receipt not in self.r.context['casts']:
            raise ValueError('李青莲控制缺少同Store')
        if self.bound():
            self.r.c.active[0].entry_skills.cancel('liqinglian_control')
        return self.r._notice('受到白鹤控制，可用已付费解控。')


    def reject_cast(self, skill):
        if self.pending is not None or self.expired():
            return '李青莲正在提交或截止结算'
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
        return '李青莲束缚，等待结束或使用解控'


    def accepted(self, key, cast):
        if not cast['charged'] or not cast['accepted'] or self.seen.get(key) is cast:
            return []
        self.seen[key] = cast
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        if self.bound() and (key[0] in ESCAPES or input_owned(self.r.c.active[0].entry_skills, key[0])):
            return self.marker('paid_escape', lambda d: d.travel['instance']['liqinglian'].update(control=None))
        return []


    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('李青莲原模板不符')
        self.pending = self.issued = self.command = None
        self.read = self.read_signature = None
        self.nodes, self.ground, self.seen = {}, {}, {}
        self.ground_query = self.ground_batch = None
        self.history = []
        self.closed = False


    @property
    def saved(self):
        return self.r.context['liqinglian']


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
            raise DamageRejected('liqinglian_pending')


    def store_committed(self):
        # 原finish_phase/installed仍需读取本批节点及HP，下一poll才同步显隐。
        return None


    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('李青莲已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()


    def retry(self):
        p = self.pending
        if (self.r.store.state is not p['before'] or self.saved['serial'] != p['serial']
                or self.token != p['token'] or self.saved['round'] != p['round'] or vars(p['draft']) != p['content']):
            raise ValueError('李青莲原before/draft/完整内容已变化')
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
            raise ValueError('李青莲安装尾段未提交原draft')
        if p['hit'] is not None:
            hit, plan = p['hit'], p['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, key=hit.key, at=hit.at,
                schedule_ms=hit.schedule_ms, committed_at=self.r.clock(), connected=hit.connected,
                damage=plan['damage'], incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'])
            self.history.append(row)
            self.r.emit('liqinglian_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is p:
            self.pending = None
        self.issued = None
        if not self.closed:
            self.sync_nodes()
            previous = p['before'].travel['instance']['liqinglian']
            old,drunk = previous['boss_drunkenness'],self.saved['boss_drunkenness']
            limit = rules()['victory_boss_drunkenness']
            if self.saved['phase'] in ('fight','drink'):
                if old>limit>=drunk:
                    packets.extend(self.r._notice('李青莲醉意不高于50，伤害要求大幅提高。取酒对饮，补醉后才可通关。'))
                elif old>=60>drunk:
                    packets.extend(self.r._notice('李青莲醉意低于60，压血所需输出开始提高。'))
                elif old<60<=drunk:
                    packets.extend(self.r._notice('李青莲醉意恢复至60以上，伤害要求恢复正常。'))
            interaction = previous['interaction']
            if interaction is not None and self.saved['interaction'] is None:
                kind = interaction['kind']
                label = '取酒' if kind == 'pickup' else '对饮'
                if p['kind'] == kind+'_finish':
                    self.finish_command(interaction['command'], 'executed', label+'已完成。')
                else:
                    self.finish_command(interaction['command'], 'rejected', label+'已取消。')
            elif (p['kind'] == 'drink_end' and self.saved['phase'] == 'fight' and self.command is not None
                    and self.command['operation'] == 'liqinglian_drink'):
                self.finish_command(self.command['command_id'], 'rejected', '吟诗已结束，对饮已取消。')
        return packets


    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('李青莲原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('李青莲原玩家阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')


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
            raise ValueError('李青莲地形场景不符')
        values = {row['key']: row for row in answer['points']}
        ground = {}
        for point in points:
            row = values[point['key']]
            if not row['ok']:
                return
            if ((row['x'], row['y']) != (point['x'], point['y'])
                    or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('李青莲地形坐标不符')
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
        packets = []
        for spec in self.saved['nodes'].values():
            actor = spec['actor']
            if spec['claimed']:
                node = self.nodes.pop(actor, None)
                if node is not None:
                    if self.r.dungeon_units.pop(actor) is not node:
                        raise ValueError('李青莲退休registry身份不符')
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


    def cleanup(self, *, send_leave=True):
        self.cancel_ground()
        if self.command is not None:
            self.finish_command(self.command['command_id'], 'rejected', '李青莲场次已结束。')
        packets = []
        for actor, node in self.nodes.items():
            if self.r.dungeon_units.pop(actor) is not node:
                raise ValueError('李青莲清理registry身份不符')
            if node['visible']:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.nodes.clear()
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('liqinglian_cleanup')
        return packets if send_leave else []

