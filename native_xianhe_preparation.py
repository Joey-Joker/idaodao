"""仙鹤村前置流程。原模板/技能字段，LOCAL波次、交互和花保护调度。"""
import copy
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import random

from native_dungeon_damage import DamageRejected, POLICY, npc_from_node, quote_npc_attack
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_unit_powers, build_unit_dead, _npc_ground_path
from native_dungeon_units import position as unit_position, prepare_death
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    path = Path(__file__).resolve().parent / 'static/dungeons/juezhi_xianhe_preparation.json'
    value = json.loads(path.read_bytes())
    if value['schema'] != 'offline-xianhe-preparation-v1':
        raise ValueError('仙鹤村前置资料版本不符')
    return value


def damage_nodes():
    result = {}
    for skill in (236263, 235722, 235723):
        row = resources()['skills'][str(skill)]
        f = row['fields']
        result[str(skill)] = dict(id=skill,
            fields={key: f[key] for key in ('m_eLifeDamageType', 'm_nLifeDamageValue',
                'm_fLifeDamageFactor', 'm_fLifeDamageParam', 'm_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']),
            cost_mp=f['m_nCostMP'], behavior_id=f['m_nBehaviorID'],
            has_logic=False, functions={}, fixed_categories=[f['m_nCategory'+str(i)] for i in range(1, 5)],
            source='saved complete SkillLogical row', original_row_sha256=row['sha256'])
    # 235722的CastSkill(235723)由持久trap.phase分两次提交，报价只处理当前直接伤害行。
    return result


def validate_saved(value, context):
    fields = {'mode', 'flower', 'picked_ms', 'deadline_ms', 'carrying', 'delivered',
              'wave', 'wave_done', 'next_wave_ms', 'actors', 'wave_actors', 'traps', 'trap_after_ms', 'serial'}
    if type(value) is not dict or set(value) != fields:
        raise ValueError('仙鹤村前置存档字段不符')
    if value['mode'] not in ('waiting', 'waves', 'boss', 'closed'):
        raise ValueError('仙鹤村前置阶段不符')
    if value['flower'] not in ('standing', 'picked', 'delivered', 'withered'):
        raise ValueError('仙鹤村琉璃花阶段不符')
    for key in ('wave', 'wave_done', 'serial', 'trap_after_ms'):
        if type(value[key]) is not int or value[key] < 0:
            raise ValueError('仙鹤村前置计数不符')
    if not 0 <= value['wave_done'] <= value['wave'] <= 3 or len(value['traps']) > 3:
        raise ValueError('仙鹤村三波/三陷阱计数越界')
    if type(value['carrying']) is not bool or type(value['delivered']) is not bool:
        raise ValueError('仙鹤村搬运凭据不符')
    if value['carrying'] and value['flower'] != 'picked':
        raise ValueError('仙鹤村搬运缺少未凋谢花')
    if value['delivered'] != (value['flower'] == 'delivered'):
        raise ValueError('仙鹤村交付凭据不一致')
    start, end = value['picked_ms'], value['deadline_ms']
    if start is None:
        if end is not None or value['flower'] != 'standing':
            raise ValueError('仙鹤村采花起点不符')
    elif (type(start) is not int or start <= 0 or type(end) is not int
          or end - start != 90000):
        raise ValueError('仙鹤村搬花期限不符')
    if value['next_wave_ms'] is not None and (type(value['next_wave_ms']) is not int or value['next_wave_ms'] <= 0):
        raise ValueError('仙鹤村波次时刻不符')
    actors = value['actors']
    if (type(actors) is not list or len(actors) != len(set(actors))
            or any(type(a) is not int or a <= 0 or str(a) not in context['hp'] for a in actors)
            or any(a not in actors for a in value['wave_actors'])):
        raise ValueError('仙鹤村附属单位缺少本人Store血池')
    for trap in value['traps']:
        if (set(trap) != {'actor', 'phase', 'due_ms'} or trap['actor'] not in actors
                or type(trap['phase']) is not int or trap['phase'] not in (0, 1, 2)
                or type(trap['due_ms']) is not int or trap['due_ms'] < 0):
            raise ValueError('仙鹤村陷阱阶段不符')
    if value['mode'] == 'boss' and (value['wave_done'] != 3 or value['flower'] not in ('delivered', 'withered')):
        raise ValueError('仙鹤村首领缺少三波完成及搬花结果')


