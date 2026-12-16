"""从龙玄原三钟与单人执行，真人配对路由待接。"""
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
from native_dungeon_conglongxuan_pair import FourElements, validate as validate_elements
from native_dungeon_packets import build_unit_powers
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave

MAPS = (11626, 11627)
PHASES = ('fight', 'bell_ready', 'bells', 'weak', 'done', 'closed')
FIELDS = {'token', 'round', 'serial', 'phase', 'stage', 'bell_round', 'started_ms',
          'first_bell_ms', 'bell_deadline_ms', 'weak_until_ms', 'nodes', 'counts',
          'hammer_until_ms', 'ring_ready_ms', 'ring', 'hazard', 'hazard_next_ms',
          'hazard_number', 'pair_next_ms', 'pair', 'unpaired', 'commands', 'link_mode',
          'slow_until_ms', 'attack_next_ms'}


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/miaoyue_conglong.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    raw = json.loads((Path(__file__).parent / 'static/dungeons/miaoyue_conglong_rules.json').read_bytes())
    return {key: row['value'] for key, row in raw['rules'].items()}


def reset_draft(draft):
    context = draft.travel['instance']
    prior = context.get('conglongxuan')
    if prior is not None:
        for node in prior['nodes'].values():
            context['hp'].pop(str(node['actor']), None)
    context['conglongxuan'] = dict(token=uuid.uuid4().hex, round=1 if prior is None else prior['round']+1,
        serial=0, phase='fight', stage=0, bell_round=0, started_ms=None, first_bell_ms=None,
        bell_deadline_ms=None, weak_until_ms=None, nodes={}, counts=[0, 0, 0], hammer_until_ms=None,
        ring_ready_ms=0, ring=None, hazard=None, hazard_next_ms=None, hazard_number=0,
        pair_next_ms=None, pair=None, unpaired=0, commands=[], link_mode='solo_no_peer',
        slow_until_ms=0, attack_next_ms=None)


def validate_saved(state, context):
    if type(state) is not dict or set(state) != FIELDS or context['map_id'] not in MAPS:
        raise ValueError('从龙玄存档字段或地图不符')
    if (type(state['token']) is not str or len(state['token']) != 32 or state['phase'] not in PHASES
            or state['link_mode'] != 'solo_no_peer'):
        raise ValueError('从龙玄场次或单人范围不符')
    for key in ('round', 'serial', 'stage', 'bell_round', 'ring_ready_ms', 'hazard_number', 'unpaired', 'slow_until_ms'):
        if type(state[key]) is not int or state[key] < 0:
            raise ValueError('从龙玄计数非法 ' + key)
    if state['round'] < 1 or state['stage'] > 3 or state['bell_round'] > 4:
        raise ValueError('从龙玄阶段越界')
    for key in ('started_ms', 'first_bell_ms', 'bell_deadline_ms', 'weak_until_ms',
                'hammer_until_ms', 'hazard_next_ms', 'pair_next_ms', 'attack_next_ms'):
        if state[key] is not None and (type(state[key]) is not int or state[key] < 0):
            raise ValueError('从龙玄时刻非法 ' + key)
    limit = rules()['bell_counts'][str(context['map_id'])]
    if (type(state['counts']) is not list or len(state['counts']) != 3
            or any(type(value) is not int or not 0 <= value <= limit for value in state['counts'])):
        raise ValueError('从龙玄钟次数非法')
    if type(state['commands']) is not list or len(set(state['commands'])) != len(state['commands']):
        raise ValueError('从龙玄操作回执重复')
    if type(state['nodes']) is not dict:
        raise ValueError('从龙玄机关节点非法')
    for key, node in state['nodes'].items():
        if key not in ('bell0', 'bell1', 'bell2', 'hammer') or key != node['key']:
            raise ValueError('从龙玄原三钟木槌键不符')
        if str(node['actor']) not in context['hp'] or str(node['template']) not in resources()['npcs']:
            raise ValueError('从龙玄机关来源不符')
        for field in ('position', 'wire'):
            if len(node[field]) != 4 or not all(type(v) in (int, float) and math.isfinite(v) for v in node[field]):
                raise ValueError('从龙玄机关地形非法')
    if state['ring'] is not None:
        ring = state['ring']
        if set(ring) != {'key', 'started_ms', 'due_ms', 'command'} or ring['key'] not in ('bell0', 'bell1', 'bell2'):
            raise ValueError('从龙玄读条字段非法')
        if ring['due_ms'] - ring['started_ms'] != rules()['ring_cast_ms']:
            raise ValueError('从龙玄原敲钟读条时长不符')
    if state['pair'] is not None:
        pair = state['pair']
        if (pair['status'] != 'pending' or pair['due_ms'] - pair['at_ms'] != rules()['pair_window_ms']
                or len(pair['participants']) != 1):
            raise ValueError('从龙玄单人待配对字段非法')
        if 'slots' in pair or 'elements' in pair:validate_elements(pair,state['stage'])


