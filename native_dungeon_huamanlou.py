"""花重楼单人双境、玄音与红玉救援，原多人路由保持未接。"""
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

MAPS = (11624, 11625)
PHASES = ('outer', 'wave_ready', 'wave', 'eye_ready', 'eye', 'rescued', 'failed', 'closed')
FIELDS = {'token', 'round', 'serial', 'phase', 'cycle', 'nodes', 'heal_ms', 'explode_ms',
          'exploded', 'mind_start_ms', 'mind_deadline_ms', 'visit', 'schedule_index', 'casts',
          'eye_next_ms', 'commands', 'failure_latched', 'link_mode'}


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent/'static/dungeons/wanmei_huamanlou.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    data = json.loads((Path(__file__).parent/'static/dungeons/wanmei_huamanlou_rules.json').read_bytes())
    return {key: row['value'] for key, row in data['rules'].items()}


def reset_draft(draft):
    context = draft.travel['instance']
    prior = context.get('huamanlou')
    if prior is not None:
        actors = [node['actor'] for node in prior['nodes'].values()]
        for actor in actors:
            context['hp'].pop(str(actor), None)
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]
        if prior['failure_latched']:
            from native_dungeon_runtime import actor_id
            body = actor_id(context['id'], 3)
            context['dead'] = [actor for actor in context['dead'] if actor != body]
            hp = context['hp'][str(body)]
            hp[0] = hp[1]
    context['huamanlou'] = dict(token=uuid.uuid4().hex, round=1 if prior is None else prior['round']+1,
        serial=0, phase='outer', cycle=0, nodes={}, heal_ms=None, explode_ms=None, exploded=False,
        mind_start_ms=None, mind_deadline_ms=None, visit=0, schedule_index=0, casts=[],
        eye_next_ms=None, commands=[], failure_latched=False, link_mode='solo_no_peer')


def validate_saved(state, context):
    if type(state) is not dict or set(state) != FIELDS or context['map_id'] not in MAPS:
        raise ValueError('花重楼存档字段或地图不符')
    if (type(state['token']) is not str or len(state['token']) != 32 or state['phase'] not in PHASES
            or state['link_mode'] != 'solo_no_peer'):
        raise ValueError('花重楼场次或单人范围不符')
    for key in ('round', 'serial', 'cycle', 'visit', 'schedule_index'):
        if type(state[key]) is not int or state[key] < 0:
            raise ValueError('花重楼计数非法 ' + key)
    if state['round'] < 1 or state['cycle'] > 3:
        raise ValueError('花重楼轮次越界')
    for key in ('heal_ms', 'explode_ms', 'mind_start_ms', 'mind_deadline_ms', 'eye_next_ms'):
        if state[key] is not None and (type(state[key]) is not int or state[key] < 0):
            raise ValueError('花重楼时刻非法 ' + key)
    if type(state['failure_latched']) is not bool or type(state['exploded']) is not bool:
        raise ValueError('花重楼终态标记非法')
    if state['failure_latched'] and state['phase'] not in ('failed', 'closed'):
        raise ValueError('本体死亡失败不得恢复')
    if (state['mind_start_ms'] is None) != (state['mind_deadline_ms'] is None):
        raise ValueError('心境开始与截止不成对')
    if state['mind_start_ms'] is not None and (state['phase'] != 'wave'
            or state['mind_deadline_ms']-state['mind_start_ms'] != rules()['mind_ms']):
        raise ValueError('心境60秒不符')
    if type(state['commands']) is not list or len(state['commands']) != len(set(state['commands'])):
        raise ValueError('花重楼操作回执重复')
    if type(state['nodes']) is not dict or type(state['casts']) is not list:
        raise ValueError('花重楼单位或读条字段非法')
    for key, node in state['nodes'].items():
        if (node['kind'] not in ('clone', 'shade', 'eye') or key != node['key']
                or str(node['actor']) not in context['hp'] or str(node['template']) not in resources()['npcs']):
            raise ValueError('花重楼附属血池或原模板不符')
        for field in ('position', 'wire'):
            p = node[field]
            if len(p) != 4 or not all(type(v) in (int, float) and math.isfinite(v) for v in p):
                raise ValueError('花重楼地形字段不符')
    for cast in state['casts']:
        if (set(cast) != {'key', 'kind', 'skill', 'aim_ms', 'due_ms', 'origin', 'direction', 'point'}
                or cast['kind'] not in ('lightning', 'strip') or cast['due_ms'] < cast['aim_ms']):
            raise ValueError('花重楼已锁向读条不符')


