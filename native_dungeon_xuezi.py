"""雪子独立owner。单人机关采用明确LOCAL规则，所有伤害沿原Store安装链。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import json
import math
from pathlib import Path
import uuid

from native_dungeon_damage import DamageRejected, POLICY, quote_npc_attack
from native_dungeon_hazard import HazardHit
from native_dungeon_solo_link import SoloLink, validate_pair, PUSH
from skill_protocol import build_cast_visual_probe

MAPS = (11622, 11623)
SAVED_FIELDS = {'token', 'round', 'phase', 'serial', 'started_ms', 'phase_ms', 'next_ms', 'cast',
                'charges', 'pounces', 'shield', 'links_due_ms', 'links', 'anchors', 'herbs',
                'carried', 'fed', 'feed_ms', 'gold_deadline_ms', 'enraged', 'calm_until_ms', 'commands'}


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/kuishan_xuezi.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    data = json.loads((Path(__file__).parent / 'static/dungeons/kuishan_xuezi_rules.json').read_bytes())
    return {key: row['value'] for key, row in data['rules'].items()}


def initial(context):
    prior = context.get('xuezi')
    return dict(token=uuid.uuid4().hex, round=1 if prior is None else prior['round'] + 1,
        phase='p1', serial=0, started_ms=None, phase_ms=None, next_ms=None, cast=None,
        charges=0, pounces=0, shield=False, links_due_ms=None, links='solo_no_peer',
        anchors=[], herbs=[], carried=None, fed=0, feed_ms=None, gold_deadline_ms=None,
        enraged=False, calm_until_ms=None, commands=[])


def reset_draft(draft):
    context = draft.travel['instance']
    context['xuezi'] = initial(context)


def position(point):
    if (not isinstance(point, (list, tuple)) or len(point) != 4
            or not all(type(v) in (int, float) and math.isfinite(v) for v in point[:3])
            or type(point[3]) is not int or not 0 <= point[3] <= 255):
        raise ValueError('雪子位置须为同场物理坐标')


def validate_saved(state, context):
    if type(state) is not dict or set(state)-{'pair'} != SAVED_FIELDS or context['map_id'] not in MAPS:
        raise ValueError('雪子存档字段或地图不符')
    if (type(state['token']) is not str or len(state['token']) != 32
            or state['phase'] not in ('p1', 'p2', 'gold', 'released', 'closed')):
        raise ValueError('雪子场次或阶段不符')
    validate_pair(state.get('pair'))
    for key in ('round', 'serial', 'charges', 'pounces', 'fed'):
        if type(state[key]) is not int or state[key] < 0:
            raise ValueError('雪子计数不符 ' + key)
    if state['round'] < 1 or state['pounces'] > rules()['pounce_count'] or state['fed'] > rules()['gold_count']:
        raise ValueError('雪子计数越界')
    for key in ('started_ms', 'phase_ms', 'next_ms', 'links_due_ms', 'feed_ms', 'gold_deadline_ms', 'calm_until_ms'):
        if state[key] is not None and (type(state[key]) is not int or state[key] < 0):
            raise ValueError('雪子时刻不符 ' + key)
    if type(state['shield']) is not bool or type(state['enraged']) is not bool or state['links'] != 'solo_no_peer':
        raise ValueError('雪子单人模式标志不符')
    for key in ('anchors', 'herbs'):
        values = state[key]
        if (type(values) is not list or len(set(values)) != len(values)
                or any(type(v) is not int or not 0 <= v < rules()['gold_count'] for v in values)):
            raise ValueError('雪子机关唯一记录不符')
    if state['carried'] is not None and state['carried'] not in state['herbs']:
        raise ValueError('雪子所持草缺少采集来源')
    if len(state['herbs']) != state['fed'] + int(state['carried'] is not None):
        raise ValueError('雪子草药消耗不守恒')
    if (type(state['commands']) is not list or len(set(state['commands'])) != len(state['commands'])
            or any(type(v) is not str or len(v) != 32 for v in state['commands'])):
        raise ValueError('雪子操作回执不符')
    if state['phase'] == 'released' and (state['fed'] != rules()['gold_count'] or len(state['anchors']) != rules()['gold_count']):
        raise ValueError('雪子放开终杀缺少完整机关进度')
    cast = state['cast']
    if cast is not None:
        if (set(cast) != {'kind', 'skill', 'start_ms', 'due_ms', 'origin', 'direction'}
                or cast['kind'] not in ('charge', 'pounce')
                or cast['skill'] != rules()[cast['kind'] + '_skill']
                or cast['due_ms'] - cast['start_ms'] != rules()[cast['kind'] + '_windup_ms']
                or not math.isfinite(cast['direction'])):
            raise ValueError('雪子预警身份不符')
        position(cast['origin'])
    if state['phase'] in ('released', 'closed') and cast is not None:
        raise ValueError('雪子阶段结束仍留旧预警')


def damage_nodes():
    nodes = {}
    for skill in (rules()['charge_skill'], rules()['pounce_skill']):
        row = resources()['skills'][str(skill)]
        f = row['fields']
        # 原范围单独保留。冲锋路线扩展的标量上界为LOCAL，实际命中另用锁定矩形。
        maximum = math.hypot(rules()['charge_range_cm'], rules()['charge_height_cm']) if skill == rules()['charge_skill'] else math.hypot(f['m_fSelectRange'], f['m_nSelectHeight'])
        nodes[str(skill)] = dict(id=skill, fields={k: f[k] for k in (
            'm_eLifeDamageType', 'm_nLifeDamageValue', 'm_fLifeDamageFactor', 'm_fLifeDamageParam', 'm_fGongLiDamageFactor')},
            selection=dict(distanceMin=0, distanceMax=maximum, range=f['m_fSelectRange'],
                method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory' + str(i)] for i in range(1, 5)],
            original_row_sha256=row['sha256'], source='original direct row; Life callback composed by XueZiHit')
    return nodes


def current(runtime):
    value = getattr(runtime, 'document_mechanics', None)
    return value if type(value) is XueZi else None


def charge_inside(origin, point, direction):
    dx, dy = point[0] - origin[0], point[1] - origin[1]
    along = dx * math.cos(direction) + dy * math.sin(direction)
    across = -dx * math.sin(direction) + dy * math.cos(direction)
    return (point[3] == origin[3] and abs(point[2] - origin[2]) <= rules()['charge_height_cm']
            and 0 <= along <= rules()['charge_range_cm'] and abs(across) <= rules()['charge_width_cm'] / 2)


def shield_faces(origin, point, facing):
    if facing is None:
        return False
    arrival = math.atan2(origin[1] - point[1], origin[0] - point[0])
    delta = math.atan2(math.sin(arrival - facing), math.cos(arrival - facing))
    return abs(delta) <= math.radians(rules()['shield_half_angle_deg'])


@dataclass(frozen=True)
class XueZiHit(HazardHit):
    kind: str = 'charge'
    at: float = 0.
    token: str = ''
    round: int = 0
    connected: bool = True
    origin: tuple = ()
    direction: float = 0.
    locked_ms: int = 0
    shielded: bool = False
    facing: object = None
    enraged: bool = False
    pair_after: dict = None

    @property
    def receipt(self):
        return f'xuezi:{self.token}:{self.round}:{self.serial}:{self.kind}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token != self.token or m.saved['round'] != self.round
                or m.saved['serial'] != self.serial or self.source is not m.boss):
            raise ValueError('雪子来袭场次或source已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.pair_after is not None:
            plan = HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan.update(document_receipt=self.receipt,xuezi_kind=self.kind,shielded=False)
            return plan
        if self.connected and not self.shielded:
            caster = r._npc(self.source)
            if self.enraged:
                caster = replace(caster, outgoing_hp_multiplier=caster.outgoing_hp_multiplier * rules()['rage_multiplier'])
            plan = quote_npc_attack(self.ordinary_skill, caster, defender, policy=POLICY,
                rng=r.rng, catalog_data=r._npc_data(), aggregate_combo=False, incoming=incoming,
                incoming_modifiers=incoming_modifiers, now=self.at)
            if self.kind == 'pounce':
                cost = defender.max_hp * rules()['pounce_life_cost']
                hit = plan['hits'][-1]
                total = min(2**31 - 1, hit['incoming_damage'] + cost)
                damage = min(max(0, defender.hp - defender.hp_floor), total)
                after = (defender.hp - damage, defender.max_hp)
                hit.update(original_direct_hit=hit['hit'], hit=True, incoming_damage=total,
                           damage=damage, new_hp=after[0], original_life_cost=cost)
                plan.update(damage=damage, incoming_damage=total, new_hp=after, killed=after[0] == 0,
                            original_life_cost=cost)
                plan['feedback'] = dict(event37=[(defender.actor_id, damage, after[0], int(hit['critical']))],
                    power_sync=dict(actor=defender.actor_id, powers={0: after, 3: plan['new_dingli']}),
                    unit_dead_actor=defender.actor_id if after[0] == 0 else None)
        else:
            plan = HazardHit.quote(replace(self, damage=0, ordinary_skill=0), defender,
                                   incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = self.connected
        plan.update(document_receipt=self.receipt, xuezi_kind=self.kind, shielded=self.shielded)
        plan['notes'] = ['雪子原伤害字段；扑击Life上限cost合入同次incoming；方向/冲锋几何及单人机关规则明确LOCAL。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('雪子命中缺少同Store回执')


class XueZi:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('雪子原模板不符')
        self.pending = None
        self.read = self.read_signature = None
        self.issued = None
        self.command = None
        self.ground_query = None
        self.ground_points = {}
        self.link_wire = {}
        self.link = SoloLink(self,'xuezi',XueZiHit,238615,rules()['link_safe_cm'])
        self.p2_visible_ms = 0
        self.history = []
        self.closed = False
        self.last_phase = self.saved['phase']

    @property
    def saved(self):
        return self.r.context['xuezi']

    @property
    def token(self):
        return self.saved['token']

    def at_ms(self, at=None):
        return round((self.r.clock() if at is None else at) * 1000)

    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0)

    def point(self, kind, number=0):
        if kind == 'feed':
            return self.boss['spawn_physical']
        return self.ground_points.get((kind, number))

    def ground_requests(self):
        base = self.boss['spawn_physical']
        row = resources()['shield_points'][str(self.r.context['map_id'])]
        result = [dict(key='shield:0', x=int(row['PosX']), y=int(row['PosY']), layer=base[3])]
        for i in range(8):
            angle = i*math.pi/4
            result.append(dict(key=f'push:{i}',x=round(int(row['PosX'])+PUSH*math.cos(angle)),
                               y=round(int(row['PosY'])+PUSH*math.sin(angle)),layer=base[3]))
        for kind in ('anchor', 'herb'):
            radius = rules()['gold_' + kind + '_radius_cm']
            for number in range(rules()['gold_count']):
                angle = number * math.pi / 2
                result.append(dict(key=f'{kind}:{number}', x=round(base[0] + radius * math.cos(angle)),
                                   y=round(base[1] + radius * math.sin(angle)), layer=base[3]))
        return result

    def poll_ground(self):
        if self.ground_points:
            return
        if self.ground_query is None:
            self.ground_query = self.r.terrain.request(self.r.scene, self.r.mall.actor,
                self.r.context['map_id'], self.ground_requests(), math.trunc(self.boss['spawn_physical'][2] / 2))
            return
        answer = self.r.terrain.take(self.ground_query)
        if answer is None:
            return
        self.ground_query = None
        if answer.get('timeout'):
            return
        if answer['scene'] != self.r.scene:
            raise ValueError('雪子机关地面来源场景不符')
        rows = {row['key']: row for row in answer['points']}
        points,wire = {},{}
        for request in self.ground_requests():
            row = rows[request['key']]
            if not row['ok']:
                return
            if ((row['x'], row['y']) != (request['x'], request['y'])
                    or type(row['physical_z']) not in (float, int) or not math.isfinite(row['physical_z'])):
                raise ValueError('雪子机关地面坐标不符')
            kind, number = request['key'].split(':')
            points[(kind, int(number))] = (row['x'], row['y'], row['physical_z'], request['layer'])
            if kind in ('push','shield'):
                if not 0<=round(row['wire_z'])<2**24:raise ValueError('连线同伴地面高度不符')
                wire[kind,int(number)] = (row['x'],row['y'],round(row['wire_z']),request['layer'])
        self.ground_points,self.link_wire = points,wire

    def operations(self):
        state = self.saved
        enabled = (self.active() and self.pending is None and self.command is None
                   and self.issued is None and bool(self.ground_points))
        if state['phase'] in ('p1', 'p2'):
            return [dict(id='xuezi_shield', label='领取盾牌', enabled=enabled and not state['shield'],
                         position=self.point('shield'), radius=rules()['shield_pickup_cm'])]
        if state['phase'] != 'gold':
            return []
        result = [dict(id=f'xuezi_anchor:{i}', label=f'激活单人阵眼{i+1}',
                       enabled=enabled and i not in state['anchors'], position=self.point('anchor', i),
                       radius=rules()['interaction_cm']) for i in range(rules()['gold_count'])]
        result.extend(dict(id=f'xuezi_herb:{i}', label=f'采集安魂草{i+1}',
            enabled=enabled and len(state['anchors']) == rules()['gold_count'] and state['carried'] is None and i not in state['herbs'],
            position=self.point('herb', i), radius=rules()['interaction_cm']) for i in range(rules()['gold_count']))
        result.append(dict(id='xuezi_feed', label='投喂一株安魂草',
            enabled=enabled and state['carried'] is not None and (state['feed_ms'] is None or self.at_ms() >= state['feed_ms'] + rules()['feed_cooldown_ms']),
            position=self.point('feed'), radius=rules()['feed_range_cm']))
        return result

    def snapshot(self):
        return dict(kind='kuishan_xuezi', **copy.deepcopy(self.saved), pending=self.pending is not None,
            title='雪子', geometry=self.link.geometry(), text=self.link.text()+'持盾朝向扑击来向。金阵按单人机关激活四阵，再采集并投喂四草。',
            operations=self.operations(), targets=[], mode='LOCAL_solo',
            shared_link_targets=[], original_f_verified=False, unfinished=list(resources()['unfinished']))

    def project(self, combatant):
        if combatant.actor_id == self.boss['actor'] and self.saved['phase'] not in ('released', 'closed'):
            return replace(combatant, hp_floor=(combatant.max_hp * rules()['gold_percent'] + 99) // 100)
        return combatant

    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('xuezi_pending')

    def prepare_stage(self, draft, *, resetting=False):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        state = context['xuezi']
        hp = context['hp'][str(self.boss['actor'])]
        old_hp = self.r.context['hp'][str(self.boss['actor'])]
        from native_career_action_read import now as action_now
        now = self.at_ms(action_now(self.r))
        if state['started_ms'] is None and hp[0] < old_hp[0]:
            state.update(started_ms=now, phase_ms=now, next_ms=now + rules()['charge_first_ms'])
        if draft.powers[0][0] <= 0 or hp[0] <= 0:
            state.update(phase='closed', cast=None, shield=False)
        elif (state['phase'] == 'p2' and state['pounces'] == rules()['pounce_count']
                and hp[0] * 100 <= hp[1] * rules()['gold_percent']):
            state.update(phase='gold', phase_ms=now, cast=None, gold_deadline_ms=now + rules()['gold_deadline_ms'])
        if state['phase']!='p2':state.pop('pair',None)

    def store_committed(self):
        if self.saved['phase'] != self.last_phase:
            self.r.emit('xuezi_phase_committed', phase=self.saved['phase'], phase_ms=self.saved['phase_ms'])
            self.last_phase = self.saved['phase']

    def seal(self, draft, finish, *, kind, hit=None, plan=None, incoming=None):
        if self.pending is not None:
            raise ValueError('雪子已有待提交提案')
        # prepare_stage/prepare_incoming_hit已在原安装签名之前完成全部草稿变更。
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), incoming=incoming,
            serial=self.saved['serial'], token=self.token, round=self.saved['round'],
            rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()


    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('雪子原玩家伤害阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('雪子原玩家伤害阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')


    def marker(self, kind, change, install=None):
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        context = draft.travel['instance']
        receipt = f'xuezi:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context['casts'] = (context['casts'] + [receipt])[-256:]
        context['xuezi']['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            return [] if install is None else install()
        return self.seal(draft, finish, kind=kind)


    def open_stage(self, job, position):
        return None, []


    def inside(self, job, position):
        return None


    def block(self, job, position, plan):
        return None


    def retry(self):
        pending = self.pending
        if (self.r.store.state is not pending['before'] or self.saved['serial'] != pending['serial']
                or self.token != pending['token'] or self.saved['round'] != pending['round']
                or vars(pending['draft']) != pending['content']):
            raise ValueError('雪子封存before/draft/代次已变化')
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
            raise ValueError('雪子完整安装尾段未提交原draft')
        hit = pending['hit']
        if hit is not None:
            plan = pending['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, skill=hit.skill_id, at=hit.at,
                committed_at=self.r.clock(), connected=hit.connected, shielded=hit.shielded, facing=hit.facing,
                locked_ms=hit.locked_ms, origin=hit.origin, direction=hit.direction, position=hit.position,
                damage=plan['damage'], incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'], serial=hit.serial)
            self.history.append(row)
            self.r.emit('xuezi_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is pending:
            self.pending = None
        self.issued = None
        if pending['kind']=='enter_p2':self.p2_visible_ms = self.at_ms()
        if not self.closed:packets.extend(self.link.sync(pending['kind']))
        if self.saved['phase'] == 'closed':
            self.read = self.read_signature = None
        return packets

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        state = draft.travel['instance']['xuezi']
        state['serial'] += 1
        if hit.pair_after is not None:
            state['pair'] = hit.pair_after
            self.prepare_stage(draft)
            return None
        state['cast'] = None
        if hit.kind == 'charge':
            state['charges'] += 1
        elif hit.kind == 'pounce':
            state['pounces'] += 1
        else:
            raise ValueError('未知雪子来袭')
        state['next_ms'] = self.at_ms(hit.at) + rules()[hit.kind + '_interval_ms']
        self.prepare_stage(draft)
        return None

    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft, finish, kind=hit.kind, hit=hit, plan=plan, incoming=incoming)

    def begin_cast(self, kind):
        point = self.r._sample()[0]
        origin = self.boss['physical']
        direction = math.atan2(point[1] - origin[1], point[0] - origin[0])
        now = self.at_ms()
        cast = dict(kind=kind, skill=rules()[kind + '_skill'], start_ms=now,
            due_ms=now + rules()[kind + '_windup_ms'], origin=list(origin), direction=direction)
        def change(draft):
            draft.travel['instance']['xuezi']['cast'] = copy.deepcopy(cast)
        def install():
            self.r.emit('xuezi_windup_committed', hit_kind=cast['kind'], **{k:v for k,v in cast.items() if k!='kind'})
            return [build_cast_visual_probe(cast['skill'], self.boss['actor'], self.r.flow,
                                           routine=0x21, caster_direction=direction)]
        return self.marker('windup_' + kind, change, install)

    def impact(self, point):
        cast = self.saved['cast']
        if self.issued is None:
            from native_entry_runtime import _snapshot
            facts = _snapshot(self.r, dict(spell=0, flow=0, target=0, observe_only=True))
            facing = facts.get('original_native_facing_radians')
            if cast['kind'] == 'charge':
                connected = charge_inside(cast['origin'], point, cast['direction'])
            else:
                f = resources()['skills'][str(cast['skill'])]['fields']
                connected = (point[3] == cast['origin'][3]
                    and math.dist(point[:2], cast['origin'][:2]) <= f['m_fSelectRange']
                    and abs(point[2] - cast['origin'][2]) <= f['m_nSelectHeight'])
            shielded = (cast['kind'] == 'pounce' and connected and self.saved['shield']
                        and shield_faces(cast['origin'], point, facing))
            hit = XueZiHit(self, self.saved['serial'], (self.boss['actor'],), tuple(point), 0,
                skill_id=cast['skill'], source_actor=self.boss['actor'],
                ordinary_skill=cast['skill'] if connected and not shielded else 0,
                kind=cast['kind'], at=self.r.clock(), token=self.token, round=self.saved['round'],
                connected=connected, origin=tuple(cast['origin']), direction=cast['direction'],
                locked_ms=cast['start_ms'], shielded=shielded, facing=facing, enraged=self.saved['enraged'])
            from native_juezhi_event_read import capture
            capture(self, hit)
            self.issued = hit
        return self.r._attack(self.issued.position, environment=self.issued)

    def finish_command(self, command, status, message):
        portal = self.r.c.portal
        with portal.lock:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=message)
        self.r.emit('xuezi_portal_result', command_id=command['command_id'], status=status)
        self.command = None

    def enqueue(self, command):
        if (self.command is not None or self.pending is not None or self.issued is not None or not self.active()
                or command['mechanic_token'] != self.token or command['mechanic_round'] != self.saved['round']):
            raise ValueError('雪子机关场次已变化或正在提交')
        self.command = copy.deepcopy(command)

    def command_poll(self):
        command = self.command
        cid = command['command_id']
        if cid in self.saved['commands']:
            self.finish_command(command, 'executed', '该操作已经提交。')
            return []
        operation = next((row for row in self.operations() if row['id'] == command['operation']), None)
        sample = self.r._sample()
        if sample is None:
            return []
        point = sample[0]
        valid = operation is not None and operation['position'] is not None
        if valid:
            target = operation['position']
            valid = (point[3] == target[3] and math.dist(point[:2], target[:2]) <= operation['radius']
                     and abs(point[2] - target[2]) <= rules()['interaction_height_cm'])
        name = command['operation']
        state = self.saved
        if name == 'xuezi_shield':
            valid = valid and not state['shield']
        elif name.startswith('xuezi_anchor:'):
            index = int(name.split(':')[1])
            valid = valid and index not in state['anchors']
        elif name.startswith('xuezi_herb:'):
            index = int(name.split(':')[1])
            valid = valid and len(state['anchors']) == rules()['gold_count'] and state['carried'] is None and index not in state['herbs']
        elif name == 'xuezi_feed':
            valid = valid and state['carried'] is not None and (state['feed_ms'] is None or self.at_ms() >= state['feed_ms'] + rules()['feed_cooldown_ms'])
        else:
            valid = False
        if not valid:
            self.finish_command(command, 'rejected', '机关阶段、距离或持有物已变化。')
            return []
        at = self.at_ms()
        def change(draft):
            value = draft.travel['instance']['xuezi']
            value['commands'].append(cid)
            if name == 'xuezi_shield':
                value['shield'] = True
            elif name.startswith('xuezi_anchor:'):
                value['anchors'].append(index)
            elif name.startswith('xuezi_herb:'):
                value['herbs'].append(index)
                value['carried'] = index
            else:
                value.update(carried=None, fed=value['fed'] + 1, feed_ms=at)
                if value['fed'] == rules()['gold_count']:
                    value.update(phase='released', phase_ms=at, calm_until_ms=at + rules()['calm_ms'],
                                 enraged=False, cast=None)
        def install():
            self.finish_command(command, 'executed', '机关操作已保存。')
            self.r.emit('xuezi_interaction_committed', operation=name, command_id=cid,
                fed=self.saved['fed'], anchors=list(self.saved['anchors']), solo=True)
            return self.r._notice('机关操作已保存。')
        return self.marker(name, change, install)

    def poll(self):
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        self.poll_ground()
        sample = self.r._sample()
        if sample is None:
            return []
        point = sample[0]
        leash = int(self.boss['row']['original_definition']['attributes']['nChaseRange'])
        if self.boss['aggro'] and math.dist(point[:3], self.boss['spawn_physical'][:3]) > leash:
            return self.r._reset_leash(point)
        if self.issued is not None:
            return self.impact(self.issued.position)
        if self.command is not None:
            return self.command_poll()
        state, now = self.saved, self.at_ms()
        if state['started_ms'] is None or state['phase'] in ('closed', 'released'):
            return []
        if state['phase'] == 'gold':
            if not state['enraged'] and now >= state['gold_deadline_ms']:
                def enrage(draft):
                    draft.travel['instance']['xuezi'].update(enraged=True, next_ms=now)
                return self.marker('gold_enrage', enrage,
                    lambda: self.r._notice('金阵超时，雪子狂暴。仍可完成四草投喂。'))
            if state['cast'] is not None:
                return self.impact(point) if now >= state['cast']['due_ms'] else []
            if state['enraged'] and now >= state['next_ms']:
                return self.begin_cast('charge')
            return []
        if state['phase'] == 'p1' and now >= state['started_ms'] + rules()['p1_ms']:
            def enter_p2(draft):
                draft.travel['instance']['xuezi'].update(phase='p2', phase_ms=now, cast=None,
                    links_due_ms=now + rules()['link_delay_ms'], next_ms=now + rules()['pounce_interval_ms'])
            return self.marker('enter_p2', enter_p2)
        cast = state['cast']
        if cast is not None and now>=cast['due_ms']:return self.impact(point)
        if state['phase']=='p2' and now>=max(state['links_due_ms'],self.p2_visible_ms+rules()['link_delay_ms']):
            result = self.link.poll(sample)
            if result is not None:return result
        if cast is not None:return []
        if state['phase'] == 'p2' and state['pounces'] == rules()['pounce_count']:
            return []
        if state['phase']=='p2' and now<self.p2_visible_ms+rules()['pounce_interval_ms']:return []
        if now >= state['next_ms']:
            return self.begin_cast('charge' if state['phase'] == 'p1' else 'pounce')
        return []

    def reject_cast(self, skill):
        return '雪子正在重试原Store提案' if self.pending is not None else None

    def cleanup(self, *, send_leave=True):
        if self.ground_query is not None:
            self.r.terrain.cancel_height(self.ground_query)
            self.ground_query = None
        self.ground_points.clear()
        self.link_wire.clear()
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '雪子场次已经结束。')
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('xuezi_cleanup')
        return self.link.clear()