def current(runtime):
    owner = getattr(runtime, 'document_mechanics', None)
    return owner if type(owner) is CongLongXuan else None


def damage_nodes():
    result = {}
    for skill in (295000, rules()['water_skill'], rules()['wind_skill']):
        row = resources()['skills'][str(skill)]
        f = row['fields']
        result[str(skill)] = dict(id=skill, fields={key: f[key] for key in (
            'm_eLifeDamageType', 'm_nLifeDamageValue', 'm_fLifeDamageFactor', 'm_fLifeDamageParam', 'm_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory'+str(i)] for i in range(1, 5)],
            source='original CongLongXuan SkillLogicalBD', original_row_sha256=row['sha256'])
    return result


@dataclass(frozen=True)
class ClxHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = ''
    key: str = ''
    connected: bool = True
    pair_wire: tuple = ()

    @property
    def receipt(self):
        return f'conglongxuan:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.key}'

    def validate(self):
        m = self.controller
        if (not m.active() or self.source is None or self.source['hp'][0] <= 0
                or m.token != self.token or m.saved['round'] != self.round or m.saved['serial'] != self.serial):
            raise ValueError('从龙玄已捕获来袭来源变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.ordinary_skill:
            data = r._npc_data()
            node = data['nodes'][str(self.ordinary_skill)]
            distance = math.dist(r._npc(self.source).position[:3], defender.position[:3])
            selection = node['selection'] if self.kind == 'basic' else dict(node['selection'], distanceMax=max(distance,
                node['selection']['distanceMax'], node['selection']['range']))
            data = dict(data, nodes={**data['nodes'], str(self.ordinary_skill): dict(node, selection=selection)})
            plan = quote_npc_attack(self.ordinary_skill, r._npc(self.source), defender, policy=POLICY,
                rng=r.rng, catalog_data=data, aggregate_combo=False, incoming=incoming,
                incoming_modifiers=incoming_modifiers, now=self.at)
        else:
            plan = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan['notes'] = ['四大皆喜按单人气血上限比例结算。' if self.pair_wire else
                             '从龙玄剩余钟次数一次伤害，或已捕获几何外零伤。']
        plan.update(document_receipt=self.receipt, conglongxuan_kind=self.kind, connected=self.connected)
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('从龙玄来袭缺少同Store回执')


class CongLongXuan:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('从龙玄首领1原模板不符')
        self.pending = self.issued = self.command = None
        self.read = self.read_signature = None
        self.nodes, self.ground = {}, {}
        self.ground_query = self.ground_cycle = None
        self.history = []
        self.closed = False
        self.elements = FourElements(self,rules())

    @property
    def saved(self):
        return self.r.context['conglongxuan']

    @property
    def token(self):
        return self.saved['token']

    def at_ms(self, at=None):
        return round((self.r.clock() if at is None else at)*1000)

    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.r.store.state.powers[0][0] > 0)

    def expired(self):
        return (self.active() and self.saved['phase'] == 'bells'
                and self.at_ms() >= self.saved['bell_deadline_ms'])

    def speed_frame(self, until=None):
        until = self.saved['slow_until_ms'] if until is None else until
        return dict(token=self.token, scope=(self.r.mall.actor, self.r.context['map_id'], self.r.scene, self.r.instance),
            boss=id(self.boss), until_ms=until, multiplier=1., addition=rules()['water_speed_add'] if until else 0)

    def project(self, npc):
        if npc.actor_id != self.boss['actor']:
            node = self.nodes.get(npc.actor_id)
            return npc if node is None else replace(npc, enemy=False, visible=node['visible'])
        s = self.saved
        floor = 0
        if s['phase'] in ('bell_ready', 'bells'):
            floor = npc.hp
        elif s['phase'] in ('fight', 'weak') and s['stage'] < 3:
            floor = (npc.max_hp*rules()['thresholds'][s['stage']]+99)//100
        return replace(npc, hp_floor=floor)

    def prepare_stage(self, draft, *, resetting=False, rng=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        s = context['conglongxuan']
        hp = context['hp'][str(self.boss['actor'])]
        at = self.at_ms()
        if hp[0] <= 0 or draft.powers[0][0] <= 0:
            s.update(phase='done' if hp[0] <= 0 else 'closed', bell_deadline_ms=None,
                ring=None, hazard=None, hammer_until_ms=None, pair=None, slow_until_ms=0)
        if s['phase'] in ('done', 'closed'):
            return
        if s['started_ms'] is None and hp[0] < hp[1]:
            s.update(started_ms=at, first_bell_ms=at+rules()['first_bell_ms'],
                pair_next_ms=at+rules()['pair_period_ms'],
                attack_next_ms=at+round(resources()['skills'][str(rules()['basic_skill'])]['fields']['m_fCDLength']))
        if (s['phase'] == 'fight' and s['bell_round'] > 0 and s['stage'] < 3
                and hp[0]*100 <= hp[1]*rules()['thresholds'][s['stage']]):
            s.update(phase='bell_ready', stage=s['stage']+1, pair=None,
                pair_next_ms=at+rules()['pair_period_ms'])

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        s = draft.travel['instance']['conglongxuan']
        s['serial'] += 1
        if hit.pair_wire:
            s.update(pair=None,unpaired=s['unpaired']+1)
        elif hit.kind == 'bell_timeout':
            s.update(phase='fight', bell_deadline_ms=None, hammer_until_ms=None,
                ring=None, hazard=None, hazard_next_ms=None)
        elif hit.kind in ('water', 'wind'):
            s.update(hazard=None, hazard_next_ms=round(hit.at*1000))
            if hit.kind == 'water' and hit.connected and plan['hits'][0]['hit']:
                s['slow_until_ms'] = round(hit.at*1000)+rules()['water_slow_ms']
        elif hit.kind == 'basic':
            s['attack_next_ms'] = round(hit.at*1000)+round(resources()['skills'][str(hit.skill_id)]['fields']['m_fCDLength'])
        self.prepare_stage(draft)
        return None

    def sync_nodes(self):
        for actor, node in self.nodes.items():
            node['hp'] = tuple(self.r.context['hp'][str(actor)])

    def ground_points(self):
        return [dict(key=p['key'], x=p['x'], y=p['y'], layer=self.boss['spawn_physical'][3])
                for p in resources()['points'][str(self.r.context['map_id'])]]+self.elements.ground_points()

    def start_bells(self):
        at = self.at_ms()
        def change(draft):
            context = draft.travel['instance']
            s = context['conglongxuan']
            s.update(phase='bells', bell_round=s['bell_round']+1, counts=[0, 0, 0],
                bell_deadline_ms=at+rules()['bell_window_ms'][str(context['map_id'])],
                first_bell_ms=None, hammer_until_ms=None, ring=None,
                hazard=None, hazard_next_ms=at, hazard_number=0)
            if not s['nodes']:
                for p in resources()['points'][str(context['map_id'])]:
                    identity = f'{self.r.instance}:{self.token}:{s["round"]}:{p["key"]}'
                    actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
                    s['nodes'][p['key']] = dict(key=p['key'], actor=actor, template=p['template'], **copy.deepcopy(self.ground[p['key']]))
                    maximum = max(1, int(resources()['npcs'][str(p['template'])]['attributes']['nMAX_HP']))
                    context['hp'][str(actor)] = [maximum, maximum]
        return self.marker('bell_start', change, self.refresh_nodes)

    def refresh_nodes(self):
        packets = []
        for key, spec in self.saved['nodes'].items():
            actor = spec['actor']
            if actor not in self.nodes:
                attrs = resources()['npcs'][str(spec['template'])]['attributes']
                hp = tuple(self.r.context['hp'][str(actor)])
                row = dict(boss_id=1, template_id=spec['template'], name=attrs['szName'], level=int(attrs['nLevel']),
                    max_hp=hp[1], skills=[], position=dict(zip(('x', 'y', 'z', 'layer'), spec['wire'])),
                    original_definition=dict(attributes=copy.deepcopy(attrs)))
                node = dict(actor=actor, key=key, row=row, hp=hp, dingli=(0, 0),
                    wire=tuple(spec['wire']), physical=tuple(spec['position']), spawn_physical=tuple(spec['position']),
                    enemy=False, visible=False, aggro=False, phase=0)
                self.nodes[actor] = self.r.dungeon_units[actor] = node
            node = self.nodes[actor]
            visible = self.saved['phase'] == 'bells'
            if visible and not node['visible']:
                row, attrs = node['row'], node['row']['original_definition']['attributes']
                packets.append(build_npc_spawn(NpcSpawn(actor, row['template_id'], *node['wire'][:3],
                    layer=node['wire'][3], name=row['name'], level=row['level'], hp=node['hp'],
                    camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))))
            elif not visible and node['visible']:
                packets.append(build_npc_leave(actor))
            node['visible'] = visible
        return packets

    def operations(self):
        s = self.saved
        ready = self.active() and s['phase'] == 'bells' and bool(self.ground) and not self.expired()
        free = self.pending is None and self.command is None and s['ring'] is None
        result = [dict(id='conglongxuan_hammer', label='取木槌（单人入口）', enabled=ready and free)]
        count = rules()['bell_counts'][str(self.r.context['map_id'])]
        for i in range(3):
            result.append(dict(id='conglongxuan_bell'+str(i), label='敲钟'+str(i+1),
                enabled=ready and free and s['counts'][i] < count))
        return result

    def snapshot(self):
        return dict(kind='miaoyue_conglongxuan', **copy.deepcopy(self.saved), title='从龙玄',
            pending=self.pending is not None, operations=self.operations(), mode='LOCAL_solo', shared_verified=False,
            geometry=self.elements.geometry(),text=self.elements.text(),unfinished=resources()['unfinished'])

    def close_to(self, point, key):
        target = self.ground[key]['position']
        return point[3] == target[3] and math.dist(point[:3], target[:3]) <= rules()['interaction_cm']

    def command_poll(self):
        command = self.command
        s, at = self.saved, self.at_ms()
        if command['command_id'] in s['commands']:
            self.finish_command(command, 'executed', '本次操作已保存。')
            return []
        if s['phase'] != 'bells' or not self.ground or s['ring'] is not None:
            self.finish_command(command, 'rejected', '当前机关或地形尚未就绪。')
            return []
        operation = command['operation']
        key = operation.removeprefix('conglongxuan_')
        sample = self.r._sample()
        if key not in self.ground or sample is None or not self.close_to(sample[0], key):
            self.finish_command(command, 'rejected', '需靠近原木槌或编钟。')
            return []
        if key != 'hammer':
            index = int(key[-1])
            if (s['counts'][index] >= rules()['bell_counts'][str(self.r.context['map_id'])]
                    or s['hammer_until_ms'] is None or at >= s['hammer_until_ms'] or at < s['ring_ready_ms']):
                self.finish_command(command, 'rejected', '持锤时间、次数或敲钟冷却未满足。')
                return []
        def change(draft):
            state = draft.travel['instance']['conglongxuan']
            state['commands'].append(command['command_id'])
            if key == 'hammer':
                state['hammer_until_ms'] = at+rules()['hammer_ms']
            else:
                state.update(ring_ready_ms=at+rules()['ring_cd_ms'],
                    ring=dict(key=key, started_ms=at, due_ms=at+rules()['ring_cast_ms'], command=command['command_id']))
        return self.marker('take_hammer' if key == 'hammer' else 'ring_begin', change,
            lambda: self.finish_command(command, 'executed', '已取木槌。' if key == 'hammer' else '开始敲钟。') or [])

    def finish_ring(self, point):
        ring, at = self.saved['ring'], self.at_ms()
        valid = (self.saved['hammer_until_ms'] is not None and at < self.saved['hammer_until_ms']
                 and self.close_to(point, ring['key']))
        def change(draft):
            s = draft.travel['instance']['conglongxuan']
            s['ring'] = None
            if valid:
                s['counts'][int(ring['key'][-1])] += 1
                needed = rules()['bell_counts'][str(self.r.context['map_id'])]
                if all(value == needed for value in s['counts']):
                    s.update(phase='weak', bell_deadline_ms=None, weak_until_ms=at+rules()['weak_ms'],
                        hammer_until_ms=None, hazard=None, hazard_next_ms=None)
        return self.marker('ring_finish' if valid else 'ring_cancel', change, self.refresh_nodes)

    def aim(self, point):
        s, at = self.saved, self.at_ms()
        kind = 'wind' if s['stage'] % 2 else 'water'
        origin = self.boss['physical']
        direction = math.atan2(point[1]-origin[1], point[0]-origin[0])
        cast = dict(kind=kind, skill=rules()[kind+'_skill'], key=str(s['hazard_number']),
            at_ms=at, move_ms=at+rules()['preview_ms'],
            due_ms=at+rules()['preview_ms']+rules()['move_ms'],
            point=list(point), origin=list(origin), direction=direction)
        def change(draft):
            state = draft.travel['instance']['conglongxuan']
            state.update(hazard=cast, hazard_number=state['hazard_number']+1)
        return self.marker('aim', change, lambda: self.r._notice('观察锁定预警，随后移动躲避。'))

    def impact(self, cast, point):
        fields = resources()['skills'][str(cast['skill'])]['fields']
        anchor = cast['point'] if cast['kind'] == 'water' else cast['origin']
        dx, dy = point[0]-anchor[0], point[1]-anchor[1]
        connected = point[3] == anchor[3] and abs(point[2]-anchor[2]) <= rules()['hazard_height_cm']
        if cast['kind'] == 'water':
            connected = connected and math.hypot(dx, dy) <= fields['m_fSelectRange']
        else:
            c, s = math.cos(cast['direction']), math.sin(cast['direction'])
            connected = connected and 0 <= dx*c+dy*s <= fields['m_fSelectRange'] and abs(-dx*s+dy*c) <= fields['m_fSelectWide']/2
        return self.issue(cast['kind'], cast['key'], point, skill=cast['skill'], connected=connected)

    def issue(self, kind, key, point, *, skill=295000, connected=True,wire=()):
        damage = 0
        if wire:damage = self.r.store.state.powers[0][1]*(40 if kind=='pair_wrong' else 25)//100
        if kind == 'bell_timeout':
            needed = rules()['bell_counts'][str(self.r.context['map_id'])]
            damage = sum(needed-value for value in self.saved['counts'])*rules()['unplayed_damage']
        hit = ClxHit(self, self.saved['serial'], (self.boss['actor'],), tuple(point), damage,
            skill_id=skill, source_actor=self.boss['actor'],
            ordinary_skill=skill if connected and not wire and kind != 'bell_timeout' else 0,
            pair_wire=tuple(round(v) for v in wire),
            at=self.r.clock(), token=self.token, round=self.saved['round'], kind=kind, key=key, connected=connected)
        from native_juezhi_event_read import capture
        capture(self, hit)
        self.issued = hit
        return self.r._attack(hit.position, environment=hit)

    def poll_deadline(self):
        if self.pending is not None and self.pending['kind'] == 'bell_timeout':
            return self.retry()
        if not self.expired():
            return []
        if self.issued is not None and self.issued.kind == 'bell_timeout':
            return self.r._attack(self.issued.position, environment=self.issued)
        if self.pending is not None:
            if self.r.store.state is not self.pending['before']:
                raise ValueError('从龙玄截止不可取消已提交安装尾段')
            self.pending = None
        self.issued = self.read = self.read_signature = None
        self.r.c.active[0].entry_skills.cancel('conglongxuan_deadline')
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '钟窗已截止。')
        packets = self.r._clear_casts()
        sample = self.r._sample()
        if sample is None:
            return packets
        return packets+self.issue('bell_timeout', str(self.saved['bell_round']), sample[0])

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
            if self.saved['slow_until_ms']:
                return self.marker('leash_slow_end', lambda d: d.travel['instance']['conglongxuan'].update(slow_until_ms=0))
            return self.r._reset_leash(point)
        packets = self.refresh_nodes()
        if self.elements.red and self.at_ms()>=self.elements.red_until:
            packets.extend(self.elements.clear_red())
        if self.issued is not None:
            return packets+self.r._attack(self.issued.position, environment=self.issued)
        if self.saved['pair'] is not None:
            result = self.elements.resolve(sample)
            if result is not None:return packets+result
        if self.command is not None:
            return packets+self.command_poll()
        s, at = self.saved, self.at_ms()
        if s['phase'] == 'bell_ready':
            self.poll_ground()
            return packets+(self.start_bells() if self.ground else [])
        if s['phase'] == 'fight' and s['first_bell_ms'] is not None and at >= s['first_bell_ms']:
            return packets+self.marker('bell_ready', lambda d: d.travel['instance']['conglongxuan'].update(phase='bell_ready'))
        if s['phase'] == 'weak' and at >= s['weak_until_ms']:
            return packets+self.marker('weak_end', lambda d: d.travel['instance']['conglongxuan'].update(phase='fight', weak_until_ms=None))
        events = []
        if s['slow_until_ms']:
            events.append((s['slow_until_ms'], 'slow_end'))
        basic = resources()['skills'][str(rules()['basic_skill'])]['fields']
        if (s['phase'] == 'fight' and s['attack_next_ms'] is not None
                and point[3] == self.boss['physical'][3]
                and math.dist(point[:3], self.boss['physical'][:3]) <= basic['m_nNeedsDistanceMax']):
            events.append((s['attack_next_ms'], 'basic'))
        if s['pair'] is None and s['pair_next_ms'] is not None:
            events.append((max(s['pair_next_ms'],self.elements.next_at), 'pair_begin'))
        if s['phase'] == 'bells':
            if s['ring'] is not None:
                events.append((s['ring']['due_ms'], 'ring'))
            events.append((s['hazard']['due_ms'], 'impact') if s['hazard'] is not None else (s['hazard_next_ms'], 'aim'))
        if not events:
            return packets
        due, kind = min(events)
        if at < due:
            return packets
        if kind == 'slow_end':
            return packets+self.marker('slow_end', lambda d: d.travel['instance']['conglongxuan'].update(slow_until_ms=0))
        if kind == 'basic':
            return packets+self.issue('basic', str(s['serial']), point, skill=rules()['basic_skill'])
        if kind == 'ring':
            return packets+self.finish_ring(point)
        if kind == 'aim':
            return packets+self.aim(point)
        if kind == 'impact':
            return packets+self.impact(s['hazard'], point)
        return packets+self.elements.begin(point)

    def reject_cast(self, skill):
        if self.pending is not None:
            return '从龙玄正在重试原Store提案'
        if self.expired() or self.saved['phase'] in ('done', 'closed'):
            return '从龙玄截止或终态正在结算'
        return None

    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('conglongxuan_pending')


    def store_committed(self):
        return None


    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('从龙玄已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()


    def retry(self):
        p = self.pending
        if (self.r.store.state is not p['before'] or self.saved['serial'] != p['serial']
                or self.token != p['token'] or self.saved['round'] != p['round'] or vars(p['draft']) != p['content']):
            raise ValueError('从龙玄原before/draft/完整内容已变化')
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
            raise ValueError('从龙玄安装尾段未提交原draft')
        if p['hit'] is not None:
            hit, plan = p['hit'], p['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, key=hit.key, at=hit.at, committed_at=self.r.clock(),
                connected=hit.connected, damage=plan['damage'], hp_before=plan['expected_hp'], hp_after=plan['new_hp'])
            self.history.append(row)
            self.r.emit('conglongxuan_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is p:
            self.pending = None
        self.issued = None
        if not self.closed:
            self.sync_nodes()
            packets.extend(self.elements.installed(p))
        return packets


    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('从龙玄原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('从龙玄原玩家阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')


    def marker(self, kind, change, install=None):
        at = self.at_ms()
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        s = draft.travel['instance']['conglongxuan']
        receipt = f'conglongxuan:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context = draft.travel['instance']
        context['casts'] = (context['casts']+[receipt])[-256:]
        s['serial'] += 1
        self.prepare_stage(draft)
        from native_career_speed_runtime import prepare, validate, installed
        entry = self.r.c.active[0].entry_skills
        speed = None
        if s['slow_until_ms'] != self.saved['slow_until_ms']:
            sample = self.r._sample()
            if sample is None:raise ValueError("从龙玄速度恢复缺少原角色位置")
            speed = prepare(self.r, entry, entry.state,
                dict(scope=entry.scope, position=sample[0], now=at/1000), draft)
            validate(speed)
        def finish():
            self.r._commit(draft)
            self.sync_nodes()
            self.r.emit('conglongxuan_marker_committed', marker_kind=kind, receipt=receipt, phase=self.saved['phase'],
                stage=self.saved['stage'], captured_ms=at, deadline_ms=self.saved['bell_deadline_ms'])
            packets, _ = installed(self.r, entry, speed, ())
            return packets+([] if install is None else install())
        return self.seal(draft, finish, kind=kind)


    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft, finish, kind=hit.kind, hit=hit, plan=plan)


    def open_stage(self, job, position):
        return None, []


    def inside(self, job, position):
        return None


    def block(self, job, position, plan):
        return None


    def poll_ground(self):
        key = (self.token, self.saved['round'])
        if self.ground_cycle != key:
            if self.ground_query is not None:
                self.r.terrain.cancel_height(self.ground_query)
            self.ground_query, self.ground, self.ground_cycle = None, {}, key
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
            raise ValueError('从龙玄地形场景不符')
        values = {row['key']:row for row in answer['points']}
        ground = {}
        for point in points:
            row = values[point['key']]
            if not row['ok']:
                return
            if ((row['x'],row['y']) != (point['x'],point['y'])
                    or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('从龙玄地形坐标不符')
            ground[point['key']] = dict(position=[row['x'],row['y'],row['physical_z'],point['layer']],
                wire=[row['x'],row['y'],round(row['wire_z']),point['layer']])
        self.ground = ground


    def enqueue(self,command):
        if (not self.active() or self.command is not None or self.pending is not None or self.issued is not None
                or command['mechanic_token']!=self.token or command['mechanic_round']!=self.saved['round']):
            raise ValueError('从龙玄场次已变化或正在提交')
        self.command = copy.deepcopy(command)


    def finish_command(self,command,status,message):
        portal = self.r.c.portal
        with portal.lock:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'],status=status,message=message)
        self.command = None


    def cleanup(self, *, send_leave=True):
        if self.ground_query is not None:
            self.r.terrain.cancel_height(self.ground_query)
            self.ground_query = None
        self.ground.clear()
        if self.command is not None:
            self.finish_command(self.command,'rejected','从龙玄场次已结束。')
        packets = self.elements.clear()
        for actor,node in self.nodes.items():
            if self.r.dungeon_units.pop(actor) is not node:
                raise ValueError('从龙玄清理registry身份不符')
            if node['visible']:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.nodes.clear()
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('conglongxuan_cleanup')
        return packets if send_leave else []