@dataclass(frozen=True)
class WaveHit(HazardHit):
    def validate(self):
        flow = self.controller.preparation
        if (flow.hit is not self or not flow.active() or self.source is None
                or self.source['hp'][0] <= 0 or self.source_actor not in flow.saved['wave_actors']):
            raise ValueError('仙鹤村来袭不属于当前原村民')

    @property
    def receipt(self):
        return f'xianhe-wave:{self.controller.token}:{self.source_actor}:{self.serial}'

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        plan = quote_npc_attack(236263, r._npc(self.source), defender, policy=POLICY,
            rng=r.rng, catalog_data=r._npc_data(), aggregate_combo=False,
            incoming=incoming, incoming_modifiers=incoming_modifiers)
        protected = self.controller.preparation.protected(defender.position)
        plan.update(document_receipt=self.receipt, flower_protected=protected,
                    local_schedule=True, original_server_formula=False)
        if protected:
            # LOCAL保护门禁只适用于本层波次来袭。原攻防与技能倍率保留在原报价记录中。
            plan['unprotected_damage'] = plan['damage']
            plan.update(damage=0, incoming_damage=0, dingli_damage=0, killed=False, dingli_broken=False,
                        new_hp=plan['expected_hp'], new_dingli=plan['expected_dingli'])
            for hit in plan['hits']:
                hit.update(damage=0, incoming_damage=0, dingli_damage=0,
                           new_hp=defender.hp, new_dingli=defender.dingli)
            plan['feedback'] = dict(event37=[(defender.actor_id, 0, defender.hp, 0)],
                power_sync=dict(actor=defender.actor_id, powers={0: plan['new_hp'], 3: plan['new_dingli']}),
                unit_dead_actor=None)
        return plan

    def committed(self):
        flow = self.controller.preparation
        if self.receipt not in flow.r.context['casts']:
            raise ValueError('仙鹤村来袭缺少同Store凭据')
        flow.r.emit('xianhe_wave_hit', receipt=self.receipt, actor=self.source_actor,
                    flower_protected=flow.protected(self.position))
        flow.hit = None
        flow.attack_serial += 1
        flow.next_attack = flow.r.clock() + 2.


@dataclass(frozen=True)
class TrapStrike:
    flow: object
    source: object
    target: object
    skill: int
    caster: object
    defender: object
    before: object


def validate_trap_quote(capability, skill, caster, target, incoming):
    p = capability
    f = p.flow
    if (type(p) is not TrapStrike or f.strike is not p or incoming
            or not f.active() or f.r.store.state is not p.before
            or skill != p.skill or caster != p.caster or target != p.defender
            or f.nodes.get(p.source['actor']) is not p.source
            or p.source['row']['template_id'] != 20252260
            or not any(t['actor'] == p.source['actor'] and t['phase'] < 2 for t in f.saved['traps'])
            or caster.kind != 'npc' or caster.enemy or target.kind != 'npc' or not target.enemy):
        raise ValueError('仙鹤村陷阱报价需要原场实际友方源及敌方血池')
    from native_dungeon_units import target as find_target
    if (find_target(f.r, p.target['actor']) is not p.target
            or npc_from_node(p.target, position=unit_position(p.target, f.r.clock())[0], now=f.r.clock()) != target):
        raise ValueError('仙鹤村陷阱实际目标已变化')
    return 'outgoing'


