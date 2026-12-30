"""止戈移花宫魏无牙的鼠群、毒素、玉灵净化和傀儡。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import uuid

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_barrier import WALLS
from native_dungeon_barrier_geometry import arenas, region
from native_dungeon_damage import POLICY, quote_npc_attack
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import _npc_ground_path, build_npc_stop, build_npc_walk_speed
from native_dungeon_units import position as npc_position
from native_dungeon_weiwuya_trial import (
    HITS as TRIAL_HITS, LAST_GATE, WeiTrial, resolve as resolve_trial, validate_saved as validate_trial,
)
from native_dungeon_weiwuya_mare import (
    MARE, PuppetMare, resources as mare_resources, validate_saved as validate_mare,
)
from native_dungeon_weiwuya_puppets import (
    GUARDS, PuppetGuard, brood_owner, resources as puppet_resources, validate_saved as validate_puppets,
)
from native_dungeon_weiwuya_rupture import (
    CLONE, PoisonRupture, resources as rupture_resources, validate_saved as validate_rupture,
)
from native_dungeon_zhangjing import auxiliary_node, spawn_packets
from native_dungeon_zhangjing_trail import ground_point, location
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe


MAPS = (202581, 202582)
RATS = frozenset(('big', 'small'))


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/yihua_weiwuya_rat.json').read_bytes())


def current(runtime):
    value = getattr(runtime, 'document_mechanics', None)
    return value if type(value) is WeiWuYa else None


def damage_nodes():
    hits = [resources()['rat_hit'], mare_resources()['sweep']['damage']]
    hits.extend(band['damage'] for band in rupture_resources()['bands'])
    hits.extend(attack['damage'] for options in puppet_resources()['attacks'].values() for attack in options)
    return {str(node['id']): node for node in hits}


def actors(map_id):
    mid = str(map_id)
    return dict(resources()['maps'][mid]['actors'], clone=rupture_resources()['maps'][mid],
                mare=mare_resources()['maps'][mid], **puppet_resources()['maps'][mid]['guards'])


def retire(context, state, keys):
    removed = {state['nodes'].pop(key)['actor'] for key in keys}
    for actor in removed:
        context['hp'].pop(str(actor))
    context['dead'] = [actor for actor in context['dead'] if actor not in removed]


def reset_draft(draft):
    ctx = draft.travel['instance']
    previous = ctx.get('weiwuya')
    if previous is not None:
        retire(ctx, previous, list(previous['nodes']))
    ctx['weiwuya'] = dict(token=uuid.uuid4().hex, round=1 if previous is None else previous['round'] + 1,
        serial=0, phase='fight', cleared=0, wave=None, nodes={}, goal=None,
        mouse=0, mouse_due=0, venom=0, warning_due=0, heavy_due=0, jade_due=0)


def point_from(row):
    return [row['x'], row['y'], row['physical_z'], row['wire_z'], row['layer']]


def captured(node, at):
    physical, wire = npc_position(node, at)
    return [round(physical[0]), round(physical[1]), physical[2], wire[2], physical[3]]


def validate_saved(ctx):
    s = ctx['weiwuya']
    if ctx['map_id'] not in MAPS or type(s) is not dict:
        raise ValueError('魏无牙存档地图或记录不符')
    rule = resources()
    kinds = actors(ctx['map_id'])
    numbers = ('round', 'serial', 'cleared', 'mouse', 'mouse_due', 'venom', 'warning_due', 'heavy_due', 'jade_due')
    if (set(s) - {'rupture', 'mare', 'guards', 'broods', 'dragon_roar', 'trial', 'exposure'}
            != {'token', 'phase', 'wave', 'nodes', 'goal', *numbers}
            or type(s['token']) is not str or len(s['token']) != 32
            or s['phase'] not in ('fight', 'done', 'closed') or type(s['nodes']) is not dict
            or any(type(s[k]) is not int or s[k] < 0 for k in numbers)
            or s['round'] < 1 or s['cleared'] > len(rule['thresholds'])
            or s['mouse'] > rule['rat_limit'] or s['venom'] > rule['venom_limit']
            or s['goal'] is not None and not ground_point(s['goal'])):
        raise ValueError('魏无牙存档阶段、毒层或路径不符')
    wave = s['wave']
    if wave is not None and (s['phase'] != 'fight' or type(wave) is not dict
            or set(wave) != {'phase', 'at_ms', 'mark_ms'}
            or s['cleared'] == len(rule['thresholds'])
            or wave['phase'] not in ('ground', 'warning', 'rats', 'hunt')
            or type(wave['at_ms']) is not int or wave['at_ms'] < 0
            or (wave['mark_ms'] is not None) != (wave['phase'] == 'hunt')
            or wave['mark_ms'] is not None and (type(wave['mark_ms']) is not int or wave['mark_ms'] < wave['at_ms'])):
        raise ValueError('魏无牙召鼠波次不符')
    seen = set()
    for key, spec in s['nodes'].items():
        if (type(spec) is not dict or set(spec) != {'actor', 'kind', 'template', 'ground', 'route', 'ready_ms'}
                or spec['kind'] not in kinds or spec['template'] != kinds[spec['kind']]['id']
                or key.split(':', 1)[0] != spec['kind']
                or s['phase'] == 'fight' and wave is None and spec['kind'] in RATS and brood_owner(key) is None
                or spec['kind'] == 'clone' and key != CLONE
                or spec['kind'] == 'mare' and key != MARE
                or spec['kind'] in GUARDS and key != f'{spec["kind"]}:0'
                or type(spec['actor']) is not int or spec['actor'] in seen
                or str(spec['actor']) not in ctx['hp'] or not ground_point(spec['ground'])
                or type(spec['ready_ms']) is not int or spec['ready_ms'] < 0):
            raise ValueError('魏无牙附属节点身份或地形不符')
        seen.add(spec['actor'])
        route = spec['route']
        if route is not None and (type(route) is not dict or set(route) != {'at_ms', 'point'}
                or spec['kind'] not in RATS or type(route['at_ms']) is not int or route['at_ms'] < 0
                or not ground_point(route['point']) or route['point'][4] != spec['ground'][4]):
            raise ValueError('魏无牙小鼠路径不符')
    if 'exposure' in s:
        dose = s['exposure']
        if (s['phase'] != 'fight' or type(dose) is not dict or set(dose) != {'layers', 'due'}
                or type(dose['layers']) is not int or not 0 <= dose['layers'] < 100
                or type(dose['due']) is not int or dose['due'] < 0):
            raise ValueError('魏无牙接触鼠毒的层数或时间不符')
    validate_trial(s)
    validate_rupture(s)
    validate_mare(s)
    validate_puppets(s, ctx['map_id'])


@dataclass(frozen=True)
class WeiHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = ''
    origin: tuple = ()
    origin_wire: tuple = ()

    @property
    def receipt(self):
        return f'weiwuya:{self.token}:{self.round}:{self.serial}:{self.kind}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.issued is not self or m.saved['token'] != self.token
                or m.saved['round'] != self.round or m.saved['serial'] != self.serial
                or not m.owns(self, self.source, m.saved)):
            raise ValueError('魏无牙来袭场次或单位不符')
        physical, wire = npc_position(self.source, self.at)
        if (tuple(physical) != self.origin or tuple(wire) != self.origin_wire
                or not m.eligible(self.kind, self.source, self.position, self.at, skill=self.skill_id)):
            raise ValueError('魏无牙来袭位置、毒层或冷却已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        if not self.ordinary_skill:
            return super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        self.validate()
        r = self.controller.r
        caster = replace(r._npc(self.source), position=self.origin)
        plan = quote_npc_attack(self.skill_id, caster, defender, policy=POLICY, rng=r.rng,
            catalog_data=r._npc_data(), aggregate_combo=False, incoming=incoming,
            incoming_modifiers=incoming_modifiers, now=self.at)
        plan['document_receipt'] = self.receipt
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('魏无牙来袭缺少同Store回执')
        if self.kind == 'rupture':
            self.controller.rupture.hit_installed_ms = self.controller.ms()


class WeiWuYa:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        self.rule = resources()
        mid = self.r.context['map_id']
        self.mode = self.rule['maps'][str(mid)]
        self.actors = actors(mid)
        if self.boss['row']['template_id'] != self.mode['boss']:
            raise ValueError('魏无牙原模板不符')
        validate_saved(self.r.context)
        self.arena = arenas()[str(mid)][str(WALLS[mid][1][2])]
        self.nodes, self.buffs = {}, {}
        self.ground_queries = {}
        self.pending = self.issued = self.jade = None
        self.wave_installed_ms = self.mark_installed_ms = self.move_installed_ms = 0
        self.trial = WeiTrial(self)
        self.rupture = PoisonRupture(self)
        self.mare = PuppetMare(self)
        self.puppets = PuppetGuard(self)
        self.closed = False
        self.history = []

    @property
    def saved(self):
        return self.r.context['weiwuya']

    def ms(self, at=None):
        return round((self.r.clock() if at is None else at) * 1000)

    def active(self):
        return (not self.closed and self.r.document_mechanics is self and self.r.boss is self.boss
                and self.r.active() and self.saved['phase'] == 'fight' and self.boss['hp'][0] > 0
                and self.r.store.state.powers[0][0] > 0)

    def floor(self, hp, maximum, state):
        cleared = state['cleared']
        if cleared == len(self.rule['thresholds']):
            if 'trial' in state and state['trial']['phase'] == 'done':
                return 0
            percent = LAST_GATE
        else:
            percent = self.rule['thresholds'][cleared]
        return min(hp, max(1, maximum * percent // 100))

    def project(self, npc):
        if (npc.actor_id != self.boss['actor'] and npc.actor_id not in self.nodes
                or 'weiwuya_poison' in npc.adapter_notes):
            return npc
        from native_career_action_read import now
        s = self.saved
        layers = s['mouse'] if self.ms(now(self.r)) < s['mouse_due'] else 0
        factor = layers * self.rule['rat_percent_per_stack'] / 100
        floor = self.floor(npc.hp, npc.max_hp, s) if npc.actor_id == self.boss['actor'] else npc.hp_floor
        return replace(npc, hp_floor=floor, hp_damage_multiplier=npc.hp_damage_multiplier * (1 - factor),
            outgoing_hp_multiplier=npc.outgoing_hp_multiplier * (1 + factor),
            adapter_notes=(*npc.adapter_notes, 'weiwuya_poison'))

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def prepare_stage(self, draft, *, resetting=False):
        if resetting or draft.travel['instance'] is None:
            return
        ctx = draft.travel['instance']
        validate_saved(ctx)
        s = ctx['weiwuya']
        if self.pending is not None or s['phase'] != 'fight':
            return
        hp, maximum = ctx['hp'][str(self.boss['actor'])]
        if hp <= 0 or draft.powers[0][0] <= 0:
            retire(ctx, s, list(s['nodes']))
            s.pop('exposure', None)
            s.pop('trial', None)
            s.pop('rupture', None)
            s.pop('mare', None)
            s.pop('guards', None)
            s.pop('broods', None)
            s.pop('dragon_roar', None)
            s.update(phase='done' if hp <= 0 else 'closed', wave=None, goal=None, mouse=0,
                     mouse_due=0, venom=0, warning_due=0, heavy_due=0, jade_due=0)
        elif s['wave'] is None and s['cleared'] < len(self.rule['thresholds']) and self.floor(hp, maximum, s) == hp:
            s['wave'] = dict(phase='ground', at_ms=self.ms(), mark_ms=None)

    def store_committed(self):
        # 职业尾段仍需已绑定的小鼠，节点留到该次动作或轮询结束再同步。
        return None

    def marker(self, kind, change, install=None):
        draft = copy.deepcopy(self.r.store.state)
        ctx = draft.travel['instance']
        state = ctx['weiwuya']
        receipt = f'weiwuya:{state["token"]}:{state["round"]}:{state["serial"]}:marker:{kind}'
        change(ctx, state)
        state['serial'] += 1
        ctx['casts'] = (ctx['casts'] + [receipt])[-256:]
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.r.emit('weiwuya_marker_committed', marker_kind=kind, receipt=receipt)
            return [] if install is None else install()
        return self.seal(draft, finish, kind)

    def seal(self, draft, finish, kind, *, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('魏无牙已有待提交草稿')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=plan, flow=self.r.flow, rng=self.r.rng.getstate())
        return self.retry()

    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft, finish, hit.kind, hit=hit, plan=plan)

    def retry(self):
        job = self.pending
        if self.r.store.state is not job['before'] or vars(job['draft']) != job['content']:
            raise ValueError('魏无牙待写草稿或原Store已变化')
        hit = job['hit']
        if hit is not None:
            hit.validate()
        old_flow, old_rng = self.r.flow, self.r.rng.getstate()
        self.r.flow = job['flow']
        self.r.rng.setstate(job['rng'])
        try:
            packets = job['finish']()
        except Exception:
            if self.r.store.state is job['before']:
                self.r.flow = old_flow
                self.r.rng.setstate(old_rng)
            raise
        if self.r.store.state is not job['draft']:
            raise ValueError('魏无牙未安装原待写草稿')
        self.pending = self.issued = None
        if hit is not None:
            self.history.append(dict(kind=hit.kind, source=hit.source_actor, receipt=hit.receipt,
                damage=job['plan']['damage'], at=hit.at, after_hp=job['plan']['new_hp']))
        return packets if self.closed else packets + self.refresh()

    def layout(self):
        wave = self.saved['cleared']
        p = self.mode['points']
        if not any(s['kind'] == 'jade' for s in self.saved['nodes'].values()):
            yield from ((f'jade:{i}', point) for i, point in enumerate(p['jade']))
        yield 'big:0', p['big'][wave * 2]
        count = self.rule['small_count']
        for i in range(count):
            yield f'small:{i}', p['small'][((i * len(p['small']) // count) + wave) % len(p['small'])]

    def ground(self, kind, points, seed):
        job = self.ground_queries.get(kind)
        if job is None:
            from npc_terrain import HEIGHT_QUERY_SECONDS
            start = self.r.terrain.clock()
            ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'], points, seed)
            if ticket is not None:
                self.ground_queries[kind] = (ticket, start + HEIGHT_QUERY_SECONDS)
            return None
        ticket, deadline = job
        answer = self.r.terrain.take(ticket)
        if answer is None:
            if self.r.terrain.clock() >= deadline:
                self.cancel_ground(kind)
            return None
        del self.ground_queries[kind]
        if answer.get('timeout') or not all(p['ok'] and 0 <= p['wire_z'] < 2**24 for p in answer['points']):
            return None
        return {row['key']: point_from(row) for row in answer['points']}

    def cancel_ground(self, kind=None):
        keys = tuple(self.ground_queries) if kind is None else (kind,)
        for key in keys:
            job = self.ground_queries.pop(key, None)
            if job is not None:
                self.r.terrain.cancel_height(job[0])

    def stage_node(self, ctx, state, key, ground):
        kind = key.split(':', 1)[0]
        identity = f'{self.r.instance}:{state["token"]}:{state["round"]}:{state["cleared"]}:{key}'
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
        row = self.actors[kind]
        state['nodes'][key] = dict(kind=kind, actor=actor, template=row['id'], ground=ground, route=None, ready_ms=0)
        hp = int(row['attributes']['nMAX_HP'])
        ctx['hp'][str(actor)] = [hp, hp]

    def warning(self, at):
        layer = self.boss['physical'][3]
        points = [dict(key=key, x=p[0], y=p[1], layer=layer) for key, p in self.layout()]
        result = self.ground('wave', points, round(self.boss['wire'][2]))
        if result is None:
            return []
        def change(ctx, state):
            for key, gp in result.items():
                self.stage_node(ctx, state, key, gp)
            state['wave'].update(phase='warning', at_ms=self.ms(at))
        def install():
            self.wave_installed_ms = self.ms()
            self.r.flow = (self.r.flow + 1) & 65535
            return [build_cast_visual_probe(self.rule['skills']['open'], self.boss['actor'], self.r.flow, routine=0x101),
                    *self.r._notice('魏无牙唤起鼠群，远离追来的老鼠。玉灵幻象可净化绝情毒素。')]
        return self.marker('wei_swarm_warning', change, install)

    def mark(self, at):
        def change(ctx, state):
            state['wave'].update(phase='hunt', mark_ms=self.ms(at))
        def install():
            self.mark_installed_ms = self.ms()
            self.r.flow = (self.r.flow + 1) & 65535
            return [build_cast_visual_probe(self.rule['skills']['mark'], self.boss['actor'], self.r.flow,
                                          routine=0x101, target=self.r.mall.actor)]
        return self.marker('wei_swarm_mark', change, install)

    def marked_until(self, wave):
        if wave is None or wave['phase'] != 'hunt':
            return 0
        return max(wave['mark_ms'], self.mark_installed_ms) + self.rule['mark_ms']

    def rat_until(self, key):
        owner = brood_owner(key)
        if owner is not None:
            return self.puppets.brood_until(owner)
        return self.marked_until(self.saved['wave'])

    def finish_wave(self):
        def change(ctx, state):
            retire(ctx, state, [k for k, n in state['nodes'].items()
                                if n['kind'] in RATS and brood_owner(k) is None])
            state.update(cleared=state['cleared'] + 1, wave=None, goal=None)
        def install():
            self.cancel_ground('chase')
            return self.r._notice('这波鼠群已散去。')
        return self.marker('wei_swarm_finished', change, install)

    def movement(self, point, wire, at, rats):
        want = self.saved['goal']
        if 'chase' not in self.ground_queries and want is not None and math.dist(point[:2], want[:2]) < self.rule['retarget_cm']:
            return []
        destination = dict(key='wei-rat-target', x=round(point[0]), y=round(point[1]), layer=point[3])
        if region(self.arena, (destination['x'], destination['y']), 0) is None:
            return []
        result = self.ground('chase', [destination], round(wire[2]))
        if result is None:
            return []
        goal = result['wei-rat-target']
        def change(ctx, state):
            state['goal'] = goal
            for k, node in rats:
                start = captured(node, at)
                state['nodes'][k].update(ground=start, route=dict(point=goal, at_ms=self.ms(at)))
        def install():
            self.move_installed_ms = self.ms()
            return []
        return self.marker('wei_rat_chase', change, install)

    def stop(self, node):
        physical, wire = npc_position(node, self.r.clock())
        node.update(physical=tuple(physical), wire=tuple(wire), step=None)
        return build_npc_stop(node['actor'], node['wire'], node['owned_facing_radians'])

    def project_route(self, node, spec):
        physical, wire = location(spec['ground'])
        endpoint, end_wire = location(spec['route']['point'])
        distance = math.dist(physical[:3], endpoint[:3])
        node.update(physical=physical, wire=wire)
        if not distance:
            return self.stop(node)
        begin = max(spec['route']['at_ms'], self.move_installed_ms) / 1000
        speed = self.rule['rat_speed_cm_s']
        end = begin + distance / speed
        direction = math.atan2(endpoint[1] - physical[1], endpoint[0] - physical[0])
        node.update(step=dict(begin=begin, end_at=end, path=(physical, endpoint), wires=(wire, end_wire),
                             lengths=[distance]), walk_speed=speed, owned_facing_radians=direction)
        if self.r.clock() >= end:
            return self.stop(node)
        _, active_wire = npc_position(node, self.r.clock())
        return _npc_ground_path(node['actor'], (active_wire, end_wire), direction, speed=speed)

    def remove_nodes(self, kept, *, send_leave=True):
        packets = []
        for actor in tuple(self.nodes):
            if actor in kept:
                continue
            node = self.nodes.pop(actor)
            if self.r.dungeon_units.pop(actor) is not node:
                raise ValueError('魏无牙实体退场身份不符')
            if node['visible'] and send_leave:
                packets.append(build_npc_leave(actor))
            node['visible'] = False
        return packets

    def refresh(self):
        s = self.saved
        wave = s['wave']
        live = {spec['actor']: (key, spec) for key, spec in s['nodes'].items()
                if s['phase'] == 'fight' and self.r.context['hp'][str(spec['actor'])][0] > 0
                and (spec['kind'] != 'small' or brood_owner(key) is not None or wave['phase'] in ('rats', 'hunt'))}
        packets = self.remove_nodes(live)
        for actor, (key, spec) in live.items():
            node = self.nodes.get(actor)
            hp = tuple(self.r.context['hp'][str(actor)])
            route = spec['route']
            if node is None:
                if actor in self.r.dungeon_units:
                    raise ValueError('魏无牙附属身份已被占用')
                physical, wire = location(spec['ground'])
                kind = spec['kind']
                attrs = self.actors[kind]['attributes']
                node = auxiliary_node(dict(key=key, actor=actor, kind=spec['kind'], template=spec['template'],
                                           position=physical, wire=wire), attrs, hp, self.r.clock())
                node['row']['boss_id'] = 2
                node.update(kind=kind, enemy=kind != 'jade', visible=True, route=route)
                motion = self.project_route(node, spec) if route is not None else None
                node['physical'], node['wire'] = npc_position(node, self.r.clock())
                self.nodes[actor] = self.r.dungeon_units[actor] = node
                packets.extend(spawn_packets(node))
                if kind == 'clone':
                    buff = self.rupture.rule['clone_buff']
                elif kind == 'mare' or kind in GUARDS:
                    buff = self.actors[kind]['birth_marker']
                else:
                    buff = self.rule['buffs']['jade' if kind == 'jade' else 'rat_marker']
                packets.append(build_buff_add(actor, buff, actor, buff, 0, run_forever=True))
                if motion is not None:
                    packets.extend([build_npc_walk_speed(actor, self.rule['rat_speed_cm_s']), motion])
            else:
                node['hp'] = hp
                if route != node['route']:
                    node['route'] = route
                    packets.append(self.project_route(node, spec))
        return packets + self.trial.sync() + self.refresh_buffs() + self.rupture.buff_packets() + self.mare.buff_packets()

    def refresh_buffs(self):
        s, now = self.saved, self.ms()
        desired = {}
        if s['phase'] == 'fight':
            b = self.rule['buffs']
            mark = self.marked_until(s['wave'])
            if mark > now:
                desired[b['mark']] = (self.boss['actor'], 1, mark)
            if s['mouse'] and s['mouse_due'] > now:
                desired[b['rat']] = (self.r.mall.actor, s['mouse'], s['mouse_due'])
            if s['venom']:
                desired[b['venom']] = (self.r.mall.actor, s['venom'], 0)
            if s['warning_due'] > now:
                desired[b['warning']] = (self.r.mall.actor, 1, s['warning_due'])
            if self.jade in self.nodes:
                desired[b['purify']] = (self.jade, 1, 0)
            roar = s.get('dragon_roar')
            if roar is not None and now < roar['end_ms']:
                buff = self.puppets.attacks[20260519]['status']['buff']
                desired[buff] = (roar['source'], 1, roar['end_ms'])
        packets = []
        for buff, existing in self.buffs.items():
            if desired.get(buff) != existing:
                packets.append(build_buff_remove(self.r.mall.actor, buff, buff))
        for buff, (source, stacks, until) in desired.items():
            if self.buffs.get(buff) != desired[buff]:
                packets.append(build_buff_add(self.r.mall.actor, buff, source, buff,
                    max(0, until - now), layers=stacks, run_forever=not until))
        self.buffs = desired
        return packets

    def cleanup(self, *, send_leave=True):
        self.cancel_ground()
        self.pending = self.issued = None
        self.closed = True
        packets = self.trial.clear() + self.rupture.clear_buff() + self.mare.clear_buffs()
        packets.extend(self.remove_nodes({}, send_leave=send_leave))
        packets.extend(build_buff_remove(self.r.mall.actor, buff, buff) for buff in self.buffs)
        self.buffs.clear()
        return packets

    def near_jade(self, node, point):
        p = node['physical']
        return (p[3] == point[3] and abs(p[2] - point[2]) <= self.rule['jade_height_cm']
                and math.dist(p[:2], point[:2]) <= self.rule['jade_radius_cm'])

    def owns(self, hit, node, state):
        if hit.kind == 'heavy' or hit.kind in TRIAL_HITS:
            return node is self.boss
        if node is None or self.nodes.get(node['actor']) is not node:
            return False
        s = state['nodes'].get(node['key'])
        allowed = {'rat': RATS, 'jade': ('jade',), 'rupture': ('clone',),
                   'mare_sweep': ('mare',), 'puppet_attack': GUARDS}[hit.kind]
        return s is not None and s['actor'] == node['actor'] and s['kind'] in allowed

    def eligible(self, kind, node, point, at, *, skill=None):
        s, now = self.saved, self.ms(at)
        if kind in TRIAL_HITS:
            return self.trial.eligible(kind, point, at)
        if kind == 'heavy':
            return s['venom'] == self.rule['venom_limit'] and now >= s['heavy_due']
        if kind == 'jade':
            return self.near_jade(node, point) and now >= s['jade_due']
        if kind == 'rupture':
            return self.rupture.eligible(node, point, at)
        if kind == 'mare_sweep':
            return self.mare.eligible(node, point, at)
        if kind == 'puppet_attack':
            return self.puppets.eligible(node, point, at, skill)
        return (now < self.rat_until(node['key']) and now >= s['nodes'][node['key']]['ready_ms']
                and self.touching(node, point, at))

    def touching(self, node, point, at):
        origin, _ = npc_position(node, at)
        return (origin[3] == point[3] and math.dist(origin[:3], point[:3])
                <= self.rule['rat_hit']['selection']['distanceMax'])

    def exposure(self, count, now):
        # 手册按鼠群接触计层，原57512和57538仍按撕咬及各自上限结算。
        s = self.saved
        before = s['exposure']['layers'] if 'exposure' in s else 0
        layers = before + count
        if layers >= 100:
            from native_dungeon_failure import prepare, commit
            receipt = f'weiwuya:{s["token"]}:{s["round"]}:{s["serial"]}:fatal_poison'
            proposal = prepare(self.r, self, receipt, '接触鼠毒达到100层', stage=self.prepare_stage)
            return self.seal(proposal['draft'], lambda: commit(proposal), 'wei_fatal_poison')
        def change(ctx, state):
            state['exposure'] = dict(layers=layers, due=now + self.rule['periodic_ms'])
        def install():
            if before == 0 or layers // 20 > before // 20:
                return self.r._notice(f'接触鼠毒 {layers}/100，满层即死，靠近玉灵解毒。')
            return []
        return self.marker('wei_mouse_contact', change, install)

    def hit(self, kind, node, point, at, *, skill=None):
        s = self.saved
        origin, wire = npc_position(node, at)
        sid = self.rule['rat_hit']['id']
        damage = 0
        if kind == 'rupture':
            sid = self.rupture.band()['damage']['id']
        elif kind == 'mare_sweep':
            sid = self.mare.rule['sweep']['damage']['id']
        elif kind == 'puppet_attack':
            sid = skill
        elif kind in TRIAL_HITS:
            damage = self.r.store.state.powers[0][1] * self.trial.percent(kind, point, at) // 100
        elif kind != 'rat':
            percent = self.rule['jade_damage_percent' if kind == 'jade' else 'venom_damage_percent']
            damage = max(1, self.r.store.state.powers[0][1] * percent // 100)
        hit = WeiHit(self, s['serial'], (node['actor'],), tuple(point), damage, skill_id=sid, source_actor=node['actor'],
            ordinary_skill=sid if kind in ('rat', 'rupture', 'mare_sweep', 'puppet_attack') else 0,
            kind=kind, at=at, token=s['token'], round=s['round'],
            origin=tuple(origin), origin_wire=tuple(wire),
            environment_note=('缠骨锁、瘴毒墙和炸弹鼠按单人规则结算。' if kind in TRIAL_HITS
                              else '玉灵净化或满层绝情毒素沿本地周期结算。'))
        self.issued = hit
        return self.r._attack(point, environment=hit)

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        s, now = draft.travel['instance']['weiwuya'], self.ms(hit.at)
        if hit.kind == 'rat':
            s['nodes'][hit.source['key']]['ready_ms'] = now + self.rule['rat_hit']['cooldown']['length_ms']
            if plan['hits'][0]['hit']:
                active = s['mouse'] if now < s['mouse_due'] else 0
                s['mouse'] = min(self.rule['rat_limit'], active + 1)
                s['mouse_due'] = now + self.rule['rat_poison_ms']
                venom = min(self.rule['venom_limit'], s['venom'] + self.rule['contact_venom'])
                if s['venom'] < self.rule['venom_limit'] == venom:
                    s['heavy_due'] = now + self.rule['periodic_ms']
                s['venom'] = venom
                if venom >= self.rule['venom_warning'] and now >= s['warning_due']:
                    s['warning_due'] = now + self.rule['venom_warning_ms']
        elif hit.kind in TRIAL_HITS:
            resolve_trial(s['trial'], hit.kind, hit.position, now)
        elif hit.kind == 'jade':
            s['jade_due'] = now + self.rule['periodic_ms']
            s['venom'] = max(0, s['venom'] - self.rule['jade_purify'])
            if 'exposure' in s:
                dose = s['exposure']
                dose['layers'] = max(0, dose['layers'] - self.rule['jade_purify'])
        elif hit.kind == 'rupture':
            s['rupture']['ready_ms'] = now + self.rupture.rule['interval_ms']
        elif hit.kind == 'mare_sweep':
            s['mare']['stage'] = 'spent'
        elif hit.kind == 'puppet_attack':
            self.puppets.prepare_hit(s, hit, plan['hits'][0]['hit'], now)
        else:
            s['heavy_due'] = now + self.rule['periodic_ms']
        s['serial'] += 1
        self.prepare_stage(draft)
        return None

    def poll(self):
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        sample = self.r._sample()
        if (sample is None or sample[0][3] != self.boss['spawn_physical'][3]
                or region(self.arena, sample[0], 0) is None):
            self.jade = None
            return self.refresh_buffs() + self.rupture.buff_packets() + self.mare.buff_packets()
        point, wire = sample
        at = self.r.clock()
        now = self.ms(at)
        s = self.saved
        if s['mouse'] and now >= s['mouse_due']:
            return self.marker('wei_mouse_expired', lambda ctx, state: state.update(mouse=0))
        if (s['wave'] is None and s['cleared'] < len(self.rule['thresholds'])
                and self.floor(*self.boss['hp'], s) == self.boss['hp'][0]):
            return self.marker('wei_wave_ready', lambda ctx, state: None)
        wave = s['wave']
        if wave is not None:
            stage = wave['phase']
            if stage == 'ground':
                return self.warning(at)
            age = now - max(wave['at_ms'], self.wave_installed_ms)
            if stage == 'warning' and age >= self.rule['small_delay_ms']:
                return self.marker('wei_small_arrive', lambda ctx, state: state['wave'].update(phase='rats'))
            if stage == 'rats' and age >= self.rule['mark_delay_ms']:
                return self.mark(at)
            if stage == 'hunt' and (now >= self.marked_until(wave) or not any(
                    n['kind'] in RATS and brood_owner(k) is None and self.r.context['hp'][str(n['actor'])][0] > 0
                    for k, n in s['nodes'].items())):
                return self.finish_wave()
        packets = self.refresh()
        jade = next((node for node in self.nodes.values() if node['kind'] == 'jade' and self.near_jade(node, point)), None)
        self.jade = None if jade is None else jade['actor']
        packets.extend(self.refresh_buffs())
        trial_packets = self.trial.poll(point, wire, at)
        if trial_packets or self.saved is not s:
            return packets + trial_packets
        if jade is not None and self.eligible('jade', jade, point, at):
            return packets + self.hit('jade', jade, point, at)
        if self.eligible('heavy', self.boss, point, at):
            return packets + self.hit('heavy', self.boss, point, at)
        rupture_packets = self.rupture.poll(point, at)
        if rupture_packets:
            return packets + rupture_packets
        mare_packets = self.mare.poll(point, at)
        if mare_packets:
            return packets + mare_packets
        guard_packets = self.puppets.poll(point, at)
        if guard_packets:
            return packets + guard_packets
        rats = [(node['key'], node) for node in self.nodes.values()
                if node['kind'] in RATS and node['hp'][0] > 0 and self.rat_until(node['key']) > now]
        if not rats:
            return packets
        if 'exposure' not in s or now >= s['exposure']['due']:
            count = sum(self.touching(node, point, at) for _, node in rats)
            if count:
                return packets + self.exposure(count, now)
        for _, node in rats:
            if self.eligible('rat', node, point, at):
                return packets + self.hit('rat', node, point, at)
        return packets + self.movement(point, wire, at, rats)

    def snapshot(self):
        if not self.active():
            return None
        s = self.saved
        layers = s['exposure']['layers'] if 'exposure' in s else 0
        text = (f'接触鼠毒 {layers}/100，满层即死。撕咬减益 {s["mouse"]}/30，绝情毒素 {s["venom"]}/100。'
                '避开追来的老鼠，靠近玉灵解毒后离开。')
        rupture = self.rupture.snapshot()
        if rupture is not None:
            text += f' 仿制体毒区正在扩张，当前半径 {rupture["radius_cm"] / 100:g} 米。'
        mare = self.mare.snapshot()
        if mare is not None and mare['sweep_ms'] is not None:
            text += f' 马傀儡正在准备横扫，远离它 {mare["radius_cm"] / 100:g} 米。'
        geometry = self.trial.geometry()
        if geometry:
            text = geometry['guidance'] + ' ' + text
        return dict(kind='yihua_weiwuya_rat', title='无牙门主', text=text, geometry=geometry,
                    wave=s['wave'], mouse=s['mouse'], exposure=layers, venom=s['venom'],
                    rupture=rupture, mare=mare, operations=[])