def current(runtime):
    value = getattr(runtime, 'document_mechanics', None)
    return value if type(value) is HuaManLou else None


def damage_nodes():
    result = {}
    for skill in [rules()['lightning_skill'], *rules()['strip_skills']]:
        row = resources()['skills'][str(skill)]
        f = row['fields']
        result[str(skill)] = dict(id=skill, fields={key: f[key] for key in (
            'm_eLifeDamageType', 'm_nLifeDamageValue', 'm_fLifeDamageFactor', 'm_fLifeDamageParam', 'm_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory'+str(i)] for i in range(1,5)],
            original_row_sha256=row['sha256'], source='original HuaManLou hazard row')
    return result


@dataclass(frozen=True)
class HuaHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = ''
    key: str = ''
    connected: bool = True

    @property
    def receipt(self):
        return f'huamanlou:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.key}'

    def validate(self):
        m = self.controller
        if (not m.active() or self.source is None or self.source['hp'][0] <= 0
                or m.token != self.token or m.saved['round'] != self.round or m.saved['serial'] != self.serial):
            raise ValueError('花重楼来袭场次或来源已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.ordinary_skill:
            caster, data = r._npc(self.source), r._npc_data()
            selection = data['nodes'][str(self.ordinary_skill)]['selection']
            # impact已按锁点圆/锁向长条捕获命中；标量报价不可改用首领中心重判。
            selection['distanceMax'] = max(selection['distanceMax'],
                math.dist(caster.position[:3], defender.position[:3]))
            plan = quote_npc_attack(self.ordinary_skill, caster, defender, policy=POLICY,
                rng=r.rng, catalog_data=data, aggregate_combo=False, incoming=incoming,
                incoming_modifiers=incoming_modifiers, now=self.at)
        else:
            plan = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan['notes'] = ['花重楼文档自爆LOCAL固定100000，或已捕获几何外零伤；职业防御沿原安装链。']
        plan.update(document_receipt=self.receipt, huamanlou_kind=self.kind, connected=self.connected)
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('花重楼来袭缺少同Store回执')


class HuaManLou:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('花重楼原模板不符')
        self.pending = self.issued = self.command = None
        self.read = self.read_signature = None
        self.nodes, self.ground = {}, {}
        self.ground_query = None
        self.ground_cycle = None
        self.history = []
        self.closed = self.failed = False

    @property
    def saved(self):
        return self.r.context['huamanlou']

    @property
    def token(self):
        return self.saved['token']

    def at_ms(self, at=None):
        return round((self.r.clock() if at is None else at)*1000)

    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.r.store.state.powers[0][0] > 0)

    def alive_clones(self, context=None):
        context = self.r.context if context is None else context
        return [n for n in context['huamanlou']['nodes'].values()
                if n['kind']=='clone' and context['hp'][str(n['actor'])][0] > 0]

    def expired(self):
        if not self.active():
            return False
        s, at = self.saved, self.at_ms()
        return (s['failure_latched'] or s['mind_deadline_ms'] is not None and at >= s['mind_deadline_ms']
            or s['explode_ms'] is not None and at >= s['explode_ms'] and bool(self.alive_clones()))

    def project(self, npc):
        s = self.saved
        if npc.actor_id == self.boss['actor']:
            floor = npc.hp
            if s['phase']=='outer':
                floor = (npc.max_hp*rules()['thresholds'][s['cycle']]+99)//100
            elif s['phase']=='eye':
                floor = 0
            return replace(npc, hp_floor=floor, enemy=s['phase'] not in ('rescued','failed','closed'))
        node = self.nodes.get(npc.actor_id)
        if node is None:
            return npc
        spec = s['nodes'][node['key']]
        enemy = self.node_enabled(spec)
        floor = 0
        if spec['kind']=='shade':
            floor = (npc.max_hp*rules()['shade_floors'][s['cycle']-1]+99)//100
        multiplier = npc.hp_damage_multiplier
        mark = 'huamanlou-mind-fivefold'
        if mark in npc.adapter_notes:
            multiplier /= rules()['mind_multiplier']
        notes = tuple(n for n in npc.adapter_notes if n != mark)
        if spec['kind']=='clone' and s['mind_deadline_ms'] is not None:
            multiplier *= rules()['mind_multiplier']
            notes += (mark,)
        return replace(npc, hp_floor=floor, enemy=enemy, visible=node['visible'],
                       hp_damage_multiplier=multiplier, adapter_notes=notes)

    def node_enabled(self, spec):
        s = self.saved
        if spec['kind']=='eye':
            return s['phase']=='eye'
        return s['phase']=='wave' and (spec['kind']=='clone' or s['mind_deadline_ms'] is not None)

    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('huamanlou_pending')

    def prepare_stage(self, draft, *, resetting=False, rng=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        s = context['huamanlou']
        hp = context['hp'][str(self.boss['actor'])]
        # stage_hits已应用本批全部目标HP。本体失败先于血瞳救援且永不回转。
        if hp[0] <= 0 or s['failure_latched']:
            if hp[0] <= 0 and self.boss['actor'] not in context['dead']:
                context['dead'].append(self.boss['actor'])
            s.update(failure_latched=True, phase='failed', mind_start_ms=None, mind_deadline_ms=None, casts=[])
            return
        if draft.powers[0][0] <= 0:
            s.update(phase='closed', mind_start_ms=None, mind_deadline_ms=None, casts=[])
            return
        if s['phase']=='outer' and hp[0]*100 <= hp[1]*rules()['thresholds'][s['cycle']]:
            s['phase']='wave_ready'
        elif s['phase']=='wave':
            shade = s['nodes']['shade']
            current_hp, maximum = context['hp'][str(shade['actor'])]
            floor = (maximum*rules()['shade_floors'][s['cycle']-1]+99)//100
            if not self.alive_clones(context) and current_hp <= floor:
                s.update(phase='eye_ready' if s['cycle']==3 else 'outer', mind_start_ms=None,
                    mind_deadline_ms=None, explode_ms=None, heal_ms=None, casts=[])
        elif s['phase']=='eye' and context['hp'][str(s['nodes']['eye']['actor'])][0] == 0:
            s.update(phase='rescued', eye_next_ms=None)
            from native_dungeon_units import prepare_death
            prepare_death(self.r, draft, self.boss, self.r.rng if rng is None else rng,
                          at=int(self.r.store.wall_clock()))

    def store_committed(self):
        return None

    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('花重楼已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()

    def retry(self):
        p = self.pending
        if (self.r.store.state is not p['before'] or self.saved['serial'] != p['serial']
                or self.token != p['token'] or self.saved['round'] != p['round'] or vars(p['draft']) != p['content']):
            raise ValueError('花重楼原before/draft/完整内容已变化')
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
            raise ValueError('花重楼安装尾段未提交原draft')
        if p['hit'] is not None:
            hit, plan = p['hit'], p['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, key=hit.key, at=hit.at, committed_at=self.r.clock(),
                connected=hit.connected, damage=plan['damage'], hp_before=plan['expected_hp'], hp_after=plan['new_hp'])
            self.history.append(row)
            self.r.emit('huamanlou_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is p:
            self.pending = None
        self.issued = None
        if not self.closed:
            self.sync_nodes()
        return packets

    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('花重楼原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('花重楼原玩家阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')

    def marker(self, kind, change, install=None):
        at = self.at_ms()
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        s = draft.travel['instance']['huamanlou']
        receipt = f'huamanlou:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context = draft.travel['instance']
        context['casts'] = (context['casts']+[receipt])[-256:]
        s['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.sync_nodes()
            self.r.emit('huamanlou_marker_committed', marker_kind=kind, receipt=receipt, phase=self.saved['phase'],
                cycle=self.saved['cycle'], captured_ms=at, deadline_ms=self.saved['mind_deadline_ms'])
            return [] if install is None else install()
        return self.seal(draft, finish, kind=kind)

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        context = draft.travel['instance']
        s = context['huamanlou']
        s['serial'] += 1
        if hit.kind=='explosion':
            s.update(exploded=True, explode_ms=None)
            for node in s['nodes'].values():
                if node['kind']=='clone':
                    context['hp'][str(node['actor'])][0] = 0
        else:
            s['casts'] = [cast for cast in s['casts'] if cast['key'] != hit.key]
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

    def ground_points(self):
        s = self.saved
        cycle = s['cycle']+1 if s['phase']=='wave_ready' else s['cycle']
        x,y,_,layer = self.boss['spawn_physical']
        points = []
        if s['phase']=='wave_ready':
            count = rules()['clone_counts'][str(self.r.context['map_id'])][cycle-1]
            for i in range(count):
                angle = math.tau*i/count
                points.append(dict(key=f'clone:{i}', x=round(x+rules()['clone_radius_cm']*math.cos(angle)),
                    y=round(y+rules()['clone_radius_cm']*math.sin(angle)), layer=layer))
            dx,dy = rules()['shade_offset_cm']
            points.append(dict(key='shade', x=round(x+dx), y=round(y+dy), layer=layer))
        else:
            dx,dy = rules()['eye_offset_cm']
            points.append(dict(key='eye', x=round(x+dx), y=round(y+dy), layer=layer))
        return points

    def poll_ground(self):
        key = (self.saved['phase'], self.saved['cycle'])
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
            raise ValueError('花重楼地形场景不符')
        values = {row['key']:row for row in answer['points']}
        ground = {}
        for point in points:
            row = values[point['key']]
            if not row['ok']:
                return
            if ((row['x'],row['y']) != (point['x'],point['y'])
                    or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('花重楼地形坐标不符')
            ground[point['key']] = dict(position=[row['x'],row['y'],row['physical_z'],point['layer']],
                wire=[row['x'],row['y'],round(row['wire_z']),point['layer']])
        self.ground = ground

    def add_node(self, draft, key, kind, template, cycle):
        context = draft.travel['instance']
        identity = f'{self.r.instance}:{self.token}:{self.saved["round"]}:{cycle}:{key}'
        actor = (2<<48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
        attrs = resources()['npcs'][str(template)]['attributes']
        maximum = int(attrs['nMAX_HP'])
        context['huamanlou']['nodes'][key] = dict(key=key, kind=kind, template=template, actor=actor,
            **copy.deepcopy(self.ground[key]))
        context['hp'][str(actor)] = [maximum,maximum]

    def start_nodes(self):
        at = self.at_ms()
        phase = self.saved['phase']
        def change(draft):
            context = draft.travel['instance']
            s = context['huamanlou']
            retired = [v['actor'] for v in s['nodes'].values() if v['kind']=='clone']
            for actor in retired:
                context['hp'].pop(str(actor))
            context['dead'] = [actor for actor in context['dead'] if actor not in retired]
            s['nodes'] = {k:v for k,v in s['nodes'].items() if v['kind']!='clone'}
            base = resources()['bosses'][str(context['map_id'])]
            if phase=='wave_ready':
                s['cycle'] += 1
                s.update(phase='wave', heal_ms=at+rules()['heal_period_ms'], exploded=False,
                    explode_ms=at+rules()['explosion_ms'] if context['map_id']==11625 else None)
                count = rules()['clone_counts'][str(context['map_id'])][s['cycle']-1]
                for i in range(count):
                    self.add_node(draft, f'clone:{i}', 'clone', base+3+i, s['cycle'])
                if 'shade' not in s['nodes']:
                    self.add_node(draft, 'shade', 'shade', base+1, 0)
            else:
                s.update(phase='eye', eye_next_ms=at+rules()['eye_drain_period_ms'])
                self.add_node(draft, 'eye', 'eye', base+2, 0)
        return self.marker('spawn_wave' if phase=='wave_ready' else 'spawn_eye', change, self.refresh_nodes)

    def node(self, spec):
        attrs = resources()['npcs'][str(spec['template'])]['attributes']
        hp = tuple(self.r.context['hp'][str(spec['actor'])])
        dp = int(attrs['nMAX_DINGLI'])
        row = dict(boss_id=3, template_id=spec['template'], name=attrs['szName'], level=int(attrs['nLevel']),
            max_hp=hp[1], skills=[], position=dict(zip(('x','y','z','layer'),spec['wire'])),
            original_definition=dict(attributes=copy.deepcopy(attrs)))
        return dict(actor=spec['actor'], key=spec['key'], row=row, hp=hp, dingli=(dp,dp),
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
                node['enemy'] = self.node_enabled(spec) and node['hp'][0] > 0

    def refresh_nodes(self):
        packets = []
        specs = {s['actor']:s for s in self.saved['nodes'].values()}
        for actor,node in list(self.nodes.items()):
            if actor not in specs:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
                del self.nodes[actor]
                if self.r.dungeon_units.pop(actor) is not node:
                    raise ValueError('花重楼registry换代')
        for actor,spec in specs.items():
            if actor not in self.nodes:
                self.nodes[actor] = self.r.dungeon_units[actor] = self.node(spec)
            node = self.nodes[actor]
            visible = self.node_enabled(spec) and node['hp'][0] > 0
            if visible and not node['visible']:
                row = node['row']
                attrs = row['original_definition']['attributes']
                packets.extend([build_npc_spawn(NpcSpawn(actor,row['template_id'],*node['wire'][:3],
                    layer=node['wire'][3], name=row['name'], level=row['level'], hp=node['hp'],
                    camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))),
                    build_unit_powers(actor,hp=node['hp'],dingli=node['dingli'])])
            elif not visible and node['visible']:
                packets.append(build_npc_leave(actor))
            node['visible'] = visible
            node['enemy'] = visible
        return packets

    def schedule(self):
        rows = []
        for group,offset in enumerate(rules()['lightning_elapsed_ms']):
            rows.extend((offset+delay,'lightning',rules()['lightning_skill'],f'lightning:{group}:{i}')
                for i,delay in enumerate(rules()['lightning_offsets_ms']))
        for group,offset in enumerate(rules()['strip_elapsed_ms']):
            rows.extend((offset+delay,'strip',skill,f'strip:{group}:{i}')
                for i,(delay,skill) in enumerate(zip(rules()['strip_offsets_ms'],rules()['strip_skills'])))
        return sorted(rows)

    def aim(self, row, point):
        offset,kind,skill,key = row
        at = self.at_ms()
        origin = self.saved['nodes']['shade']['position']
        direction = math.atan2(point[1]-origin[1],point[0]-origin[0])
        due = at+round(resources()['skills'][str(skill)]['fields']['m_fCastLength'])
        cast = dict(key=f'{self.saved["visit"]}:{key}', kind=kind, skill=skill, aim_ms=at, due_ms=due,
            origin=list(origin), direction=direction, point=list(point))
        def change(draft):
            s = draft.travel['instance']['huamanlou']
            s['casts'].append(cast)
            s['schedule_index'] += 1
        return self.marker('aim_'+kind, change,
            lambda: self.r._notice('落梅引锁点。' if kind=='lightning' else '飞花穿叶锁向。'))

    def impact(self, cast, point):
        field = resources()['skills'][str(cast['skill'])]['fields']
        anchor = cast['point'] if cast['kind']=='lightning' else cast['origin']
        dx,dy = point[0]-anchor[0],point[1]-anchor[1]
        connected = point[3]==anchor[3] and abs(point[2]-anchor[2]) <= rules()['hazard_height_cm']
        if cast['kind']=='lightning':
            connected = connected and math.hypot(dx,dy) <= field['m_fSelectRange']
        else:
            c,s = math.cos(cast['direction']), math.sin(cast['direction'])
            connected = connected and 0 <= dx*c+dy*s <= field['m_fSelectRange'] and abs(-dx*s+dy*c) <= field['m_fSelectWide']/2
        return self.issue(cast['kind'],cast['key'],point,skill=cast['skill'],connected=connected,
                          source=self.nodes[self.saved['nodes']['shade']['actor']])

    def issue(self, kind, key, point, *, skill=270912, connected=True, source=None):
        source = self.boss if source is None else source
        hit = HuaHit(self,self.saved['serial'],(source['actor'],),tuple(point),
            rules()['explosion_damage'] if kind=='explosion' else 0,
            skill_id=skill,source_actor=source['actor'],ordinary_skill=skill if connected and kind!='explosion' else 0,
            at=self.r.clock(),token=self.token,round=self.saved['round'],kind=kind,key=key,connected=connected)
        from native_juezhi_event_read import capture
        capture(self,hit)
        self.issued = hit
        return self.r._attack(hit.position,environment=hit)

    def cancel_uncommitted(self):
        if self.pending is not None:
            if self.r.store.state is not self.pending['before']:
                raise ValueError('花重楼截止不能撤销已提交尾段')
            self.pending = None
        self.issued = None
        self.read = self.read_signature = None
        self.r.c.active[0].entry_skills.cancel('huamanlou_deadline')
        if self.command is not None:
            self.finish_command(self.command,'rejected','心境操作已取消。')
        return self.r._clear_casts()

    def fail(self):
        from native_dungeon_failure import prepare,commit
        at = self.r.clock()
        def stage(draft):
            s = draft.travel['instance']['huamanlou']
            s.update(phase='failed',failure_latched=True,mind_start_ms=None,mind_deadline_ms=None,casts=[])
            s['serial'] += 1
        proposal = prepare(self.r,self,f'huamanlou:{self.token}:{self.saved["round"]}:failure',
            '花重楼本体死亡，救援失败',stage=stage)
        def finish():
            return commit(proposal,at=at)+self.cleanup()
        return self.seal(proposal['draft'],finish,kind='failure')

    def poll_deadline(self):
        if self.pending is not None and self.pending['kind'] in ('failure','mind_exit','explosion'):
            return self.retry()
        if not self.expired():
            return []
        if self.issued is not None and self.issued.kind=='explosion':
            return self.r._attack(self.issued.position,environment=self.issued)
        packets = self.cancel_uncommitted()
        s = self.saved
        if s['failure_latched']:
            return packets+self.fail()
        if s['mind_deadline_ms'] is not None and self.at_ms() >= s['mind_deadline_ms']:
            def change(draft):
                draft.travel['instance']['huamanlou'].update(mind_start_ms=None,mind_deadline_ms=None,casts=[])
            return packets+self.marker('mind_exit',change,self.refresh_nodes)
        sample = self.r._sample()
        if sample is None:
            return packets
        return packets+self.issue('explosion',str(s['cycle']),sample[0])

    def operations(self):
        ready = self.active() and self.saved['phase']=='wave' and self.saved['mind_deadline_ms'] is None and not self.expired()
        return [dict(id='huamanlou_enter',label='进入花藏心境（单人）',enabled=ready and self.pending is None and self.command is None)]

    def snapshot(self):
        return dict(kind='wanmei_huamanlou',**copy.deepcopy(self.saved),title='花重楼',
            pending=self.pending is not None,operations=self.operations(),mode='LOCAL_solo',shared_verified=False,
            text='清理玄音，进入心境攻击血煞。红玉阶段保护本体并击败血瞳。',unfinished=resources()['unfinished'])

    def enqueue(self,command):
        if (not self.active() or self.command is not None or self.pending is not None or self.issued is not None
                or command['mechanic_token']!=self.token or command['mechanic_round']!=self.saved['round']):
            raise ValueError('花重楼场次已变化或正在提交')
        self.command = copy.deepcopy(command)

    def finish_command(self,command,status,message):
        portal = self.r.c.portal
        with portal.lock:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'],status=status,message=message)
        self.command = None

    def command_poll(self):
        command = self.command
        if command['command_id'] in self.saved['commands']:
            self.finish_command(command,'executed','本次操作已保存。')
            return []
        if command['operation']!='huamanlou_enter' or self.saved['phase']!='wave' or self.saved['mind_deadline_ms'] is not None:
            self.finish_command(command,'rejected','当前阶段不能进入心境。')
            return []
        at = self.at_ms()
        def change(draft):
            s = draft.travel['instance']['huamanlou']
            s.update(mind_start_ms=at,mind_deadline_ms=at+rules()['mind_ms'],visit=s['visit']+1,schedule_index=0,casts=[])
            s['commands'].append(command['command_id'])
        def install():
            self.finish_command(command,'executed','已进入60秒心境。')
            return self.refresh_nodes()
        return self.marker('mind_enter',change,install)

    def poll(self):
        if self.expired():
            return self.poll_deadline()
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        if self.saved['phase']=='rescued':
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
        if self.boss['aggro'] and math.dist(point[:3],self.boss['spawn_physical'][:3]) > leash:
            return self.r._reset_leash(point)
        packets = self.refresh_nodes()
        if self.issued is not None:
            return packets+self.r._attack(self.issued.position,environment=self.issued)
        if self.command is not None:
            return packets+self.command_poll()
        s,at = self.saved,self.at_ms()
        if s['phase'] in ('wave_ready','eye_ready'):
            self.poll_ground()
            return packets+(self.start_nodes() if self.ground else [])
        if s['phase']=='eye' and at >= s['eye_next_ms']:
            def drain(draft):
                context = draft.travel['instance']
                hp = context['hp'][str(self.boss['actor'])]
                hp[0] = max(0,hp[0]-max(1,hp[1]//rules()['eye_drain_divisor']))
                context['huamanlou']['eye_next_ms'] += rules()['eye_drain_period_ms']
            return packets+self.marker('eye_drain',drain,
                lambda:[build_unit_powers(self.boss['actor'],hp=self.boss['hp'])])
        if s['phase']!='wave':
            return packets
        events = [(s['heal_ms'],'heal',None)]
        if s['mind_start_ms'] is not None:
            schedule = self.schedule()
            if s['schedule_index'] < len(schedule):
                row = schedule[s['schedule_index']]
                events.append((s['mind_start_ms']+row[0],'aim',row))
            events.extend((cast['due_ms'],'impact',cast) for cast in s['casts'])
        due,kind,event = min(events,key=lambda item:(item[0],item[1]))
        if at < due:
            return packets
        if kind=='aim':
            return packets+self.aim(event,point)
        if kind=='impact':
            return packets+self.impact(event,point)
        def heal(draft):
            context = draft.travel['instance']
            state = context['huamanlou']
            hp = context['hp'][str(state['nodes']['shade']['actor'])]
            if hp[0] > 0:
                hp[0] = min(hp[1],hp[0]+len(self.alive_clones(context))*max(1,hp[1]//rules()['heal_divisor']))
            state['heal_ms'] += rules()['heal_period_ms']
        return packets+self.marker('heal',heal,lambda:[build_unit_powers(
            self.saved['nodes']['shade']['actor'],hp=tuple(self.r.context['hp'][str(self.saved['nodes']['shade']['actor'])]))])

    def reject_cast(self,skill):
        if self.pending is not None:
            return '花重楼正在重试原Store提案'
        if self.expired() or self.saved['phase'] in ('rescued','failed','closed'):
            return '花重楼截止或终态正在结算'
        return None

    def cleanup(self, *, send_leave=True):
        if self.ground_query is not None:
            self.r.terrain.cancel_height(self.ground_query)
            self.ground_query = None
        self.ground.clear()
        if self.command is not None:
            self.finish_command(self.command,'rejected','花重楼场次已结束。')
        packets = []
        for actor,node in self.nodes.items():
            if self.r.dungeon_units.pop(actor) is not node:
                raise ValueError('花重楼清理registry身份不符')
            if node['visible']:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.nodes.clear()
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('huamanlou_cleanup')
        return packets if send_leave else []