class Preparation:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r
        self.nodes = {}
        self.points = {}
        self.ground = None
        self.moving = None
        self.pending = None
        self.command = None
        self.hit = None
        self.strike = None
        self.retry_at = 0.
        self.attack_serial = 0
        self.next_attack = 0.
        self.closed = False
        self.boss = mechanic.boss
        self.boss['visible'] = False

    @property
    def saved(self):
        saved = self.m.saved
        return None if saved is None else saved.get('preparation')

    def active(self):
        return (not self.closed and self.m.active() and self.r.store.state.powers[0][0] > 0
                and self.m.saved is not None and self.m.saved['mode'] not in ('failed', 'aborted', 'won'))

    def due(self):
        s = self.saved
        if s is None or s['flower'] != 'picked':
            return False
        return round(self.r.clock() * 1e9) >= round((s['deadline_ms'] / 1000 - self.m.wall_origin) * 1e9)

    def urgent(self):
        return self.pending is not None or self.hit is not None or self.due()

    def held(self):
        return self.saved is None or self.saved['mode'] != 'boss' or self.pending is not None

    def reject_cast(self, actor):
        return (self.pending is not None or self.saved is None or self.saved['carrying']
                or self.saved['mode'] == 'closed'
                or actor == self.boss['actor'] and self.saved['mode'] != 'boss'
                or actor in self.nodes and not self.nodes[actor]['enemy'])

    def protected(self, position):
        s = self.saved
        return (s is not None and s['flower'] != 'withered' and not self.due()
                and self.distance(position, self.m.node['physical']) <= resources()['local']['protection_radius'])

    @staticmethod
    def distance(a, b):
        return math.dist(a[:3], b[:3]) if a[3] == b[3] else math.inf

    def actor(self, key):
        digest = hashlib.sha256(f'xianhe:{self.m.token}:{key}'.encode()).digest()
        return (2 << 48) | int.from_bytes(digest[:6], 'big')

    def make_node(self, template, key, point, *, enemy=False):
        attrs = resources()['npcs'][str(template)]['attributes']
        wire = (round(point['x']), round(point['y']), round(point['wire_z']), self.boss['wire'][3])
        physical = (*wire[:2], point['physical_z'], wire[3])
        actor = self.actor(key)
        hp = (int(attrs['nMAX_HP']),) * 2
        dp = (int(attrs['nMAX_DINGLI']),) * 2
        row = dict(template_id=template, boss_id=5, name=attrs.get('szName', '搬运碎片'),
                   level=int(attrs['nLevel']), max_hp=hp[1], skills=[236263] if enemy else [],
                   position=dict(x=wire[0], y=wire[1], z=wire[2], layer=wire[3]),
                   original_definition=dict(attributes=attrs), enemy=enemy)
        return dict(row=row, actor=actor, hp=hp, dingli=dp, physical=physical, wire=wire,
            spawn_physical=physical, spawn_wire=wire, enemy=enemy, visible=True, service=False,
            target_is_boss=False, step=None, aggro=enemy, next_attack=0, last_move=0,
            phase=0, skill_index=0, skill_ready={}, owned_facing_radians=0., owned_facing_verified=True,
            owned_facing_origin='LOCAL schedule at original DesignerStats placement')

    @staticmethod
    def spawn_packets(node):
        a, w, row = node['row']['original_definition']['attributes'], node['wire'], node['row']
        return [build_npc_spawn(NpcSpawn(node['actor'], row['template_id'], *w[:3], layer=w[3],
                    name=row['name'], level=row['level'], hp=node['hp'], camp=int(a['dwGang']), nature=int(a['dwAttitude']))),
                build_unit_powers(node['actor'], hp=node['hp'], dingli=node['dingli'])]

    def stage_boundary(self, draft):
        context = draft.travel['instance']
        saved = context['xianhe'].get('preparation')
        if saved is None:
            return
        if draft.powers[0][0] < self.r.store.state.powers[0][0]:
            saved['carrying'] = False
        if context['xianhe']['mode'] in ('failed', 'aborted', 'won'):
            saved.update(mode='closed', carrying=False)

    def propose(self, draft, event, *, nodes=(), hide=(), hits=(), command=None, rng_after=None, visual=()):
        if self.pending is not None:
            raise ValueError('仙鹤村前置已有同Store提案')
        self.m.stage_boundary(draft)
        s = draft.travel['instance']['xianhe']['preparation']
        s['serial'] += 1
        receipt = f'xianhe-preparation:{self.m.token}:{s["serial"]}:{event}'
        context = draft.travel['instance']
        context['casts'] = (context['casts'] + [receipt])[-256:]
        self.pending = dict(before=self.r.store.state, draft=draft, sealed=copy.deepcopy(draft),
            event=event, receipt=receipt, nodes=tuple(nodes), hide=tuple(hide), hits=tuple(hits),
            command=command, rng_after=rng_after, visual=tuple(visual))
        return self.commit()

    def commit(self):
        p = self.pending
        if self.r.store.state is not p['before'] or p['draft'] != p['sealed']:
            raise ValueError('仙鹤村前置失败提案或原Store已变化')
        self.r._commit(p['draft'])
        packets = list(p['visual'])
        for node in p['nodes']:
            self.nodes[node['actor']] = node
            self.r.dungeon_units[node['actor']] = node
            packets.extend(self.spawn_packets(node))
        for actor in p['hide']:
            node = self.nodes[actor]
            if node['visible']:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
                node['step'] = None
        for node, plan in p['hits']:
            node['hp'], node['dingli'] = tuple(plan['new_hp']), tuple(plan['new_dingli'])
            packets.append(build_unit_powers(node['actor'], hp=node['hp'], dingli=node['dingli']))
            if plan['killed']:
                packets.append(build_unit_dead(node['actor'], timestamp=int(self.r.store.wall_clock())))
                if node is self.boss:
                    self.r.next_stage = self.r.clock() + 3
            self.r.emit('xianhe_trap_hit', receipt=p['receipt'], source=plan['caster'],
                        target=node['actor'], skill=plan['skill_id'], damage=plan['damage'],
                        original_fields=[hit['original_fields'] for hit in plan['hits']])
        if p['rng_after'] is not None:
            self.r.rng.setstate(p['rng_after'])
        if p['event'] == 'boss-open':
            self.boss.update(visible=True, aggro=True, next_attack=self.r.clock() + 2)
            packets.extend(self.spawn_packets(self.boss))
        if p['command'] is not None:
            self.finish_command(p['command'], 'executed', '营地操作已保存。')
            self.command = None
        self.pending = None
        self.r.emit('xianhe_preparation_committed', receipt=p['receipt'], operation=p['event'],
                    flower=self.saved['flower'], wave=self.saved['wave'], wave_done=self.saved['wave_done'])
        return packets + self.r._notice(self.message())

    def finish_command(self, command, status, message):
        portal = self.r.c.portal
        cid = command['command_id']
        with portal.lock:
            portal.seen[cid] = status
            portal.last_result = dict(command_id=cid, status=status, message=message)
        self.r.emit('xianhe_portal_result', command_id=cid, status=status)

    def enqueue(self, command):
        if (not self.active() or self.saved is None or self.command is not None or self.pending is not None
                or command['mechanic_token'] != self.m.token or command['mechanic_round'] != 1):
            raise ValueError('营地正在初始化或等待原操作提交')
        self.command = copy.deepcopy(command)

    def command_poll(self):
        command = self.command
        s = self.saved
        sample = self.r._sample()
        if sample is None:
            return []
        point, wire = sample
        operation = command['operation']
        draft = copy.deepcopy(self.r.store.state)
        value = draft.travel['instance']['xianhe']['preparation']
        now = self.m.now_ms()
        nodes, hide = [], []
        try:
            if operation == 'xianhe_pick':
                flower = self.nodes[self.actor('placement:52')]
                if s['flower'] != 'standing' or self.distance(point, flower['physical']) > 180:
                    raise ValueError('请靠近原琉璃花采摘')
                value.update(flower='picked', picked_ms=now, deadline_ms=now + 90000,
                             next_wave_ms=now + resources()['local']['first_wave_delay_ms'])
                hide.append(flower['actor'])
            elif operation == 'xianhe_carry':
                stone = self.nodes[self.actor('placement:62')]
                if s['flower'] != 'picked' or self.due() or s['carrying'] or self.distance(point, stone['physical']) > 180:
                    raise ValueError('请在花期内靠近原石头搬运点')
                value['carrying'] = True
            elif operation == 'xianhe_deliver':
                if not s['carrying'] or self.due() or self.distance(point, self.m.node['physical']) > 180:
                    raise ValueError('请在90秒内将碎片搬回营地傀儡旁')
                value.update(carrying=False, delivered=True, flower='delivered')
            elif operation == 'xianhe_trap':
                if s['mode'] == 'closed' or len(s['traps']) >= 3 or now < s['trap_after_ms'] or s['carrying']:
                    raise ValueError('陷阱最多三次，间隔沿原235720的10秒；搬运时请先交付')
                node = self.make_node(20252260, 'trap:' + str(len(s['traps'])),
                    dict(x=point[0], y=point[1], wire_z=wire[2], physical_z=point[2]))
                value['actors'].append(node['actor'])
                value['traps'].append(dict(actor=node['actor'], phase=0, due_ms=0))
                value['trap_after_ms'] = now + 10000
                draft.travel['instance']['hp'][str(node['actor'])] = list(node['hp'])
                nodes.append(node)
            else:
                raise ValueError('未知仙鹤村机关操作')
        except ValueError as error:
            self.finish_command(command, 'rejected', str(error))
            self.command = None
            return []
        return self.propose(draft, operation, nodes=nodes, hide=hide, command=command)

    def request_initial(self):
        if self.ground is None:
            if self.r.clock() < self.retry_at:
                return []
            points = [dict(key=key, x=int(v['PosX']), y=int(v['PosY']), layer=self.boss['wire'][3])
                      for key, v in resources()['original_placements'].items()]
            ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'], points, self.boss['wire'][2])
            if ticket:
                self.ground = dict(id=ticket, points=points, deadline=self.r.clock() + 5)
            return []
        query = self.ground
        result = self.ground_result(query)
        if result is None:
            return []
        self.ground = None
        if result is False:
            self.retry_at = self.r.clock() + 1
            return []
        self.points = result
        nodes = [self.make_node(int(resources()['original_placements'][key]['NPCID']), 'placement:' + key, result[key])
                 for key in ('51', '52', '53', '62')]
        draft = copy.deepcopy(self.r.store.state)
        ctx = draft.travel['instance']
        for node in nodes:
            ctx['hp'][str(node['actor'])] = list(node['hp'])
        ctx['xianhe']['preparation'] = dict(mode='waiting', flower='standing', picked_ms=None,
            deadline_ms=None, carrying=False, delivered=False, wave=0, wave_done=0, next_wave_ms=None,
            actors=[n['actor'] for n in nodes], wave_actors=[], traps=[], trap_after_ms=0, serial=0)
        return self.propose(draft, 'ready', nodes=nodes)

    def ground_result(self, query):
        response = self.r.terrain.take(query['id'])
        if response is None:
            if self.r.clock() < query['deadline']:
                return None
            self.r.terrain.cancel_height(query['id'])
            return False
        if response.get('timeout') or response['scene'] != self.r.scene:
            return False
        rows = {p['key']: p for p in response['points'] if p['ok']}
        for wanted in query['points']:
            p = rows.get(wanted['key'])
            if (p is None or (p['x'], p['y']) != (wanted['x'], wanted['y'])
                    or not all(math.isfinite(p[k]) for k in ('physical_z', 'wire_z'))):
                return False
        return rows

    def spawn_wave(self):
        s = self.saved
        draft = copy.deepcopy(self.r.store.state)
        value = draft.travel['instance']['xianhe']['preparation']
        nodes = [self.make_node(20252245, f'wave:{s["wave"]}:{key}', self.points[str(key)], enemy=True)
                 for key in resources()['waves'][s['wave']]]
        value.update(mode='waves', wave=s['wave'] + 1, wave_actors=[n['actor'] for n in nodes], next_wave_ms=None)
        for n in nodes:
            value['actors'].append(n['actor'])
            draft.travel['instance']['hp'][str(n['actor'])] = list(n['hp'])
        return self.propose(draft, 'wave-spawn', nodes=nodes)

    def trap_poll(self):
        now = self.m.now_ms()
        targets = [self.nodes[a] for a in self.saved['wave_actors']]
        if self.saved['mode'] == 'boss':
            targets.append(self.boss)
        targets = [n for n in targets if n['hp'][0] > 0 and n['visible']]
        now_ns = round(self.r.clock() * 1_000_000_000)
        for index, trap in enumerate(self.saved['traps']):
            due_ns = round((trap['due_ms'] / 1000 - self.m.wall_origin) * 1_000_000_000)
            if trap['phase'] == 2 or now_ns < due_ns:
                continue
            source = self.nodes[trap['actor']]
            positions = {n['actor']: unit_position(n, self.r.clock())[0] for n in targets}
            if trap['phase'] == 0 and trap['due_ms'] == 0:
                if not any(self.distance(source['physical'], p) <= 600 for p in positions.values()):
                    continue
                # 原235722的type2/600ms读条，沿NPC先施法后结算契约。
                cast_ms = round(resources()['skills']['235722']['fields']['m_fCastLength'])
                draft = copy.deepcopy(self.r.store.state)
                draft.travel['instance']['xianhe']['preparation']['traps'][index]['due_ms'] = now + cast_ms
                visual = build_cast_visual_probe(235722, source['actor'], (self.r.flow + 1) & 65535,
                    routine=0x21, caster_direction=source['owned_facing_radians'])
                return self.propose(draft, 'trap-windup:235722', visual=(visual,))
            skill = 235722 if trap['phase'] == 0 else 235723
            draft = copy.deepcopy(self.r.store.state)
            value = draft.travel['instance']['xianhe']['preparation']['traps'][index]
            value.update(phase=trap['phase'] + 1, due_ms=now + resources()['local']['trap_second_ms'])
            rng = random.Random()
            rng.setstate(self.r.rng.getstate())
            hits = []
            for node in targets:
                if self.distance(source['physical'], positions[node['actor']]) > 400:
                    continue
                caster = npc_from_node(source, now=self.r.clock())
                target = npc_from_node(node, position=positions[node['actor']], now=self.r.clock())
                cap = TrapStrike(self, source, node, skill, caster, target, self.r.store.state)
                self.strike = cap
                try:
                    plan = quote_npc_attack(skill, caster, target, policy=POLICY, rng=rng,
                        catalog_data=self.r._npc_data(), aggregate_combo=False, friendly_actor=cap)
                finally:
                    self.strike = None
                draft.travel['instance']['hp'][str(node['actor'])] = list(plan['new_hp'])
                if plan['killed']:
                    prepare_death(self.r, draft, node, rng)
                hits.append((node, plan))
            return self.propose(draft, 'trap-blast:' + str(skill), hits=hits,
                hide=[trap['actor']] if value['phase'] == 2 else [], rng_after=rng.getstate())
        return []

    def move_poll(self, target):
        now = self.r.clock()
        nodes = [self.nodes[a] for a in self.saved['wave_actors'] if self.nodes[a]['hp'][0] > 0]
        entry = self.r.c.active[0].entry_skills
        for n in nodes:
            if n['step'] is not None:
                n['physical'], n['wire'] = unit_position(n, now)
                if now >= n['step']['end_at'] or entry.controlled(n['actor']):
                    n['step'] = None
        if self.moving is not None:
            q = self.moving
            rows = self.ground_result(q)
            if rows is None:
                return []
            self.moving = None
            if rows is False:
                self.retry_at = now + 1
                return []
            packets = []
            for actor, path in q['paths'].items():
                n = self.nodes[actor]
                if n['hp'][0] <= 0 or n['physical'] != path['origin'] or entry.controlled(actor):
                    continue
                points = [rows[k] for k in path['keys']]
                physical = [path['origin'], *((p['x'], p['y'], p['physical_z'], path['origin'][3]) for p in points)]
                wires = [path['wire'], *((p['x'], p['y'], round(p['wire_z']), path['origin'][3]) for p in points)]
                if any(abs(a[2] - b[2]) > 80 for a, b in zip(physical, physical[1:])):
                    continue
                lengths = [math.dist(a[:3], b[:3]) for a, b in zip(physical, physical[1:])]
                if not sum(lengths):
                    continue
                direction = math.atan2(physical[-1][1] - physical[0][1], physical[-1][0] - physical[0][0])
                n['step'] = dict(path=physical, wires=wires, lengths=lengths, begin=now, end_at=now + sum(lengths) / 300)
                n['owned_facing_radians'] = direction
                packets.append(_npc_ground_path(actor, wires, direction, speed=300))
            return packets
        if now < self.retry_at:
            return []
        paths, points = {}, []
        for n in nodes:
            origin = n['physical']
            distance = self.distance(origin, target)
            if n['step'] is not None or entry.controlled(n['actor']) or not 200 < distance < math.inf:
                continue
            planar = math.dist(origin[:2], target[:2])
            if planar <= 160:
                continue
            length = min(375, planar - 160)
            keys = []
            for i in range(1, 4):
                key = f'xianhe-move:{n["actor"]}:{i}'
                keys.append(key)
                points.append(dict(key=key, x=round(origin[0] + (target[0] - origin[0]) * length / planar * i / 3),
                                   y=round(origin[1] + (target[1] - origin[1]) * length / planar * i / 3), layer=origin[3]))
            paths[n['actor']] = dict(origin=origin, wire=n['wire'], keys=keys)
        if points:
            ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'], points, self.boss['wire'][2])
            if ticket:
                self.moving = dict(id=ticket, points=points, paths=paths, deadline=now + 2)
        return []

    def poll(self):
        if self.pending is not None:
            return self.commit()
        if not self.active():
            return []
        if self.saved is None:
            return self.request_initial()
        if self.hit is not None:
            packets = self.r._attack(self.hit.position, environment=self.hit)
            if not packets and self.hit is not None:
                self.hit = None
                self.next_attack = self.r.clock() + 2.
            return packets
        if self.due():
            draft = copy.deepcopy(self.r.store.state)
            draft.travel['instance']['xianhe']['preparation'].update(flower='withered', carrying=False)
            return self.propose(draft, 'flower-withered')
        if self.command is not None:
            return self.command_poll()
        s = self.saved
        if s['mode'] == 'closed':
            return []
        packets = self.trap_poll()
        if packets:
            return packets
        if s['mode'] == 'waves' and all(self.r.context['hp'][str(a)][0] == 0 for a in s['wave_actors']):
            draft = copy.deepcopy(self.r.store.state)
            value = draft.travel['instance']['xianhe']['preparation']
            value.update(mode='waiting', wave_done=s['wave'], next_wave_ms=self.m.now_ms() + 3000)
            if self.moving is not None:
                self.r.terrain.cancel_height(self.moving['id'])
                self.moving = None
            return self.propose(draft, 'wave-cleared', hide=s['wave_actors'])
        if s['mode'] == 'waiting' and s['next_wave_ms'] is not None and self.m.now_ms() >= s['next_wave_ms']:
            if s['wave'] < 3:
                return self.spawn_wave()
            if s['flower'] in ('delivered', 'withered'):
                draft = copy.deepcopy(self.r.store.state)
                draft.travel['instance']['xianhe']['preparation'].update(mode='boss', next_wave_ms=None)
                return self.propose(draft, 'boss-open')
        sample = self.r._sample()
        if sample is None or s['mode'] != 'waves':
            return []
        point = sample[0]
        packets = self.move_poll(point)
        if self.r.clock() >= self.next_attack:
            entry = self.r.c.active[0].entry_skills
            node = next((self.nodes[a] for a in s['wave_actors'] if self.nodes[a]['hp'][0] > 0
                and not entry.controlled(a) and self.distance(unit_position(self.nodes[a], self.r.clock())[0], point) <= 200), None)
            if node is not None:
                self.hit = WaveHit(self.m, self.attack_serial, (node['actor'],), tuple(point), 0,
                                   skill_id=236263, source_actor=node['actor'], ordinary_skill=236263, interval=2.)
                packets.extend(self.r._attack(point, environment=self.hit))
                if self.hit is not None:
                    self.hit = None
                    self.next_attack = self.r.clock() + 2.
        return packets

    def message(self):
        s = self.saved
        flower = {'standing': '先靠近琉璃花采摘，再去石头处搬碎片。', 'picked': '90秒内搬回营地。',
                  'delivered': '碎片已交付，营地保留花保护。', 'withered': '花已凋谢，营地失去花保护。'}[s['flower']]
        return flower + f' 已清{s["wave_done"]}/3波，已用{len(s["traps"])}/3个陷阱。'

    def snapshot(self):
        s = self.saved
        ready = s is not None and self.command is None and self.pending is None and self.active()
        operations = [('xianhe_pick', '采摘琉璃花', ready and s['flower'] == 'standing'),
            ('xianhe_carry', '搬起碎片', ready and s['flower'] == 'picked' and not s['carrying']),
            ('xianhe_deliver', '交付碎片', ready and s['carrying']),
            ('xianhe_trap', '安置陷阱', ready and len(s['traps']) < 3 and not s['carrying']
             and self.m.now_ms() >= s['trap_after_ms'])]
        return dict(text='营地地形准备中。' if s is None else self.message(),
            preparation=copy.deepcopy(s), operations=[dict(id=k, label=v, enabled=bool(e)) for k, v, e in operations],
            entities=[dict(actor=n['actor'], name=n['row']['name'], position=list(unit_position(n, self.r.clock())[0]),
                           hp=list(n['hp']), friendly=not n['enemy']) for n in self.nodes.values() if n['visible']])

    def cleanup(self, *, send_leave=True):
        if self.closed:
            return []
        self.closed = True
        for query in (self.ground, self.moving):
            if query is not None:
                self.r.terrain.cancel_height(query['id'])
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '营地场次已退出，旧机关操作已撤销。')
        packets = []
        for actor, node in self.nodes.items():
            self.r.dungeon_units.pop(actor, None)
            if node['visible'] and send_leave:
                packets.append(build_npc_leave(actor))
            node.update(visible=False, step=None)
        self.ground = self.moving = self.pending = self.command = self.hit = self.strike = None
        return packets
