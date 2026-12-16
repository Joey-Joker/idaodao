"""薛无眉P1。原技能/几何与明确LOCAL调度，共用Runtime的完整Store安装尾段。"""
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

MAPS = (11620, 11621)


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/juezhi_xuewumei_p1.json').read_bytes())


def initial(context):
    prior = context.get('xuewumei')
    return dict(token=uuid.uuid4().hex, round=1 if prior is None else prior['round'] + 1,
        phase='p1', serial=0, started_ms=None, cycle=0, next_index=0,
        cast=None, callbacks=[], circles=[], control=None, marks=0,
        transition_ms=None, fast_skip=False, p2=None, p3=None)


def reset_draft(draft):
    context = draft.travel['instance']
    prior = context.get('xuewumei')
    if prior is not None:
        actors = {row['actor'] for row in prior['circles']}
        if prior['p2'] is not None:actors.update(prior['p2']['actors'])
        for actor in actors:
            context['hp'].pop(str(actor), None)
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]
    context['xuewumei'] = initial(context)


def validate_saved(state, context):
    fields = {'token', 'round', 'phase', 'serial', 'started_ms', 'cycle', 'next_index',
              'cast', 'callbacks', 'circles', 'control', 'marks', 'transition_ms', 'fast_skip', 'p2', 'p3'}
    if type(state) is not dict or set(state) != fields or context['map_id'] not in MAPS:
        raise ValueError('薛无眉存档字段或地图不符')
    if (type(state['token']) is not str or len(state['token']) != 32
            or state['phase'] not in ('p1', 'p2', 'p3', 'closed')):
        raise ValueError('薛无眉场次或未实现阶段不符')
    from native_xuewumei_p2 import validate_saved as validate_p2
    validate_p2(state['p2'])
    from native_xuewumei_p3 import validate_saved as validate_p3
    validate_p3(state['p3'])
    if state['phase'] == 'p3' and state['p3'] is None:raise ValueError('薛无眉P3状态缺失')
    if state['phase'] in ('p2', 'p3') and state['p2'] is None:raise ValueError('薛无眉P2状态缺失')
    for name in ('round', 'serial', 'cycle', 'next_index', 'marks'):
        if type(state[name]) is not int or state[name] < 0:
            raise ValueError('薛无眉计数不符 ' + name)
    if state['round'] < 1 or state['next_index'] > 2 or state['marks'] > 10:
        raise ValueError('薛无眉轮次或层数越界')
    for name in ('started_ms', 'transition_ms'):
        value = state[name]
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError('薛无眉时刻不符 ' + name)
    if type(state['fast_skip']) is not bool:
        raise ValueError('薛无眉快打记录不符')
    cast = state['cast']
    if cast is not None:
        if (set(cast) != {'skill', 'start_ms', 'due_ms', 'origin', 'direction'}
                or cast['skill'] not in (235802, 235803, 235819)
                or cast['due_ms'] - cast['start_ms'] != round(resources()['skills'][str(cast['skill'])]['fields']['m_fCastLength'])):
            raise ValueError('薛无眉原读条不符')
        position(cast['origin'])
        if not math.isfinite(cast['direction']):
            raise ValueError('薛无眉方向不符')
    for callback in state['callbacks']:
        if (set(callback) != {'key', 'skill', 'due_ms', 'origin', 'direction'}
                or str(callback['skill']) not in resources()['skills']
                or type(callback['due_ms']) is not int or callback['due_ms'] < 0):
            raise ValueError('薛无眉回调不符')
        position(callback['origin'])
    for circle in state['circles']:
        if (set(circle) != {'actor', 'template', 'physical', 'wire', 'born_ms', 'until_ms', 'next_ms'}
                or circle['template'] != 20252405 or str(circle['actor']) not in context['hp']
                or circle['until_ms'] - circle['born_ms'] != resources()['local']['circle_lifetime_ms']):
            raise ValueError('薛无眉紫圈缺少原血池或期限')
        position(circle['physical'])
        position(circle['wire'])
    control = state['control']
    if control is not None:
        if (set(control) != {'at', 'until', 'source', 'receipt', 'round'}
                or not all(type(control[key]) in (int, float) and math.isfinite(control[key]) for key in ('at', 'until'))
                or control['until'] < control['at'] or control['round'] != state['round']):
            raise ValueError('薛无眉控制期限或原source不符')
    if state['phase'] not in ('p1', 'p3') and (cast is not None or state['callbacks'] or state['circles']):
        raise ValueError('薛无眉旧P1事务未撤销')
    if state['phase'] not in ('p1', 'p3') and control is not None:
        hole = state['p2']['protection']['hole'] if state['phase'] == 'p2' else None
        if (hole is None or hole['status'] != 'active' or control['source'] != hole['actor']
                or control['receipt'] not in context['casts']
                or not hole['active_ms'] / 1000 <= control['at'] < hole['until_ms'] / 1000):
            raise ValueError('薛无眉P2束缚缺少本人法阵来源或原receipt')


