"""林未寒原模板，西门吹雪单人离线机制；同一Store与完整职业安装尾段。"""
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
from skill_protocol import build_cast_visual_probe

MAPS = (11624, 11625)
PHASES = ('p1', 'p2_ready', 'p2', 'p3', 'closed')
FIELDS = {'token', 'round', 'serial', 'phase', 'started_ms', 'next_ms', 'clones',
          'clone_deadline_ms', 'merged', 'sword', 'sword_next_ms', 'warning',
          'shield_until_ms', 'shield_ready_ms', 'commands', 'facing',
          'p3_next_ms', 'rear_next_ms', 'residue'}


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/wanmei_ximen.json').read_bytes())


def rules():
    return resources()['rules']


def reset_draft(draft):
    context = draft.travel['instance']
    prior = context.get('ximen')
    if prior is not None:
        for row in prior['clones'].values():
            context['hp'].pop(str(row['actor']), None)
            if row['actor'] in context['dead']:
                context['dead'].remove(row['actor'])
    context['ximen'] = dict(token=uuid.uuid4().hex, round=1 if prior is None else prior['round'] + 1,
        serial=0, phase='p1', started_ms=None, next_ms=None, clones={}, clone_deadline_ms=None,
        merged=0, sword=None, sword_next_ms=None, warning=None, shield_until_ms=0,
        shield_ready_ms=0, commands=[], facing=None, p3_next_ms=None, rear_next_ms=0, residue=None)


def validate_saved(state, context):
    if type(state) is not dict or set(state) != FIELDS or context['map_id'] not in MAPS:
        raise ValueError('西门存档字段或地图不符')
    if (type(state['token']) is not str or len(state['token']) != 32
            or any(c not in '0123456789abcdef' for c in state['token']) or state['phase'] not in PHASES):
        raise ValueError('西门场次或阶段非法')
    for key in ('round', 'serial', 'merged', 'shield_until_ms', 'shield_ready_ms', 'rear_next_ms'):
        if type(state[key]) is not int or state[key] < 0:
            raise ValueError('西门计数非法 ' + key)
    if state['round'] < 1 or state['merged'] > 3:
        raise ValueError('西门轮次或合体数越界')
    for key in ('started_ms', 'next_ms', 'clone_deadline_ms', 'sword_next_ms', 'p3_next_ms'):
        if state[key] is not None and (type(state[key]) is not int or state[key] < 0):
            raise ValueError('西门时刻非法 ' + key)
    commands = state['commands']
    if (type(commands) is not list or any(type(v) is not str or len(v) != 32 for v in commands)
            or len(set(commands)) != len(commands)):
        raise ValueError('西门命令回执非法')
    facing = state['facing']
    if facing is not None and (type(facing) is not list or len(facing) != 2
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in facing)
            or abs(math.hypot(*facing) - 1) > 1e-6):
        raise ValueError('西门面向须为有限单位向量')
    if state['phase'] == 'p3' and (facing is None or state['p3_next_ms'] is None):
        raise ValueError('西门P3缺少面向或周期')
    if type(state['clones']) is not dict:
        raise ValueError('西门分身集合非法')
    actors = []
    for key, row in state['clones'].items():
        if key not in ('0', '1', '2') or type(row) is not dict or set(row) != {'actor', 'template', 'position', 'wire'}:
            raise ValueError('西门分身字段非法')
        expected = (20253901 if context['map_id'] == 11624 else 20253601) + int(key)
        if (type(row['actor']) is not int or row['actor'] <= 0 or row['template'] != expected
                or str(row['actor']) not in context['hp']):
            raise ValueError('西门分身身份或HP引用不符')
        hp = context['hp'][str(row['actor'])]
        if hp[1] != rules()['clone_hp'][int(key)] or not 0 <= hp[0] <= hp[1]:
            raise ValueError('西门分身文档HP不符')
        actors.append(row['actor'])
        for name in ('position', 'wire'):
            point = row[name]
            if (type(point) is not list or len(point) != 4 or type(point[3]) is not int
                    or not 0 <= point[3] <= 255
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in point[:3])):
                raise ValueError('西门分身地形非法')
    if len(set(actors)) != len(actors):
        raise ValueError('西门分身actor重复')
    sword = state['sword']
    if sword is not None and (type(sword) is not dict or set(sword) != {'total', 'index', 'next_ms'}
            or any(type(v) is not int for v in sword.values())
            or not 1 <= sword['total'] <= (4 if context['map_id'] == 11624 else 5)
            or not 0 <= sword['index'] < sword['total'] or sword['next_ms'] < 0 or state['phase'] != 'p2'):
        raise ValueError('西门一剑轮次非法')
    warning = state['warning']
    if warning is not None:
        if (type(warning) is not dict or set(warning) != {'kind', 'started_ms', 'due_ms'}
                or warning['kind'] not in ('sword', 'mark_cast', 'mark_drop')
                or type(warning['started_ms']) is not int or type(warning['due_ms']) is not int
                or not 0 <= warning['started_ms'] < warning['due_ms']):
            raise ValueError('西门预警非法')
        if (warning['kind'] == 'sword' and sword is None
                or warning['kind'] != 'sword' and state['phase'] != 'p3'):
            raise ValueError('西门预警阶段不符')
    residue = state['residue']
    if residue is not None:
        if (type(residue) is not dict or set(residue) != {'position', 'until_ms', 'next_ms'}
                or type(residue['until_ms']) is not int or type(residue['next_ms']) is not int
                or not 0 <= residue['next_ms'] <= residue['until_ms'] or state['phase'] != 'p3'):
            raise ValueError('西门残留期限非法')
        point = residue['position']
        if (type(point) is not list or len(point) != 4 or type(point[3]) is not int
                or not 0 <= point[3] <= 255
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in point[:3])):
            raise ValueError('西门残留位置非法')


