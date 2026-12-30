"""朱雀的单人开场、幻影破定与三战区。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import uuid

from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_damage import DamageRejected, POLICY, quote_npc_attack
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_npc_move, build_npc_stop, build_unit_powers
from native_dungeon_zhuque_planes import PlaneBattle, validate_saved as validate_planes
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn

MAPS = (11628, 11629)
FIELDS = {'token', 'round', 'serial', 'phase', 'started_ms', 'fengyi', 'fengyi_next_ms',
    'burns', 'jump_next_ms', 'jump_round', 'jump_index', 'ground_task', 'jump', 'cast',
    'attack_next_ms', 'position', 'wire', 'direction'}
MIRROR_FIELDS = {'mirror_next_ms', 'mirror'}
PHANTOM_PHASES = ('p2_ready', 'p2', 'p2_expired')
PLANE_PHASES = ('p3_ready', 'p3')
PHANTOM_FIELDS = FIELDS | MIRROR_FIELDS | {'phantom'}


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/tianyuan_zhuque.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    data = json.loads((Path(__file__).parent / 'static/dungeons/tianyuan_zhuque_rules.json').read_bytes())
    return {k: row['value'] for k, row in data['rules'].items()}


def phantom_template(map_id):
    return resources()['phantoms'][str(map_id)]


def reset_draft(draft):
    context = draft.travel['instance']
    prior = context.get('zhuque')
    if prior is not None and prior.get('phantom') is not None:
        context['hp'].pop(str(prior['phantom']['actor']), None)
    if prior is not None and prior.get('planes') is not None:
        actors = {unit['actor'] for unit in prior['planes']['units']}
        for actor in actors:
            context['hp'].pop(str(actor), None)
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]
    context['zhuque'] = dict(token=uuid.uuid4().hex, round=1 if prior is None else prior['round']+1,
        serial=0, phase='p1', started_ms=None, fengyi=rules()['fengyi_initial'], fengyi_next_ms=None,
        burns=0, jump_next_ms=None, jump_round=0, jump_index=0, ground_task=None, jump=None,
        cast=None, attack_next_ms=None, position=None, wire=None, direction=0.,
        mirror_next_ms=None, mirror=None, phantom=None, planes=None)


def validate_saved(s, context, actor=None):
    if (type(s) is not dict or set(s) not in (FIELDS, FIELDS | MIRROR_FIELDS, PHANTOM_FIELDS, PHANTOM_FIELDS | {'planes'})
            or context['map_id'] not in MAPS):
        raise ValueError('朱雀存档字段或地图不符')
    if (type(s['token']) is not str or len(s['token']) != 32
            or s['phase'] not in ('p1','later_pending','done','closed',*PHANTOM_PHASES,*PLANE_PHASES)):
        raise ValueError('朱雀场次或阶段不符')
    for key in ('round','serial','fengyi','burns','jump_round','jump_index'):
        if type(s[key]) is not int or s[key] < 0:
            raise ValueError('朱雀计数非法 '+key)
    if s['round'] < 1 or s['fengyi'] > rules()['fengyi_max'] or s['jump_index'] > 3:
        raise ValueError('朱雀凤仪或三跳计数非法')
    for key in ('started_ms','fengyi_next_ms','jump_next_ms','attack_next_ms'):
        if s[key] is not None and (type(s[key]) is not int or s[key] < 0):
            raise ValueError('朱雀时刻非法 '+key)
    for key in ('position','wire'):
        point = s[key]
        if point is not None and (type(point) is not list or len(point) != 4
                or any(type(v) not in (int,float) or not math.isfinite(v) for v in point)):
            raise ValueError('朱雀位置非法')
    if (s['position'] is None) != (s['wire'] is None) or not math.isfinite(s['direction']):
        raise ValueError('朱雀位置及朝向不符')
    task = s['ground_task']
    if task is not None:
        if type(task) is not dict or set(task) != {'round','direction','points'} or task['round'] != s['jump_round']:
            raise ValueError('朱雀落点任务不符')
        if len(task['points']) != 3 or not math.isfinite(task['direction']):
            raise ValueError('朱雀三落点不齐')
        for i, point in enumerate(task['points']):
            if set(point) != {'key','x','y','layer'} or point['key'] != 'zhuque:'+str(i):
                raise ValueError('朱雀落点标识不符')
            if any(type(point[k]) is not int for k in ('x','y','layer')):
                raise ValueError('朱雀落点字段不符')
    jump = s['jump']
    if jump is not None:
        if set(jump) != {'direction','points','due_ms'} or len(jump['points']) != 3 or type(jump['due_ms']) is not int:
            raise ValueError('朱雀三跳状态不符')
        for point in jump['points']:
            if set(point) != {'position','wire'} or any(len(point[k]) != 4 for k in point):
                raise ValueError('朱雀三跳地形字段不符')
    cast = s['cast']
    if cast is not None and (set(cast) != {'due_ms','start_ms','origin','direction','burns'}
            or cast['due_ms'] - cast['start_ms'] != rules()['burn_windup_ms'] or cast['burns'] != s['burns']):
        raise ValueError('朱雀烬劫读条不符')
    next_mirror = s.get('mirror_next_ms')
    if next_mirror is not None and (type(next_mirror) is not int or next_mirror < 0 or s['phase'] != 'p1'):
        raise ValueError('朱雀六镜排程不符')
    mirror = s.get('mirror')
    if mirror is not None and (type(mirror) is not dict or set(mirror) != {'start_ms','end_ms','direction','pressure_pending'}
            or type(mirror['start_ms']) is not int or mirror['start_ms'] < 0 or type(mirror['end_ms']) is not int
            or mirror['end_ms']-mirror['start_ms'] != rules()['mirror_duration_ms']
            or not math.isfinite(mirror['direction']) or type(mirror['pressure_pending']) is not bool
            or s['phase'] != 'p1' or next_mirror is not None or any(s[k] is not None for k in ('cast','jump','ground_task'))):
        raise ValueError('朱雀六镜读条不符')
    phantom = s.get('phantom')
    live = s['phase'] == 'p2'
    if (phantom is not None) != (live or s['phase'] == 'p2_expired'):
        raise ValueError('朱雀幻影与阶段不符')
    if phantom is not None:
        if (type(phantom) is not dict or set(phantom) != {'actor','owner','start_ms','end_ms','dingli','position','wire'}
                or type(phantom['actor']) is not int or phantom['actor'] >> 48 != 2
                or type(phantom['owner']) is not int or phantom['owner'] <= 0 or actor is not None and phantom['owner'] != actor
                or type(phantom['start_ms']) is not int or phantom['start_ms'] < 0 or type(phantom['end_ms']) is not int
                or phantom['end_ms']-phantom['start_ms'] != rules()['phantom_window_ms']):
            raise ValueError('朱雀幻影身份或计时不符')
        attributes = phantom_template(context['map_id'])['attributes']
        dp, maximum = phantom['dingli']
        hp = int(attributes['nMAX_HP'])
        if (type(dp) is not int or type(maximum) is not int or not 0 < dp <= maximum or maximum != int(attributes['nMAX_DINGLI'])
                or context['hp'].get(str(phantom['actor'])) != ([hp,hp] if live else None)):
            raise ValueError('朱雀幻影气血或定力不符')
        for key in ('position','wire'):
            point = phantom[key]
            if type(point) is not list or len(point) != 4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in point):
                raise ValueError('朱雀幻影地形位置不符')
    validate_planes(s.get('planes'), context, s['phase'])


def damage_nodes():
    nodes = {}
    for key, row in resources()['skills'].items():
        f = row['fields']
        nodes[key] = dict(id=int(key), fields={k:f[k] for k in ('m_eLifeDamageType','m_nLifeDamageValue',
            'm_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory'+str(i)] for i in range(1,5)], original_row_sha256=row['sha256'],
            source='朱雀原伤害标量；本地独立排程与几何，不声称原完整Behavior调用')
    return nodes


def current(runtime):
    value = getattr(runtime, 'document_mechanics', None)
    return value if type(value) is ZhuQue else None


@dataclass(frozen=True)
class ZhuHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = ''
    connected: bool = True
    schedule_ms: int = 0
    origin: tuple = ()
    origin_wire: tuple = ()
    direction: float = 0.
    index: int = 0
    multiplier: int = 100

    @property
    def receipt(self):
        return f'zhuque:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.index}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token != self.token or m.saved['round'] != self.round
                or m.saved['serial'] != self.serial or m.boss['hp'][0] <= 0):
            raise ValueError('朱雀来袭来源或场次变化')
        if self.kind == 'plane_basic':
            unit = m.planes.active_unit(self.position, at=m.at_ms(self.at))
            source = self.source
            if (unit is None or unit['actor'] != self.source_actor or unit['next_ms'] != self.schedule_ms
                    or source is None or source is not m.planes.nodes.get(self.source_actor) or source['hp'][0] <= 0):
                raise ValueError('朱雀战区来袭来源已变化')
        elif self.source is not m.boss:
            raise ValueError('朱雀来袭本体已变化')
        if self.kind == 'mirror_pressure':
            mirror = m.saved['mirror']
            if (mirror is None or not mirror['pressure_pending'] or self.schedule_ms != mirror['start_ms']+rules()['mirror_pressure_ms']
                    or not self.schedule_ms <= m.at_ms(self.at) < mirror['end_ms']):
                raise ValueError('朱雀六镜压制来源已变化')
        if self.kind == 'phantom_failure' and (m.saved['phase'] != 'p2_expired'
                or self.schedule_ms != m.saved['phantom']['end_ms'] or m.at_ms(self.at) < self.schedule_ms):
            raise ValueError('朱雀幻影超时结算来源已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        if self.ordinary_skill:
            r = self.controller.r
            data = copy.deepcopy(r._npc_data())
            node = data['nodes'][str(self.skill_id)]
            node['fields']['m_fLifeDamageFactor'] *= self.multiplier / 100
            node['selection']['distanceMax'] = max(1, node['selection']['distanceMax'],
                math.dist(self.origin[:3], defender.position[:3]))
            plan = quote_npc_attack(self.skill_id, replace(r._npc(self.source), position=self.origin),
                defender, policy=POLICY, rng=r.rng, catalog_data=data, aggregate_combo=False,
                incoming=incoming, incoming_modifiers=incoming_modifiers, now=self.at)
        else:
            plan = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = self.connected
        plan.update(document_receipt=self.receipt, zhuque_kind=self.kind, connected=self.connected,
            zhuque_multiplier=self.multiplier)
        if self.kind == 'mirror_pressure':
            plan['notes'] = ['六镜压制按本地气血比例和职业防御结算。']
        elif self.kind == 'phantom_failure':
            plan['notes'] = ['幻影未破定，按本地全场伤害和职业防御结算。']
        elif self.kind == 'plane_basic':
            plan['notes'] = ['战区首领随气血下降及其他战区倒下增伤，倍率为本地规则。']
        else:
            plan['notes'] = ['原技能因子/原职业防御；排程、凤仪增量和后续大招增量为明示LOCAL。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('朱雀来袭缺少同Store回执')


class ZhuQue:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('朱雀原模板不符')
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.ground_query = None
        self.ground = {}
        self.phantom = self.phantom_ground = None
        self.planes = PlaneBattle(self)
        self.cast_visuals = CastVisuals()
        self.closed = False
        self.history = []

    @property
    def saved(self):
        return self.r.context['zhuque']

    @property
    def token(self):
        return self.saved['token']

    def at_ms(self, at=None):
        from native_career_action_read import now
        return round((now(self.r) if at is None else at)*1000)

    def active(self):
        return not self.closed and self.r.active() and self.r.boss is self.boss and self.r.store.state.powers[0][0] > 0

    def project(self, npc):
        phase = self.saved['phase']
        if npc.actor_id == self.boss['actor']:
            if phase == 'p1':
                return replace(npc, hp_floor=max(npc.hp_floor,min(npc.hp,npc.max_hp//2)))
            if phase == 'later_pending':
                return replace(npc, hp_floor=max(npc.hp_floor,min(npc.hp,1)))
            if phase in (*PHANTOM_PHASES,*PLANE_PHASES):
                return replace(npc, hp_floor=npc.hp, dingli_locked=True)
        if self.phantom is not None and npc.actor_id == self.phantom['actor']:
            return replace(npc, hp_floor=npc.hp, dingli_locked=not self.bound())
        if not self.planes.target_allowed(npc.actor_id):
            return replace(npc, enemy=False, hp_floor=npc.hp, dingli_locked=True)
        return npc

    def close_state(self, s, phase):
        s.update(phase=phase, fengyi_next_ms=None, jump_next_ms=None, ground_task=None,
            jump=None, cast=None, mirror_next_ms=None, mirror=None, attack_next_ms=None)

    def accrue(self, s, at):
        due = s['fengyi_next_ms']
        if due is not None and at >= due:
            steps = (at-due)//rules()['fengyi_tick_ms']+1
            s['fengyi'] = min(rules()['fengyi_max'], s['fengyi']+steps*rules()['fengyi_tick_gain'])
            s['fengyi_next_ms'] += steps*rules()['fengyi_tick_ms']

    def prepare_stage(self, draft, *, resetting=False, rng=None, captured_ms=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        s = context['zhuque']
        hp, maximum = context['hp'][str(self.boss['actor'])]
        s.setdefault('mirror_next_ms', None)
        s.setdefault('mirror', None)
        s.setdefault('phantom', None)
        s.setdefault('planes', None)
        if s['phase'] in ('done','closed'):
            return
        if hp <= 0 or draft.powers[0][0] <= 0:
            if s['phantom'] is not None:
                context['hp'].pop(str(s['phantom']['actor']), None)
                s['phantom'] = None
            if s['planes'] is not None:
                s['planes']['deadline_ms'] = None
            self.close_state(s, 'done' if hp <= 0 else 'closed')
            return
        at = self.at_ms() if captured_ms is None else captured_ms
        if s['started_ms'] is None and hp < maximum:
            s.update(started_ms=at, fengyi_next_ms=at+rules()['fengyi_tick_ms'],
                jump_next_ms=at+rules()['first_jump_ms'], attack_next_ms=at+rules()['basic_period_ms'])
        if s['phase'] == 'p1' and hp <= maximum//2:
            self.close_state(s, 'p2_ready')
        if s['phase'] == 'later_pending' and hp == 1:
            self.close_state(s, 'p3_ready')
        if s['phase'] == 'p1':
            self.accrue(s, at)

    def prepare_reflection(self, draft, at):
        mirror = self.saved.get('mirror')
        if mirror is None or not mirror['start_ms'] <= at < mirror['end_ms']:
            return False
        actor = str(self.boss['actor'])
        before = self.r.context['hp'][actor][0]
        after = draft.travel['instance']['hp'][actor][0]
        current, maximum = draft.powers[0]
        damage = min(current, max(0, before-after)*rules()['mirror_reflect_percent']//100)
        if damage:
            draft.powers[0] = current-damage, maximum
        return damage > 0

    def after_outgoing(self):
        if self.r.store.state.powers[0][0] <= 0 and self.r.dead_at is None:
            return self.r._player_defeated()
        packets = self.end_mirror(0x200) if self.saved.get('mirror') is None else []
        return packets + self.publish_phantom() + self.planes.publish()

    def prepare_quoted_phantom(self, draft, primary, *, at, action=None):
        context = draft.travel['instance']
        s = context['zhuque']
        if s['phase'] != 'p2':
            return
        spec = s['phantom']
        actor = spec['actor']
        value = primary.get(actor)
        if action is not None:
            for quote in action.quotes:
                if quote['target'] == actor:
                    value = quote['damage_plan']['new_dingli']
            for patch in action.primitive.targets:
                if patch.target.actor == actor and 'dingli' in patch.changes:
                    value = patch.changes['dingli']
        if value is None or tuple(value) == tuple(spec['dingli']):
            return
        if at >= spec['end_ms']:
            raise DamageRejected('zhuque_phantom_deadline')
        if spec['owner'] != self.r.mall.actor or value[1] != spec['dingli'][1] or not 0 <= value[0] <= value[1]:
            raise ValueError('朱雀幻影破定归属或定力报价不符')
        if value[0]:
            spec['dingli'] = list(value)
        else:
            del context['hp'][str(actor)]
            s.update(phase='later_pending', phantom=None, attack_next_ms=at+rules()['basic_period_ms'])

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        s = draft.travel['instance']['zhuque']
        at = self.at_ms(hit.at)
        self.accrue(s, at)
        if hit.kind == 'jump':
            point = s['jump']['points'][hit.index]
            s.update(position=list(point['position']), wire=list(point['wire']), direction=hit.direction)
            s['jump_index'] += 1
            if s['jump_index'] == 3:
                s.update(jump=None, jump_next_ms=at+rules()['jump_period_ms'],
                    mirror_next_ms=at+rules()['mirror_after_jump_ms'])
            else:
                s['jump']['due_ms'] = at+rules()['jump_interval_ms']
        elif hit.kind == 'burn':
            s['burns'] += 1
            s['cast'] = None
        elif hit.kind == 'basic':
            s['attack_next_ms'] = at+rules()['basic_period_ms']
        elif hit.kind == 'mirror_pressure':
            s['mirror']['pressure_pending'] = False
        elif hit.kind == 'phantom_failure':
            s.update(phase='p2_ready', phantom=None)
        elif hit.kind == 'plane_basic':
            self.planes.prepare_attack(draft, hit)
        if s['phase'] == 'p1' and hit.kind in ('jump','basic') and hit.connected and any(h['hit'] for h in plan['hits']):
            s['fengyi'] = min(rules()['fengyi_max'], s['fengyi']+rules()['fengyi_hit_gain'])
        s['serial'] += 1
        self.prepare_stage(draft, captured_ms=at)

    def sync_nodes(self, *, landing=False):
        self.boss['hp'] = tuple(self.r.context['hp'][str(self.boss['actor'])])
        if landing:
            self.boss.update(physical=tuple(self.saved['position']), wire=tuple(self.saved['wire']), step=None,
                owned_facing_radians=self.saved['direction'], owned_facing_verified=True,
                owned_facing_origin='LOCAL三跳落点，原TerrainBridge取高')

    def issue(self, kind, point, due):
        s = self.saved
        index, multiplier, damage = 0, 100, 0
        pressure = kind == 'mirror_pressure'
        failure = kind == 'phantom_failure'
        if kind == 'jump':
            index = s['jump_index']
            origin = tuple(s['jump']['points'][index]['position'])
            direction = s['jump']['direction']+rules()['jump_heading_offsets'][index]
            skill = rules()['jump_skills'][index]
        elif pressure:
            origin = self.boss['physical']
            direction = s['mirror']['direction']
            skill = rules()['mirror_skill']
        elif failure:
            origin = self.boss['physical']
            direction = self.boss['owned_facing_radians']
            skill = rules()['phantom_failure_skill']
        else:
            origin = tuple(s['cast']['origin']) if kind == 'burn' else self.boss['physical']
            direction = s['cast']['direction'] if kind == 'burn' else math.atan2(point[1]-origin[1],point[0]-origin[0])
            skill = rules()['burn_skill' if kind == 'burn' else 'basic_skill']
            if kind == 'burn':
                multiplier += s['cast']['burns']*rules()['burn_growth_percent']
        if failure:
            connected = True
            percent = rules()['phantom_failure_percent'][str(self.r.context['map_id'])]
            damage = max(1, self.r.store.state.powers[0][1]*percent//100)
        else:
            if pressure:
                radius = rules()['mirror_radius_cm']
            else:
                f = resources()['skills'][str(skill)]['fields']
                radius = f['m_nNeedsDistanceMax'] or f['m_fSelectRange']
            connected = point[3] == origin[3] and abs(point[2]-origin[2]) <= rules()['height_cm'] and math.dist(point[:2],origin[:2]) <= radius
        if kind == 'jump':
            connected = connected and (point[0]-origin[0])*math.cos(direction)+(point[1]-origin[1])*math.sin(direction) >= 0
        if connected and pressure:
            damage = max(1, self.r.store.state.powers[0][1]*rules()['mirror_pressure_percent']//100)
        hit = ZhuHit(self, s['serial'], (self.boss['actor'],), tuple(point), damage, skill_id=skill,
            source_actor=self.boss['actor'], ordinary_skill=skill if connected and not (pressure or failure) else 0, at=self.r.clock(),
            token=self.token, round=s['round'], kind=kind, connected=connected, schedule_ms=due,
            origin=origin, direction=direction, index=index, multiplier=multiplier,
            origin_wire=tuple(s['jump']['points'][index]['wire']) if kind == 'jump' else ())
        return self.start_hit(hit)

    def start_hit(self, hit):
        from native_juezhi_event_read import capture
        self.issued = hit
        capture(self, hit)
        return self.r._attack(hit.position, environment=hit)

    def begin_jump(self, point):
        origin = self.boss['spawn_physical']
        direction = math.atan2(point[1]-origin[1],point[0]-origin[0])
        points = [dict(key='zhuque:'+str(i), x=round(origin[0]+k*rules()['jump_distance_cm']*math.cos(direction)),
            y=round(origin[1]+k*rules()['jump_distance_cm']*math.sin(direction)), layer=origin[3]) for i,k in enumerate((1,-1,0))]
        def change(d):
            s = d.travel['instance']['zhuque']
            s['jump_round'] += 1
            s.update(jump_next_ms=None, jump_index=0, ground_task=dict(round=s['jump_round'], direction=direction, points=points))
        return self.marker('jump_ground',change)

    def cancel_ground(self):
        if self.ground_query is not None:
            self.r.terrain.cancel_height(self.ground_query)
        self.ground_query = None
        self.ground.clear()

    def poll_ground(self):
        task = self.saved['ground_task']
        if self.ground_query is None:
            self.ground_query = self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],
                task['points'],round(self.boss['spawn_wire'][2]))
            return []
        answer = self.r.terrain.take(self.ground_query)
        if answer is None:
            return []
        self.ground_query = None
        if answer.get('timeout'):
            return []
        if answer['scene'] != self.r.scene:
            raise ValueError('朱雀落点场景不符')
        rows = {r['key']:r for r in answer['points']}
        points = []
        for p in task['points']:
            row = rows[p['key']]
            if not row['ok']:
                return []
            if (row['x'],row['y'],row['layer']) != (p['x'],p['y'],p['layer']) or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24:
                raise ValueError('朱雀落点坐标不符')
            points.append(dict(position=[row['x'],row['y'],row['physical_z'],row['layer']],
                wire=[row['x'],row['y'],round(row['wire_z']),row['layer']]))
        def change(d):
            s = d.travel['instance']['zhuque']
            s.update(ground_task=None,jump=dict(direction=task['direction'],points=points,due_ms=self.at_ms()+rules()['jump_interval_ms']))
        return self.marker('jump_ready',change)

    def begin_burn(self, point):
        at = self.at_ms()
        origin = self.boss['physical']
        cast = dict(start_ms=at,due_ms=at+rules()['burn_windup_ms'],origin=list(origin),
            direction=math.atan2(point[1]-origin[1],point[0]-origin[0]),burns=self.saved['burns'])
        def change(d):
            d.travel['instance']['zhuque'].update(fengyi=0,cast=cast)
        return self.marker('burn_windup',change,lambda:[self.cast_visuals.begin(self.r, 'burn',
            rules()['burn_skill'], self.boss['actor'], routine=0x21, direction=cast['direction'])])

    def begin_mirror(self, point, at):
        origin = self.boss['physical']
        angle = math.atan2(point[1]-origin[1], point[0]-origin[0])
        def change(d):
            d.travel['instance']['zhuque'].update(mirror_next_ms=None, mirror=dict(start_ms=at,
                end_ms=at+rules()['mirror_duration_ms'], direction=angle, pressure_pending=True))
        def install():
            return [self.cast_visuals.begin(self.r, 'mirror', rules()['mirror_skill'], self.boss['actor'],
                routine=0x21, direction=angle), *self.r._notice('朱雀开始涅·六镜。停止输出，离开近身范围。')]
        return self.marker('mirror_begin', change, install)

    def end_mirror(self, routine):
        packets = self.cast_visuals.end('mirror', routine)
        if packets and self.r.document_control.actor == self.boss['actor']:
            self.r.document_control.clear()
        return packets

    def cancel_phantom_ground(self):
        if self.phantom_ground is not None:
            self.r.terrain.cancel_height(self.phantom_ground[0])
            self.phantom_ground = None

    def poll_phantom_ground(self, sample):
        from native_dungeon_barrier import WALLS
        from native_dungeon_barrier_geometry import arenas, region
        mid = self.r.context['map_id']
        arena = arenas()[str(mid)][str(WALLS[mid][1][self.boss['row']['boss_id']])]
        point, wire = sample
        offset = rules()['phantom_offset_cm']
        if point[3] != self.boss['spawn_physical'][3] or region(arena, point, clearance=0) is None:
            self.cancel_phantom_ground()
            return []
        if self.phantom_ground is not None and math.dist(point[:2], self.phantom_ground[1][:2]) > offset*2:
            self.cancel_phantom_ground()
        if self.phantom_ground is None:
            x, y = arena['shape']['center']
            angle = math.atan2(y-point[1], x-point[0])
            ground = dict(key='zhuque:phantom', x=round(point[0]+offset*math.cos(angle)),
                y=round(point[1]+offset*math.sin(angle)), layer=point[3])
            query = self.r.terrain.request(self.r.scene,self.r.mall.actor,mid,[ground],round(wire[2]))
            self.phantom_ground = (query, point, ground)
            return []
        query, _, ground = self.phantom_ground
        result = self.r.terrain.take(query)
        if result is None:
            return []
        self.phantom_ground = None
        if result.get('timeout'):
            return []
        placed, = result['points']
        if result['scene'] != self.r.scene or any(placed[k] != ground[k] for k in ('key','x','y','layer')):
            raise ValueError('朱雀幻影地形回包不符')
        if not placed['ok']:
            return []
        if not math.isfinite(placed['physical_z']) or not 0 <= round(placed['wire_z']) < 2**24:
            raise ValueError('朱雀幻影地形高度不符')
        if abs(placed['physical_z']-point[2]) > rules()['height_cm']:
            return []
        return self.open_phantom(placed)

    def open_phantom(self, ground):
        at = self.at_ms()
        attributes = phantom_template(self.r.context['map_id'])['attributes']
        maximum, dp = int(attributes['nMAX_HP']), int(attributes['nMAX_DINGLI'])
        owner = self.r.mall.actor
        identity = f'{self.r.instance}:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:{owner}:phantom'
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
        def change(draft):
            context = draft.travel['instance']
            context['hp'][str(actor)] = [maximum, maximum]
            context['zhuque'].update(phase='p2', phantom=dict(actor=actor, owner=owner,
                start_ms=at, end_ms=at+rules()['phantom_window_ms'], dingli=[dp,dp],
                position=[ground['x'],ground['y'],ground['physical_z'],ground['layer']],
                wire=[ground['x'],ground['y'],round(ground['wire_z']),ground['layer']]))
        return self.marker('phantom_open', change)

    def retire_phantom(self):
        if self.phantom is None:
            return []
        actor = self.phantom['actor']
        if self.r.dungeon_units.pop(actor) is not self.phantom:
            raise ValueError('朱雀幻影当前目标身份不符')
        self.phantom = None
        return [build_npc_leave(actor)]

    def publish_phantom(self):
        state = self.saved
        if state['phase'] != 'p2':
            packets = self.retire_phantom()
            if packets and state['phase'] == 'later_pending':
                packets.extend(self.r._notice('幻影已破定，可以继续攻击朱雀。'))
            return packets
        spec = state['phantom']
        if self.phantom is not None:
            self.phantom['dingli'] = tuple(spec['dingli'])
            return []
        template = phantom_template(self.r.context['map_id'])
        attrs, actor = template['attributes'], spec['actor']
        hp = tuple(self.r.context['hp'][str(actor)])
        dp, point, wire = tuple(spec['dingli']), tuple(spec['position']), tuple(spec['wire'])
        row = dict(boss_id=self.boss['row']['boss_id'], template_id=template['template_id'],
            name=attrs['szName'], level=int(attrs['nLevel']), max_hp=hp[1], skills=[],
            position=dict(zip(('x','y','z','layer'),wire)), original_definition=dict(attributes=attrs))
        node = dict(actor=actor,row=row,hp=hp,dingli=dp,physical=point,wire=wire,
            spawn_physical=point,spawn_wire=wire,step=None,visible=True,enemy=True,service=False,
            target_is_boss=False,aggro=False,phase=0,next_attack=0,last_move=self.r.clock(),skill_ready={},skill_index=0,
            owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='幻影出生朝向')
        self.phantom = self.r.dungeon_units[actor] = node
        seconds = rules()['phantom_window_ms']/1000
        return [build_npc_spawn(NpcSpawn(actor,row['template_id'],*wire[:3],layer=wire[3],
            name=row['name'],level=row['level'],hp=hp,camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))),
            build_unit_powers(actor,hp=hp,dingli=dp), *self.r._notice(f'半血幻影出现，{seconds:g}秒内选中幻影并用技能破定。')]

    def expire_phantom(self):
        def change(draft):
            context = draft.travel['instance']
            s = context['zhuque']
            del context['hp'][str(s['phantom']['actor'])]
            s['phase'] = 'p2_expired'
        return self.marker('phantom_timeout', change, lambda:self.r._notice('幻影未破定，朱雀即将发动全场攻击。'))

    def poll(self, *, position_ready=True):
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        if self.saved['cast'] is None:
            packets = self.cast_visuals.end('burn', 0x200)
            if packets:
                return packets
        s,at = self.saved,self.at_ms()
        mirror = s.get('mirror')
        if mirror is None:
            packets = self.end_mirror(0x200)
            if packets:
                return packets
        elif at >= mirror['end_ms']:
            return self.marker('mirror_end', lambda d:d.travel['instance']['zhuque'].update(mirror=None))
        if s['phase'] == 'p2' and at >= s['phantom']['end_ms']:
            return self.expire_phantom()
        sample = self.r._sample() if position_ready else None
        point = None if sample is None else sample[0]
        if s['phase'] == 'p2_expired' and point is not None:
            if self.issued is not None:
                return self.r._attack(self.issued.position,environment=self.issued)
            return self.issue('phantom_failure', point, s['phantom']['end_ms'])
        if point is not None and self.boss['aggro']:
            leash = int(self.boss['row']['original_definition']['attributes']['nChaseRange'])
            if math.dist(point[:3],self.boss['spawn_physical'][:3]) > leash:
                return self.r._reset_leash(point)
        if s['phase'] in PLANE_PHASES:
            return self.planes.poll(point, at)
        if self.issued is not None:
            return self.r._attack(self.issued.position,environment=self.issued) if point is not None else []
        if s['phase'] == 'p1' and s['fengyi_next_ms'] is not None and at >= s['fengyi_next_ms']:
            return self.marker('fengyi_tick',lambda d:self.accrue(d.travel['instance']['zhuque'],at))
        if point is None:
            return []
        if s['phase'] == 'p2_ready':
            return self.poll_phantom_ground(sample)
        if s['phase'] == 'p2':
            return self.publish_phantom()
        if s['phase'] == 'p1':
            if mirror is not None:
                due = mirror['start_ms']+rules()['mirror_pressure_ms']
                return self.issue('mirror_pressure', point, due) if mirror['pressure_pending'] and at >= due else []
            if s['cast'] is not None:
                return self.issue('burn',point,s['cast']['due_ms']) if at >= s['cast']['due_ms'] else []
            if s['ground_task'] is not None:
                return self.poll_ground()
            if s['jump'] is not None:
                return self.issue('jump',point,s['jump']['due_ms']) if at >= s['jump']['due_ms'] else []
            if s['fengyi'] == rules()['fengyi_max']:
                return self.begin_burn(point)
            if s.get('mirror_next_ms') is not None and at >= s['mirror_next_ms']:
                return self.begin_mirror(point, at)
            if s['jump_next_ms'] is not None and at >= s['jump_next_ms']:
                return self.begin_jump(point)
        if s['attack_next_ms'] is not None and at >= s['attack_next_ms'] and math.dist(point[:3],self.boss['physical'][:3]) <= rules()['basic_radius_cm']:
            return self.issue('basic',point,s['attack_next_ms'])
        return []

    def reject_cast(self, skill):
        phase = self.saved['phase']
        bound = self.bound()
        if self.pending is not None or phase == 'p2_expired' or phase == 'p2' and not bound:
            return '朱雀正在提交本次结算'
        if bound:
            from native_roll_completion import ROLLS
            if skill in ROLLS or self.r.document_control.jumping(skill):
                return '先让自己的幻影破定。'
        return None

    def bound(self):
        return self.active() and self.saved['phase'] == 'p2' and self.at_ms() < self.saved['phantom']['end_ms']

    def snapshot(self):
        hints = dict(p2_ready='朱雀半血，等待幻影生成。', p2='选中自己的幻影并用技能破定。',
            p2_expired='幻影破定超时，朱雀即将发动全场攻击。', later_pending='可以继续攻击朱雀。',
            p3_ready='朱雀进入三战区，等待落点确认。', p3='走入对应战区攻击，首次击败后须在时限内完成其余两处。')
        return dict(kind='tianyuan_zhuque',**copy.deepcopy(self.saved),title='朱雀',operations=[],
            pending=self.pending is not None,mode='LOCAL_solo',shared_verified=False,participants=[self.r.mall.actor],
            text=hints.get(self.saved['phase'],
                '惊尘寰三次落点每2秒改变攻击方向。凤仪满值后读条无·烬劫。六镜期间停止输出，离开近身范围。'),
            unfinished=resources()['unfinished'])

    def cleanup(self, *, send_leave=True):
        pending = self.pending
        burn_committed = (pending is not None and pending['kind'] == 'burn'
            and self.r.store.state is pending['draft'])
        packets = self.cast_visuals.end('burn', 0x400 if burn_committed else 0x200)
        packets.extend(self.end_mirror(0x200))
        leave = self.retire_phantom()
        if send_leave:
            packets.extend(leave)
            state = (self.r.context or {}).get('zhuque')
            if state is not None and state['phase'] == 'done':
                packets.extend(self.planes.publish())
        packets.extend(self.planes.cleanup(send_leave=send_leave))
        self.cancel_ground()
        self.cancel_phantom_ground()
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('zhuque_cleanup')
        return packets


    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('zhuque_pending')

    def store_committed(self):
        state = (self.r.context or {}).get('zhuque')
        if self.ground_query is not None:
            if state is None or state['ground_task'] is None:
                self.cancel_ground()
        if state is None or state['phase'] != 'p2_ready':
            self.cancel_phantom_ground()
        if state is None or state['phase'] != 'p3_ready':
            self.planes.cancel_ground()
        if (self.pending is None and self.issued is not None and self.issued.kind == 'mirror_pressure'
                and (state is None or state.get('mirror') is None)):
            self.issued = self.read = self.read_signature = None

    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('朱雀已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()

    def retry(self):
        p = self.pending
        if (self.r.store.state is not p['before'] or self.saved['serial'] != p['serial']
                or self.token != p['token'] or self.saved['round'] != p['round'] or vars(p['draft']) != p['content']):
            raise ValueError('朱雀原before/draft/完整内容已变化')
        if p['hit'] is not None:
            p['hit'].validate()
        if p['kind'] == 'phantom_open':
            phantom = p['draft'].travel['instance']['zhuque']['phantom']
            sample = self.r._sample()
            if sample is None:
                return []
            point = sample[0]
            if (point[3] != phantom['position'][3] or math.dist(point[:2],phantom['position'][:2]) > rules()['phantom_offset_cm']*3
                    or abs(point[2]-phantom['position'][2]) > rules()['height_cm']):
                self.pending = None
                return []
            at = self.at_ms()
            if at != phantom['start_ms']:
                phantom.update(start_ms=at,end_ms=at+rules()['phantom_window_ms'])
                p['content'] = copy.deepcopy(vars(p['draft']))
        previous_wire = self.boss['wire']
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
            raise ValueError('朱雀安装尾段未提交原draft')
        if p['hit'] is not None:
            hit, plan = p['hit'], p['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, index=hit.index, origin=hit.origin, direction=hit.direction, multiplier=hit.multiplier, at=hit.at,
                schedule_ms=hit.schedule_ms, committed_at=self.r.clock(), connected=hit.connected,
                damage=plan['damage'], incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'])
            self.history.append(row)
            self.r.emit('zhuque_hit_committed', hit_kind=hit.kind, **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is p:
            self.pending = None
        self.issued = None
        if not self.closed:
            landing = p['hit'] is not None and p['hit'].kind == 'jump'
            self.sync_nodes(landing=landing)
            if self.saved['cast'] is None:
                packets.extend(self.cast_visuals.end('burn', 0x400 if p['kind'] == 'burn' else 0x200))
            if p['kind'] == 'mirror_end':
                packets.extend(self.end_mirror(0x400))
            elif p['kind'] in ('player_phase', 'career_tick'):
                packets.extend(self.after_outgoing())
            elif self.saved['mirror'] is None:
                packets.extend(self.end_mirror(0x200))
            if p['kind'] not in ('player_phase', 'career_tick'):
                packets.extend(self.publish_phantom()+self.planes.publish())
            if landing:
                direction = p['hit'].direction
                packets = [build_npc_move(self.boss['actor'],previous_wire,self.boss['wire'],direction,speed=800),
                    build_npc_stop(self.boss['actor'],self.boss['wire'],direction),*packets]
        return packets

    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('朱雀原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('朱雀原玩家阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')

    def marker(self, kind, change, install=None):
        at = self.at_ms()
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        context = draft.travel['instance']
        receipt = f'zhuque:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context['casts'] = (context['casts'] + [receipt])[-256:]
        context['zhuque']['serial'] += 1
        self.prepare_stage(draft, captured_ms=at)
        def finish():
            self.r._commit(draft)
            self.sync_nodes()
            self.r.emit('zhuque_marker_committed', marker_kind=kind, receipt=receipt,
                phase=self.saved['phase'], captured_ms=at)
            return [] if install is None else install()
        return self.seal(draft, finish, kind=kind)

    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft, finish, kind=hit.kind, hit=hit, plan=plan)

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None