def position(value):
    if (not isinstance(value, (tuple, list)) or len(value) != 4
            or not all(type(v) in (int, float) and math.isfinite(v) for v in value[:3])
            or type(value[3]) is not int or not 0 <= value[3] <= 255):
        raise ValueError('薛无眉位置须为已验证同层物理坐标')


def damage_nodes():
    nodes = {}
    from native_xuewumei_protection import resources as protection_resources
    rows = {**resources()['skills'], '235832': protection_resources()['skills']['235832']}
    for key, row in rows.items():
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
            source='original direct row; callbacks scheduled separately', original_row_sha256=row['sha256'])
        if key == '235832':
            # 纯报价标量射程包住原水平220/高度250圆柱，实际接触仍由原几何筛选。
            nodes[key]['selection']['distanceMax'] = math.hypot(f['m_fSelectRange'], f['m_nSelectHeight'])
    return nodes


def current(runtime):
    mechanic = getattr(runtime, 'document_mechanics', None)
    return mechanic if type(mechanic) is XueWumei else None


@dataclass(frozen=True)
class XueHit(HazardHit):
    kind: str = 'cast'
    channel: str = 'p1'
    key: str = ''
    at: float = 0.
    token: str = ''
    round: int = 0
    connected: bool = True
    origin: tuple = ()
    direction: float = 0.

    @property
    def receipt(self):
        return f'xuewumei:{self.token}:{self.round}:{self.serial}:{self.channel}:{self.kind}:{self.key}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.saved['token'] != self.token or m.saved['round'] != self.round
                or m.saved['serial'] != self.serial or self.source is None
                or self.source['hp'][0] <= 0 or self.source['actor'] != self.source_actor):
            raise ValueError('薛无眉来袭场次、受方或source已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        if self.ordinary_skill and self.connected:
            self.validate()
            r = self.controller.r
            caster = r._npc(self.source)
            if self.channel == 'p2' and self.kind == 'p2_blackhole':
                from native_xuewumei_protection import source_record_valid
                if (self.ordinary_skill != 235832 or self.controller.nodes.get(self.source_actor) is not self.source
                        or not source_record_valid(self.controller.p2, self, False)):
                    raise ValueError('黑洞原伤害缺少同owner法阵来源')
                caster = replace(caster, enemy=True)
            plan = quote_npc_attack(self.ordinary_skill, caster, defender,
                policy=POLICY, rng=r.rng, catalog_data=r._npc_data(), aggregate_combo=False,
                incoming=incoming, incoming_modifiers=incoming_modifiers, now=self.at)
        else:
            # 未连接时仍保留零伤事件，但不进入原正伤报价，避免消费命中/格挡RNG。
            plan = HazardHit.quote(replace(self, ordinary_skill=0, damage=self.damage if self.connected else 0),
                defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = self.connected
        plan.update(document_receipt=self.receipt, xuewumei_kind=self.kind, xuewumei_channel=self.channel)
        plan['notes'] = ['薛无眉原直接伤害字段及既有离线防御；调度/持续圈规则明确LOCAL。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('薛无眉来袭缺少同Store凭据')


@dataclass(frozen=True)
class XueControl:
    owner: object
    hit: XueHit
    until: float

    def feedback(self, packets):
        return packets


class XueWumei:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('薛无眉原模板不符')
        self.pending = None
        self.read = self.read_signature = None
        self.history = []
        self.nodes = {}
        self.seen = {}
        self.closed = False
        self.last_phase = self.saved['phase']
        from native_xuewumei_p2 import XueP2
        self.p2 = XueP2(self)
        from native_xuewumei_p3 import XueP3
        self.p3 = XueP3(self)
        self.bound_scope = (runtime.mall.actor, runtime.context['map_id'], runtime.scene, runtime.instance)

    @property
    def saved(self):
        return self.r.context['xuewumei']

    @property
    def token(self):
        return self.saved['token']

    def at_ms(self, at=None):
        return round((self.r.clock() if at is None else at) * 1000)

    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0)

    def snapshot(self):
        if self.saved['phase'] == 'p2':return self.p2.snapshot()
        if self.saved['phase'] == 'p3':return self.p3.snapshot()
        return dict(kind='xuewumei_p1', **copy.deepcopy(self.saved), pending=self.pending is not None,
            title='薛无眉', text='贪风与厌月可走位躲避，逆流束缚可用已付费解控。',
            operations=[], targets=[],
            local_rules=True, original_f_verified=False, production_deployment_eligible=False,
            unfinished=list(resources()['unfinished']))

    def project(self, combatant):
        if self.saved['phase'] == 'p2':return self.p2.project(combatant)
        if self.saved['phase'] == 'p3':return self.p3.project(combatant)
        if self.saved['phase'] == 'closed':return combatant
        if combatant.actor_id == self.boss['actor']:
            return replace(combatant, hp_floor=(combatant.max_hp * 85 + 99) // 100)
        if combatant.actor_id in self.nodes:
            return replace(combatant, enemy=False)
        return combatant

    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('xuewumei_pending')
        self.p3.validate_store(draft)

    def prepare_stage(self, draft, *, resetting=False):
        if resetting:
            return
        self.validate_store(draft)
        context = draft.travel['instance']
        state = context['xuewumei']
        now = self.at_ms()
        hp = context['hp'][str(self.boss['actor'])]
        old_hp = self.r.context['hp'][str(self.boss['actor'])]
        if state['started_ms'] is None and hp[0] < old_hp[0]:
            state['started_ms'] = now
        if draft.powers[0][0] <= 0:
            if state['p2'] is not None:self.p2.close_draft(draft)
            state['phase'] = 'closed'
        elif state['phase'] == 'p1' and hp[0] * 100 <= hp[1] * 85:
            self.p2.prepare_enter(draft, self.r.clock())
            state['transition_ms'] = now
            state['fast_skip'] = state['started_ms'] is not None and now < state['started_ms'] + resources()['local']['fast_skip_window_ms']
        if state['phase'] == 'p2':self.p2.prepare_stage(draft)
        self.p3.prepare_stage(draft)
        if state['phase'] not in ('p1', 'p3'):
            self.retire_nodes(draft, [row['actor'] for row in state['circles']])
            state.update(cast=None, callbacks=[], circles=[])
            if self.saved['phase'] == 'p1' or state['phase'] != 'p2':
                state['control'] = None

    def store_committed(self):
        packets = []
        for actor, node in tuple(self.nodes.items()):
            if str(actor) not in self.r.context['hp']:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
                self.r.dungeon_units.pop(actor)
                del self.nodes[actor]
        if self.saved['phase'] != self.last_phase:
            self.r.emit('xuewumei_phase_committed', phase=self.saved['phase'],
                transition_ms=self.saved['transition_ms'], fast_skip=self.saved['fast_skip'])
            if self.saved['phase'] == 'p2':
                packets.extend(self.r._notice('收集能量并向越九九传递。'))
            elif self.saved['phase'] != 'p1':packets.extend(self.p2.cleanup())
            self.last_phase = self.saved['phase']
        self.r.c.scene_cleanup.extend(packets)

    def hit_committed(self, node):
        return []

    def seal(self, draft, finish, *, kind, hit=None, plan=None, incoming=None, control=None):
        if self.pending is not None:
            raise ValueError('薛无眉已有待提交提案')
        self.prepare_stage(draft)
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), incoming=incoming,
            control=control, serial=self.saved['serial'], token=self.token, round=self.saved['round'],
            rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()

    def retry(self):
        pending = self.pending
        if (self.r.store.state is not pending['before'] or self.saved['serial'] != pending['serial']
                or self.token != pending['token'] or self.saved['round'] != pending['round']
                or vars(pending['draft']) != pending['content']):
            raise ValueError('薛无眉封存before/draft/代次已变化')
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
            raise ValueError('薛无眉完整安装尾段未提交原draft')
        hit = pending['hit']
        if hit is not None:
            plan = pending['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, channel=hit.channel, key=hit.key,
                skill=hit.skill_id, at=hit.at, committed_at=self.r.clock(), connected=hit.connected,
                damage=plan['damage'], incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'],
                controlled=pending['control'] is not None, serial=hit.serial)
            self.history.append(row)
            self.r.emit('xuewumei_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is pending:
            self.pending = None
        return packets

    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('薛无眉原玩家伤害阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('薛无眉原玩家伤害阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')

    def marker(self, kind, change, install=None):
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        context = draft.travel['instance']
        receipt = f'xuewumei:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context['casts'] = (context['casts'] + [receipt])[-256:]
        context['xuewumei']['serial'] += 1

        def finish():
            self.r._commit(draft)
            return [] if install is None else install()

        return self.seal(draft, finish, kind=kind)

    def prepare_node(self, draft, *, template, physical, wire, label, attributes):
        position(physical)
        position(wire)
        if any(abs(physical[i] - wire[i]) >= 1 for i in (0, 1)) or physical[3] != wire[3]:
            raise ValueError('薛无眉节点的物理/线坐标不属于同地面点')
        identity = f'{self.token}:{self.saved["round"]}:{self.saved["serial"]}:{template}:{label}'
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
        hp = int(attributes['nMAX_HP'])
        dp = int(attributes['nMAX_DINGLI'])
        row = dict(boss_id=6, template_id=template, name=label, level=int(attributes['nLevel']),
            max_hp=hp, skills=[], position=dict(zip(('x', 'y', 'z', 'layer'), wire)),
            original_definition=dict(attributes=copy.deepcopy(attributes)))
        node = dict(actor=actor, row=row, hp=(hp, hp), dingli=(dp, dp),
            physical=tuple(physical), wire=tuple(wire), spawn_physical=tuple(physical), spawn_wire=tuple(wire),
            enemy=False, visible=True, service=False, target_is_boss=False, aggro=False,
            phase=0, step=None, next_attack=0, last_move=self.r.clock(), skill_ready={}, skill_index=0,
            owned_facing_radians=0., owned_facing_verified=True,
            owned_facing_origin='LOCAL placement at captured original TerrainBridge position')
        if str(actor) in draft.travel['instance']['hp']:
            raise ValueError('薛无眉节点actor重复')
        draft.travel['instance']['hp'][str(actor)] = [hp, hp]
        return node

    def install_node(self, node):
        actor = node['actor']
        if actor in self.r.dungeon_units or self.r.context['hp'][str(actor)] != list(node['hp']):
            raise ValueError('薛无眉节点安装缺少唯一Store血池')
        self.nodes[actor] = self.r.dungeon_units[actor] = node
        attrs = node['row']['original_definition']['attributes']
        return [build_npc_spawn(NpcSpawn(actor, node['row']['template_id'], *node['wire'][:3],
            layer=node['wire'][3], name=node['row']['name'], level=node['row']['level'], hp=node['hp'],
            camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
            build_unit_powers(actor, hp=node['hp'], dingli=node['dingli'])]

    def retire_nodes(self, draft, actors):
        context = draft.travel['instance']
        for actor in actors:
            context['hp'].pop(str(actor), None)
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]

    def prepare_control(self, hit, plan, incoming):
        if hit.kind not in ('reverse_bind', 'circle', 'p2_blackhole') or not hit.connected or plan['killed']:
            return None
        if hit.kind == 'p2_blackhole':
            from native_xuewumei_protection import covered
            if covered(self.p2, hit.at):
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
        return XueControl(self, hit, hit.at + resources()['local']['control_ms'] / 1000)

    def install_control(self, control):
        if control.owner is not self or control.hit.receipt not in self.r.context['casts']:
            raise ValueError('薛无眉控制缺少原本人Store')
        if self.bound():
            self.r.c.active[0].entry_skills.cancel('xuewumei_reverse_bind')
        return self.r._notice('逆流束缚：可使用已付费解控。')

    def bound(self):
        control = self.saved['control']
        return (self.active() and control is not None and self.r.clock() < control['until']
                and control['round'] == self.saved['round'] and self.boss['hp'][0] > 0)

    def reject_cast(self, skill):
        if self.p3.expired():return '薛无眉决战已到截止时刻'
        if self.pending is not None:
            return '薛无眉正在重试原Store提案'
        if not self.bound():
            return None
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        if skill in ESCAPES or input_owned(self.r.c.active[0].entry_skills, skill):
            return None
        return '逆流束缚：等待恢复或使用解控'

    def accepted(self, key, cast):
        if not cast['charged'] or not cast['accepted'] or self.seen.get(key) is cast:
            return []
        self.seen[key] = cast
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        if self.bound() and (key[0] in ESCAPES or input_owned(self.r.c.active[0].entry_skills, key[0])):
            def change(draft):
                draft.travel['instance']['xuewumei']['control'] = None
            return self.marker('paid_escape', change, lambda: self.r._notice('逆流束缚已解除。'))
        return []

    def callback(self, state, skill, due_ms, origin, direction):
        key = f'{state["serial"]}:{skill}:{due_ms}'
        state['callbacks'].append(dict(key=key, skill=skill, due_ms=due_ms,
                                      origin=list(origin), direction=direction))

    def prepare_hit(self, hit, draft, plan, incoming, control):
        if hit.channel == 'p3':
            self.p3.prepare_hit(draft, hit, plan)
            draft.travel['instance']['xuewumei']['serial'] += 1
            return
        if hit.channel == 'p2':
            self.p2.prepare_hit(draft, hit, plan)
            if control is not None:
                draft.travel['instance']['xuewumei']['control'] = dict(
                    at=hit.at, until=control.until, source=hit.source_actor,
                    receipt=hit.receipt, round=hit.round)
            draft.travel['instance']['xuewumei']['serial'] += 1
            return
        if hit.channel != 'p1':
            raise ValueError('薛无眉P2来袭须由主合并对应模块分派')
        state = draft.travel['instance']['xuewumei']
        at_ms = self.at_ms(hit.at)
        if hit.kind == 'cast':
            state['cast'] = None
            if hit.skill_id in (235802, 235803):
                if hit.connected and any(row['hit'] for row in plan['hits']):
                    state['marks'] = min(10, state['marks'] + 1)
                delay = 2400 if hit.skill_id == 235802 else 2200
                self.callback(state, 235804, at_ms + delay, hit.origin, hit.direction)
            else:
                for skill, delay in ((235842, 1000), (236025, 6000), (235837, 9700)):
                    self.callback(state, skill, at_ms + delay, hit.origin, hit.direction)
            if state['phase'] == 'p1':
                state['next_index'] += 1
                if state['next_index'] == 3:
                    state['next_index'] = 0
                    state['cycle'] += 1
        elif hit.kind == 'circle':
            circle = next(row for row in state['circles'] if str(row['actor']) == hit.key)
            circle['next_ms'] = at_ms + resources()['local']['circle_interval_ms']
        else:
            state['callbacks'] = [row for row in state['callbacks'] if row['key'] != hit.key]
            if hit.skill_id == 236025:
                self.callback(state, 235835, at_ms + 2710, hit.origin, hit.direction)
        if control is not None:
            state['control'] = dict(at=hit.at, until=control.until, source=hit.source_actor,
                                   receipt=hit.receipt, round=hit.round)
        state['serial'] += 1

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        self.prepare_hit(hit, draft, plan, incoming, control)
        node = None
        if hit.kind == 'reverse_bind' and hit.connected and not plan['killed']:
            sample = self.r._sample()
            if sample is None or tuple(sample[0]) != hit.position:
                raise ValueError('薛无眉紫圈缺少原事件同位sample')
            node = self.prepare_node(draft, template=20252405, physical=sample[0], wire=sample[1],
                label='逆流紫圈', attributes=resources()['npcs']['20252405']['attributes'])
            at_ms = self.at_ms(hit.at)
            draft.travel['instance']['xuewumei']['circles'].append(dict(actor=node['actor'], template=20252405,
                physical=list(node['physical']), wire=list(node['wire']), born_ms=at_ms,
                until_ms=at_ms + resources()['local']['circle_lifetime_ms'],
                next_ms=at_ms + resources()['local']['circle_interval_ms']))

        self.prepare_stage(draft)
        return node

    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        def installed():
            packets = finish()
            if prepared_node is not None and str(prepared_node['actor']) in self.r.context['hp']:
                packets.extend(self.install_node(prepared_node))
            packets.extend(self.hit_installed(hit, plan, control))
            return packets

        return self.seal(draft, installed, kind=hit.kind, hit=hit, plan=plan, incoming=incoming, control=control)

    def hit_installed(self, hit, plan, control):
        if hit.channel in ('p2', 'p3'):return []
        if hit.channel != 'p1':
            raise ValueError('薛无眉P2安装须由主合并模块分派')
        return []

    def issue_hit(self, *, kind, skill_id, position, origin, direction, connected,
                  key='', damage=0, ordinary_skill=0, at=None, channel='p1', source=None):
        source = self.boss if source is None else source
        hit = XueHit(self, self.saved['serial'], (source['actor'],), tuple(position), damage,
            skill_id=skill_id, source_actor=source['actor'], ordinary_skill=ordinary_skill,
            kind=kind, channel=channel, key=key, at=self.r.clock() if at is None else at,
            token=self.token, round=self.saved['round'], connected=connected,
            origin=tuple(origin), direction=direction)
        from native_juezhi_event_read import capture
        capture(self, hit)
        return self.r._attack(position, environment=hit)

    def poll(self):
        if self.p3.expired():return self.p3.poll_deadline()
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        sample = self.r._sample()
        if sample is None:
            return []
        point, wire = sample
        leash = max(3000, int(self.boss['row']['original_definition']['attributes']['nChaseRange']))
        if self.boss['aggro'] and math.dist(point[:3], self.boss['spawn_physical'][:3]) > leash:
            return self.r._reset_leash(point)
        state = self.saved
        if state['phase'] == 'p2':return self.p2.poll()
        if state['phase'] == 'p3':return self.p3.poll()
        if state['phase'] != 'p1' or state['started_ms'] is None:
            return []
        serial = state['serial']
        packets = self.poll_reverse()
        if self.saved['serial'] != serial or self.pending is not None:return packets
        state = self.saved
        now = self.r.clock()
        cast = state['cast']
        spec = resources()['schedule'][state['next_index']]
        due_ms = state['started_ms'] + state['cycle'] * resources()['local']['cycle_ms'] + spec['offset_ms']
        if cast is not None or now < due_ms / 1000:
            return []
        return self.begin_cast(spec['skill'])

    def poll_reverse(self):
        sample = self.r._sample()
        if sample is None:return []
        point = sample[0]
        state = self.saved
        now = self.r.clock()
        expired = [row['actor'] for row in state['circles'] if now >= row['until_ms'] / 1000]
        if expired:
            def change(draft):
                self.retire_nodes(draft, expired)
                saved = draft.travel['instance']['xuewumei']
                saved['circles'] = [row for row in saved['circles'] if row['actor'] not in expired]
            return self.marker('circle_expired', change)
        cast = state['cast']
        if cast is not None and now >= cast['due_ms'] / 1000:
            skill = cast['skill']
            f = resources()['skills'][str(skill)]['fields']
            from native_all_dungeon_attacks import inside_npc_shape
            geometry = dict(modelType=f['m_eSelectModelType'], height=f['m_nSelectHeight'],
                width=f['m_fSelectWide'], range=f['m_fSelectRange'], angle=f['m_fSelectAngle'],
                distanceOffset=f['m_fSelectDistanceOffset'], directionOffset=f['m_fSelectDirectionOffset'])
            connected = skill == 235819 or inside_npc_shape(geometry, cast['origin'], point, cast['direction'])
            return self.issue_hit(kind='cast', skill_id=skill, position=point, origin=cast['origin'],
                direction=cast['direction'], connected=connected,
                ordinary_skill=skill if connected and skill in (235802, 235803) else 0)
        due = next((row for row in sorted(state['callbacks'], key=lambda row: row['due_ms'])
                    if now >= row['due_ms'] / 1000), None)
        if due is not None:
            skill = due['skill']
            connected = point[3] == due['origin'][3]
            if skill == 235804:
                connected = connected and state['marks'] > 0
            return self.issue_hit(kind='reverse_bind' if skill == 235842 else 'callback',
                skill_id=skill, key=due['key'], position=point, origin=due['origin'],
                direction=due['direction'], connected=connected,
                ordinary_skill=skill if connected and skill in (235804, 235835) else 0)
        for circle in state['circles']:
            if now < circle['next_ms'] / 1000:
                continue
            center = circle['physical']
            local = resources()['local']
            connected = (point[3] == center[3] and abs(point[2] - center[2]) <= local['circle_height']
                         and math.dist(point[:2], center[:2]) <= local['circle_radius'])
            return self.issue_hit(kind='circle', skill_id=235843, key=str(circle['actor']),
                position=point, origin=center, direction=0., connected=connected)
        return []

    def begin_reverse(self, change):
        return self.begin_cast(235819, change)

    def begin_cast(self, skill, change=None):
        sample = self.r._sample()
        if sample is None:return []
        point = sample[0]
        now = self.r.clock()
        origin = self.boss['physical']
        direction = math.atan2(point[1] - origin[1], point[0] - origin[0])
        at_ms = self.at_ms(now)

        def begin(draft):
            if change is not None:change(draft)
            draft.travel['instance']['xuewumei']['cast'] = dict(skill=skill, start_ms=at_ms,
                due_ms=at_ms + round(resources()['skills'][str(skill)]['fields']['m_fCastLength']),
                origin=list(origin), direction=direction)

        def announce():
            self.r.emit('xuewumei_windup_committed', skill=skill, at=now,
                        due_ms=self.saved['cast']['due_ms'], serial=self.saved['serial'])
            return [build_cast_visual_probe(skill, self.boss['actor'], self.r.flow,
                                           routine=0x21, caster_direction=direction)]

        return self.marker('windup', begin, announce)

    def cleanup(self, *, send_leave=True):
        packets = self.p2.cleanup() + self.p3.cleanup()
        for node in self.nodes.values():
            if node['visible']:
                if send_leave:
                    packets.append(build_npc_leave(node['actor']))
                node['visible'] = False
        self.pending = None
        self.read = self.read_signature = None
        self.closed = True
        return packets

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None