def current(runtime):
    mechanic = getattr(runtime, 'document_mechanics', None)
    return mechanic if type(mechanic) is XiMen else None


def damage_nodes():
    row = resources()['skills']['270201']
    f = row['fields']
    return {'270201': dict(id=270201, fields={key: f[key] for key in (
        'm_eLifeDamageType', 'm_nLifeDamageValue', 'm_fLifeDamageFactor', 'm_fLifeDamageParam', 'm_fGongLiDamageFactor')},
        selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
            range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
        declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
        behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
        fixed_categories=[f['m_nCategory' + str(i)] for i in range(1, 5)],
        original_row_sha256=row['sha256'], source='original LinWeihan basic direct coefficient')}


@dataclass(frozen=True)
class XimenHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = 'basic'
    connected: bool = True
    shielded: bool = False
    due_ms: int = 0
    direction: object = None

    @property
    def receipt(self):
        return f'ximen:{self.token}:{self.round}:{self.serial}:{self.kind}'

    def validate(self):
        m = self.controller
        if (not m.active() or self.source is not m.boss or m.token != self.token
                or m.saved['round'] != self.round or m.saved['serial'] != self.serial):
            raise ValueError('西门来袭场次或serial已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.ordinary_skill:
            plan = quote_npc_attack(self.ordinary_skill, r._npc(self.source), defender, policy=POLICY,
                rng=r.rng, catalog_data=r._npc_data(), aggregate_combo=False, incoming=incoming,
                incoming_modifiers=incoming_modifiers, now=self.at)
        else:
            plan = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan['notes'] = ['西门LOCAL机制来袭，原完整技能零伤行独立保存，职业防御与复生沿原Incoming。']
            plan['hits'][0].update(hit=self.connected, blocked=self.shielded)
        plan.update(document_receipt=self.receipt, ximen_kind=self.kind,
                    ximen_connected=self.connected, ximen_shielded=self.shielded)
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('西门来袭缺少同Store回执')


class XiMen:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('西门原本体模板不符')
        self.pending = self.issued = self.command = None
        self.read = self.read_signature = None
        self.ground_query = None
        self.ground = {}
        self.nodes = {}
        self.history = []
        self.closed = self.failed = False

    @property
    def saved(self):
        return self.r.context['ximen']

    @property
    def token(self):
        return self.saved['token']

    def at_ms(self, at=None):
        return round((self.r.clock() if at is None else at) * 1000)

    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0)

    def living(self, context=None):
        context = self.r.context if context is None else context
        return sum(context['hp'][str(row['actor'])][0] > 0 for row in context['ximen']['clones'].values())

    def expired(self):
        due = self.saved['clone_deadline_ms']
        return self.active() and due is not None and self.r.clock() * 1000 >= due

    def project(self, combatant):
        state = self.saved
        if combatant.actor_id != self.boss['actor']:
            return combatant
        mark = 'ximen_owner_projected'
        if mark in combatant.adapter_notes:
            return combatant
        phase, alive = state['phase'], self.living()
        floor = 0
        if phase == 'p1':
            floor = (combatant.max_hp * rules()['p2_percent'][str(self.r.context['map_id'])] + 99) // 100
        elif phase in ('p2_ready', 'p2'):
            floor = (combatant.max_hp * rules()['p3_percent'] + 99) // 100
        bonus = .2 if alive == 3 else .1 if alive == 2 else 0
        bonus += state['merged'] * rules()['merge_damage_percent_per_clone'] / 100
        immune = phase == 'p2_ready' or phase == 'p2' and alive > 0
        return replace(combatant, hp_floor=floor,
            hp_damage_multiplier=0. if immune else combatant.hp_damage_multiplier,
            outgoing_hp_multiplier=combatant.outgoing_hp_multiplier * (1 + bonus),
            adapter_notes=(*combatant.adapter_notes, mark))

    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('ximen_pending')

    def prepare_stage(self, draft, *, resetting=False):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        state = context['ximen']
        hp = context['hp'][str(self.boss['actor'])]
        from native_career_action_read import now
        at = self.at_ms(now(self.r))
        if state['started_ms'] is None and hp[0] < self.r.context['hp'][str(self.boss['actor'])][0]:
            state.update(started_ms=at, next_ms=at + rules()['basic_interval_ms'])
        if draft.powers[0][0] <= 0 or hp[0] <= 0:
            state.update(phase='closed', clone_deadline_ms=None, sword=None, sword_next_ms=None,
                warning=None, shield_until_ms=0, shield_ready_ms=0, residue=None, p3_next_ms=None)
        elif state['phase'] == 'p1' and hp[0] * 100 <= hp[1] * rules()['p2_percent'][str(context['map_id'])]:
            state['phase'] = 'p2_ready'
        elif state['phase'] == 'p2':
            if self.living(context) == 0:
                state['clone_deadline_ms'] = None
            if hp[0] * 100 <= hp[1] * rules()['p3_percent']:
                point = self.r._sample()[0]
                dx, dy = point[0] - self.boss['physical'][0], point[1] - self.boss['physical'][1]
                length = math.hypot(dx, dy)
                facing = [1., 0.] if length == 0 else [dx / length, dy / length]
                state.update(phase='p3', facing=facing, clone_deadline_ms=None, sword=None,
                    sword_next_ms=None, warning=None, shield_until_ms=0, p3_next_ms=at + rules()['p3_cycle_ms'],
                    rear_next_ms=at)

    def store_committed(self):
        # 辅助HP与node必须保留到原职业安装尾段结束，下一poll才单独退休。
        face = self.saved['facing']
        if face is not None:
            self.boss.update(owned_facing_radians=math.atan2(face[1], face[0]), owned_facing_verified=True,
                owned_facing_origin='LOCAL P3 committed fixed direction from actual player sample')

    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('西门已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()

    def retry(self):
        pending = self.pending
        if (self.r.store.state is not pending['before'] or self.saved['serial'] != pending['serial']
                or self.token != pending['token'] or self.saved['round'] != pending['round']
                or vars(pending['draft']) != pending['content']):
            raise ValueError('西门原before/draft/完整内容已变化')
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
            raise ValueError('西门完整安装尾段未提交原draft')
        if pending['hit'] is not None:
            hit, plan = pending['hit'], pending['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, at=hit.at, due_ms=hit.due_ms,
                committed_at=self.r.clock(), damage=plan['damage'], hp_before=plan['expected_hp'],
                hp_after=plan['new_hp'], connected=hit.connected, shielded=hit.shielded,
                incoming_damage=plan['incoming_damage'])
            self.history.append(row)
            self.r.emit('ximen_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is pending:
            self.pending = None
        self.issued = None
        return packets

    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('西门原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('西门原玩家阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')

    def marker(self, kind, change, install=None):
        captured_ms = self.at_ms()
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        state = draft.travel['instance']['ximen']
        receipt = f'ximen:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context = draft.travel['instance']
        context['casts'] = (context['casts'] + [receipt])[-256:]
        state['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.r.emit('ximen_marker_committed', marker_kind=kind, receipt=receipt, phase=self.saved['phase'],
                        serial=self.saved['serial'], captured_ms=captured_ms,
                        clone_deadline_ms=self.saved['clone_deadline_ms'])
            return [] if install is None else install()
        return self.seal(draft, finish, kind=kind)

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        state = draft.travel['instance']['ximen']
        state['serial'] += 1
        at = self.at_ms(hit.at)
        if hit.kind == 'basic':
            state['next_ms'] = at + rules()['basic_interval_ms']
        elif hit.kind == 'sword':
            state['warning'] = None
            sword = state['sword']
            sword['index'] += 1
            sword['next_ms'] = at + rules()['sword_spacing_ms'] - rules()['sword_cast_ms']
            if sword['index'] == sword['total']:
                state['sword'] = None
            if hit.shielded:
                state['shield_until_ms'] = 0
        elif hit.kind == 'rear':
            state['rear_next_ms'] = at + rules()['rear_scan_ms']
        elif hit.kind == 'residue':
            state['residue']['next_ms'] = min(state['residue']['until_ms'], at + rules()['residue_tick_ms'])
        self.prepare_stage(draft)
        return None

    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft, finish, kind=hit.kind, hit=hit, plan=plan)

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def poll_ground(self):
        if self.ground or self.saved['phase'] != 'p2_ready':
            return
        x, y, _, layer = self.boss['spawn_physical']
        points = [dict(key=f'clone:{i}', x=round(x + dx), y=round(y + dy), layer=layer)
                  for i, (dx, dy) in enumerate(rules()['clone_offsets'])]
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
            raise ValueError('西门分身地形场景不符')
        answers = {row['key']: row for row in answer['points']}
        ground = {}
        for point in points:
            value = answers[point['key']]
            if not value['ok']:
                return
            if ((value['x'], value['y'], value['layer']) != (point['x'], point['y'], layer)
                    or not all(math.isfinite(value[k]) for k in ('physical_z', 'wire_z'))
                    or not 0 <= round(value['wire_z']) < 2**24):
                raise ValueError('西门分身地形坐标不符')
            ground[point['key']] = dict(position=[value['x'], value['y'], value['physical_z'], layer],
                wire=[value['x'], value['y'], round(value['wire_z']), layer])
        self.ground = ground

    def spawn_clones(self):
        at = self.at_ms()
        def change(draft):
            context = draft.travel['instance']
            state = context['ximen']
            state.update(phase='p2', clone_deadline_ms=at + rules()['clone_ms'],
                         sword_next_ms=at + rules()['sword_first_ms'])
            base = 20253901 if context['map_id'] == 11624 else 20253601
            for i, maximum in enumerate(rules()['clone_hp']):
                identity = f'{context["id"]}:{self.token}:{state["round"]}:clone:{i}'
                actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
                state['clones'][str(i)] = dict(actor=actor, template=base+i, **copy.deepcopy(self.ground[f'clone:{i}']))
                context['hp'][str(actor)] = [maximum, maximum]
        def install():
            packets = []
            for row in self.saved['clones'].values():
                attrs = resources()['npcs'][str(row['template'])]['attributes']
                hp = tuple(self.r.context['hp'][str(row['actor'])])
                dp = int(attrs['nMAX_DINGLI'])
                definition = dict(boss_id=2, template_id=row['template'], name=attrs['szName'],
                    level=int(attrs['nLevel']), max_hp=hp[1], skills=[],
                    position=dict(zip(('x', 'y', 'z', 'layer'), row['wire'])),
                    original_definition=dict(attributes=copy.deepcopy(attrs)))
                node = dict(actor=row['actor'], row=definition, hp=hp, dingli=(dp, dp),
                    physical=tuple(row['position']), wire=tuple(row['wire']),
                    spawn_physical=tuple(row['position']), spawn_wire=tuple(row['wire']),
                    visible=True, enemy=True, service=False, target_is_boss=False, aggro=False,
                    phase=0, step=None, next_attack=0, last_move=self.r.clock(), skill_ready={}, skill_index=0,
                    owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='LOCAL static clone')
                self.nodes[node['actor']] = self.r.dungeon_units[node['actor']] = node
                packets.extend([build_npc_spawn(NpcSpawn(node['actor'], row['template'], *node['wire'][:3],
                    layer=node['wire'][3], name=definition['name'], level=definition['level'], hp=hp,
                    camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
                    build_unit_powers(node['actor'], hp=hp, dingli=node['dingli'])])
            return packets + self.r._notice('三阵眼已出现，40秒内清除；本体100%减伤。')
        return self.marker('clone_spawn', change, install)

    def remove_nodes(self, actors):
        packets = []
        for actor in actors:
            node = self.nodes.pop(actor)
            if self.r.dungeon_units.get(actor) is not node:
                raise ValueError('西门分身registry身份已变化')
            self.r.dungeon_units.pop(actor)
            if node['visible']:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        return packets

    def retire_clones(self):
        rows = self.saved['clones']
        keys = [key for key, row in rows.items()
                if self.r.context['hp'][str(row['actor'])][0] == 0]
        actors = [rows[key]['actor'] for key in keys]
        def change(draft):
            context = draft.travel['instance']
            for key, actor in zip(keys, actors):
                context['ximen']['clones'].pop(key)
                context['hp'].pop(str(actor))
                if actor in context['dead']:
                    context['dead'].remove(actor)
        return self.marker('clone_retire', change, lambda: self.remove_nodes(actors))

    def cancel_uncommitted(self):
        if self.pending is not None:
            if self.r.store.state is not self.pending['before']:
                raise ValueError('西门截止不能撤销已提交安装尾段')
            self.pending = None
        self.issued = None
        self.read = self.read_signature = None
        self.r.c.active[0].entry_skills.cancel('ximen_clone_deadline')
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '分身合体截止，原操作已撤销。')
        return self.r._clear_casts()

    def merge_clones(self):
        if self.pending is not None and self.pending['kind'] == 'clone_merge':
            return self.retry()
        packets = self.cancel_uncommitted()
        alive = self.living()
        actors = list(self.nodes)
        def change(draft):
            context = draft.travel['instance']
            state = context['ximen']
            for row in state['clones'].values():
                context['hp'].pop(str(row['actor']))
                if row['actor'] in context['dead']:
                    context['dead'].remove(row['actor'])
            state.update(clones={}, clone_deadline_ms=None, merged=alive)
        return packets + self.marker('clone_merge', change,
            lambda: self.remove_nodes(actors) + self.r._notice(f'{alive}个阵眼合体，LOCAL每个增加10%来袭。'))

    def cast_visual(self, skill):
        self.r.flow = (self.r.flow + 1) & 65535
        face = self.saved['facing']
        direction = None if face is None else math.atan2(face[1], face[0])
        return [build_cast_visual_probe(skill, self.boss['actor'], self.r.flow, routine=0x21, caster_direction=direction)]

    def sword_windup(self, *, new_round):
        at = self.at_ms()
        total = rules()['sword_base'][str(self.r.context['map_id'])] + self.living()
        def change(draft):
            state = draft.travel['instance']['ximen']
            if new_round:
                state['sword'] = dict(total=total, index=0, next_ms=at)
                state['sword_next_ms'] = at + rules()['sword_cycle_ms']
            state['warning'] = dict(kind='sword', started_ms=at, due_ms=at + rules()['sword_cast_ms'])
        def install():
            sword = self.saved['sword']
            return self.cast_visual(270230 + sword['index']) + self.r._notice(
                f'一剑西来 {sword["index"] + 1}/{sword["total"]}，1秒读条，请开启灵犀一指。')
        return self.marker('sword_round' if new_round else 'sword_windup', change, install)

    def shielded(self, at):
        return at * 1000 < self.saved['shield_until_ms']

    def issue_hit(self, kind, point, due, *, connected=True, shielded=False):
        at = self.r.clock()
        ordinary = rules()['basic_skill'] if kind == 'basic' else 0
        skill = ordinary or (270230 + self.saved['sword']['index'] if kind == 'sword' else 270368 if kind == 'rear' else 270363)
        percent = 0 if ordinary else rules()[kind + '_damage_percent']
        amount = self.r.store.state.powers[0][1] * percent // 100
        if kind == 'sword':
            alive = self.living()
            bonus = (20 if alive == 3 else 10 if alive == 2 else 0) + self.saved['merged'] * rules()['merge_damage_percent_per_clone']
            amount = amount * (100 + bonus) // 100
        if not connected or shielded:
            amount = 0
        face = self.saved['facing']
        hit = XimenHit(self, self.saved['serial'], (self.boss['actor'],), tuple(point), amount,
            skill_id=skill, source_actor=self.boss['actor'], ordinary_skill=ordinary,
            at=at, token=self.token, round=self.saved['round'], kind=kind,
            connected=connected, shielded=shielded, due_ms=due,
            direction=None if face is None else math.atan2(face[1], face[0]))
        from native_juezhi_event_read import capture
        capture(self, hit)
        self.issued = hit
        return self.r._attack(hit.position, environment=hit)

    def rear(self, point):
        boss, face = self.boss['physical'], self.saved['facing']
        dx, dy = point[0] - boss[0], point[1] - boss[1]
        length = math.hypot(dx, dy)
        return (point[3] == boss[3] and 0 < length <= rules()['rear_radius_cm']
            and abs(point[2] - boss[2]) <= rules()['rear_height_cm']
            and -(dx * face[0] + dy * face[1]) / length >= math.cos(math.radians(rules()['rear_angle_degrees'] / 2)))

    def p3_poll(self, point):
        state, at = self.saved, self.at_ms()
        if at >= state['rear_next_ms'] and self.rear(point):
            return self.issue_hit('rear', point, state['rear_next_ms'])
        residue = state['residue']
        if residue is not None and at >= residue['until_ms']:
            return self.marker('residue_expire', lambda d: d.travel['instance']['ximen'].update(residue=None))
        warning = state['warning']
        if warning is not None and at >= warning['due_ms']:
            if warning['kind'] == 'mark_cast':
                def change(draft):
                    draft.travel['instance']['ximen']['warning'] = dict(
                        kind='mark_drop', started_ms=at, due_ms=at + rules()['mark_ms'])
                return self.marker('mark_applied', change, lambda: self.r._notice('被标记，3秒后在本人位置留下剑气，请向侧面排放。'))
            def change(draft):
                draft.travel['instance']['ximen'].update(warning=None, residue=dict(
                    position=list(point), until_ms=at + rules()['residue_ms'], next_ms=at + rules()['residue_tick_ms']))
            return self.marker('residue_spawn', change, lambda: self.r._notice('剑气残留10秒，离开250cm范围。'))
        if warning is None and at >= state['p3_next_ms']:
            def change(draft):
                draft.travel['instance']['ximen'].update(p3_next_ms=at + rules()['p3_cycle_ms'],
                    warning=dict(kind='mark_cast', started_ms=at, due_ms=at + rules()['p3_cast_ms']))
            return self.marker('p3_mark_cast', change, lambda: self.cast_visual(270369))
        if residue is not None and at >= residue['next_ms']:
            target = residue['position']
            connected = (point[3] == target[3] and math.dist(point[:2], target[:2]) <= rules()['residue_radius_cm']
                and abs(point[2] - target[2]) <= rules()['residue_height_cm'])
            return self.issue_hit('residue', point, residue['next_ms'], connected=connected)
        return None

    def operations(self):
        return [dict(id='ximen_shield', label='灵犀一指，盾2秒／冷却3秒',
            enabled=self.active() and self.saved['phase'] == 'p2' and not self.expired()
                and self.pending is None and self.command is None and self.r.clock()*1000 >= self.saved['shield_ready_ms'])]

    def snapshot(self):
        state = copy.deepcopy(self.saved)
        return dict(kind='wanmei_ximen', **state, title='林未寒（西门吹雪）',
            text='清三阵眼解除本体免伤。按编号开盾。P3避开标示背面，侧向排剑气。',
            operations=self.operations(), pending=self.pending is not None, living_clones=self.living(),
            now_ms=self.at_ms(), rear_geometry=dict(angle=rules()['rear_angle_degrees'], radius=rules()['rear_radius_cm']),
            mode='LOCAL_solo', shared_verified=False, unfinished=list(resources()['unfinished']))

    def finish_command(self, command, status, message):
        portal = self.r.c.portal
        with portal.lock:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=message)
        self.command = None

    def enqueue(self, command):
        if (not self.active() or self.command is not None or self.pending is not None or self.issued is not None
                or command['mechanic_token'] != self.token or command['mechanic_round'] != self.saved['round']):
            raise ValueError('西门场次变化或提案正在提交')
        self.command = copy.deepcopy(command)

    def command_poll(self):
        command, at = self.command, self.at_ms()
        if command['command_id'] in self.saved['commands']:
            self.finish_command(command, 'executed', '灵犀一指已经提交。')
            return []
        if (command['operation'] != 'ximen_shield' or self.saved['phase'] != 'p2'
                or at < self.saved['shield_ready_ms']):
            self.finish_command(command, 'rejected', '灵犀一指阶段或冷却不符。')
            return []
        def change(draft):
            state = draft.travel['instance']['ximen']
            state['commands'].append(command['command_id'])
            state.update(shield_until_ms=at + rules()['shield_ms'], shield_ready_ms=at + rules()['shield_cd_ms'])
        def install():
            self.finish_command(command, 'executed', '灵犀一指已保存，持续2秒。')
            return self.r._notice('灵犀一指已开启，2秒内抵挡一次一剑西来。')
        return self.marker('shield', change, install)

    def bound(self):
        from native_career_action_read import now
        return self.active() and self.shielded(now(self.r))

    def reject_cast(self, skill):
        if self.pending is not None:
            return '西门正在重试原Store提案'
        if self.expired():
            return '分身合体截止正在结算'
        if self.bound() and skill not in (270210, 270270, 270370, 270376, 270375):
            return '灵犀一指原41525状态限制技能'
        return None

    def poll(self):
        if self.active() and self.expired():
            return self.merge_clones()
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
        if self.issued is not None:
            return self.r._attack(self.issued.position, environment=self.issued)
        if self.saved['clones'] and any(self.r.context['hp'][str(row['actor'])][0] == 0 for row in self.saved['clones'].values()):
            return self.retire_clones()
        phase, at = self.saved['phase'], self.at_ms()
        if phase == 'p2_ready':
            self.poll_ground()
            return self.spawn_clones() if self.ground else []
        if phase == 'p2':
            warning, sword = self.saved['warning'], self.saved['sword']
            if warning is not None and at >= warning['due_ms']:
                return self.issue_hit('sword', point, warning['due_ms'], shielded=self.shielded(self.r.clock()))
            if self.command is not None:
                return self.command_poll()
            if warning is None:
                if sword is not None and at >= sword['next_ms']:
                    return self.sword_windup(new_round=False)
                if sword is None and at >= self.saved['sword_next_ms']:
                    return self.sword_windup(new_round=True)
        elif self.command is not None:
            return self.command_poll()
        if phase == 'p3':
            packets = self.p3_poll(point)
            if packets is not None:
                return packets
        if (self.saved['next_ms'] is not None and at >= self.saved['next_ms']
                and math.dist(point[:3], self.boss['physical'][:3]) <= 500):
            return self.issue_hit('basic', point, self.saved['next_ms'])
        return []

    def cleanup(self, *, send_leave=True):
        if self.ground_query is not None:
            self.r.terrain.cancel_height(self.ground_query)
            self.ground_query = None
        self.ground.clear()
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '西门场次已结束。')
        packets = self.remove_nodes(list(self.nodes))
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('ximen_cleanup')
        return packets if send_leave else []
