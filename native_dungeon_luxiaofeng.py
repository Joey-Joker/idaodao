"""陆栖梧单人心有灵犀、诗词、花灯与信任。"""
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
from native_dungeon_solo_link import SoloLink, validate_pair
from native_dungeon_packets import build_unit_powers
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave

MAPS = (11624, 11625)
PHASES = ('fight1', 'poetry_ready', 'poetry', 'fight2', 'lantern_ready', 'lantern', 'released', 'closed')
FIELDS = {'token', 'round', 'serial', 'phase', 'started_ms', 'next_ms', 'deadline_ms',
          'trust', 'poetry_cycle', 'books', 'answered', 'lantern_round', 'lantern_success',
          'used', 'carried', 'remaining', 'command_ms', 'commands', 'link_mode'}


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/wanmei_luxiaofeng.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    value = json.loads((Path(__file__).parent / 'static/dungeons/wanmei_luxiaofeng_rules.json').read_bytes())
    return {key: row['value'] for key, row in value['rules'].items()}


def reset_draft(draft):
    context = draft.travel['instance']
    prior = context.get('luxiaofeng')
    if prior is not None:
        # 原_spawn可能已清registry血池，死亡cleanup后的旧存档则仍携带书案血池。
        for book in prior['books'].values():
            context['hp'].pop(str(book['actor']), None)
    context['luxiaofeng'] = dict(token=uuid.uuid4().hex, round=1 if prior is None else prior['round'] + 1,
        serial=0, phase='fight1', started_ms=None, next_ms=None, deadline_ms=None,
        trust=rules()['trust_initial'], poetry_cycle=0, books={}, answered=[],
        lantern_round=0, lantern_success=0, used=[], carried=None, remaining=[],
        command_ms=None, commands=[], link_mode=rules()['link_mode'])


def validate_saved(state, context):
    if type(state) is not dict or set(state)-{'pair'} != FIELDS or context['map_id'] not in MAPS:
        raise ValueError('陆栖梧存档字段或地图不符')
    if (type(state['token']) is not str or len(state['token']) != 32 or state['phase'] not in PHASES
            or state['link_mode'] != 'solo_no_peer'):
        raise ValueError('陆栖梧场次、阶段或单人标记不符')
    validate_pair(state.get('pair'))
    for key in ('round', 'serial', 'trust', 'poetry_cycle', 'lantern_round', 'lantern_success'):
        if type(state[key]) is not int or state[key] < 0:
            raise ValueError('陆栖梧计数非法 ' + key)
    if (state['round'] < 1 or state['trust'] > rules()['trust_max']
            or state['lantern_success'] > state['lantern_round']
            or state['lantern_round'] > rules()['lantern_rounds']):
        raise ValueError('陆栖梧计数越界')
    for key in ('started_ms', 'next_ms', 'deadline_ms', 'command_ms'):
        if state[key] is not None and (type(state[key]) is not int or state[key] < 0):
            raise ValueError('陆栖梧时刻非法 ' + key)
    for key in ('answered', 'used'):
        rows = state[key]
        if (type(rows) is not list or len(rows) != len(set(rows))
                or any(type(i) is not int or not 0 <= i < 9 for i in rows)):
            raise ValueError('陆栖梧机关记录非法 ' + key)
    if (state['carried'] is not None and state['carried'] not in state['used']
            or type(state['remaining']) is not list
            or len(state['remaining']) not in (0, 2)
            or any(type(v) is not int or v < 0 for v in state['remaining'])):
        raise ValueError('陆栖梧花灯持有或池数非法')
    if (type(state['commands']) is not list or len(set(state['commands'])) != len(state['commands'])
            or any(type(v) is not str or len(v) != 32 for v in state['commands'])):
        raise ValueError('陆栖梧命令回执非法')
    if type(state['books']) is not dict:
        raise ValueError('陆栖梧书案集合非法')
    for key, book in state['books'].items():
        if (key not in tuple(str(i) for i in range(9))
                or set(book) != {'actor', 'dingli', 'position', 'wire'}
                or type(book['actor']) is not int or book['actor'] <= 0
                or not 0 <= book['dingli'][0] <= book['dingli'][1]
                or str(book['actor']) not in context['hp']):
            raise ValueError('陆栖梧书案原血池或定力不符')
        for field in ('position', 'wire'):
            point = book[field]
            if (len(point) != 4 or not all(type(v) in (int, float) and math.isfinite(v) for v in point[:3])
                    or type(point[3]) is not int or not 0 <= point[3] <= 255):
                raise ValueError('陆栖梧书案地形不符')
    if state['phase'] in ('poetry', 'lantern') and state['deadline_ms'] is None:
        raise ValueError('陆栖梧机关缺少截止')
    if state['phase'] == 'released' and (state['lantern_round'] != 2 or state['lantern_success'] < 1):
        raise ValueError('陆栖梧终杀缺少花灯完成依据')


def current(runtime):
    mechanic = getattr(runtime, 'document_mechanics', None)
    return mechanic if type(mechanic) is LuXiaoFeng else None


def damage_nodes():
    row = resources()['skills'][str(rules()['basic_skill'])]
    f = row['fields']
    skill = f['m_nSkillID']
    return {str(skill): dict(id=skill, fields={key: f[key] for key in (
        'm_eLifeDamageType', 'm_nLifeDamageValue', 'm_fLifeDamageFactor', 'm_fLifeDamageParam', 'm_fGongLiDamageFactor')},
        selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
            range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
        declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
        behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
        fixed_categories=[f['m_nCategory' + str(i)] for i in range(1, 5)],
        original_row_sha256=row['sha256'], source='original LuXiWu basic damage row')}


@dataclass(frozen=True)
class LuHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = 'basic'
    connected: bool = True
    pair_after: dict = None
    origin: tuple = ()

    @property
    def receipt(self):
        return f'luxiaofeng:{self.token}:{self.round}:{self.serial}:{self.kind}'

    def validate(self):
        m = self.controller
        if (not m.active() or self.source is not m.boss or m.token != self.token
                or m.saved['round'] != self.round or m.saved['serial'] != self.serial):
            raise ValueError('陆栖梧来袭原场次已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.pair_after is not None:
            plan = HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan.update(document_receipt=self.receipt,luxiaofeng_kind=self.kind)
            return plan
        plan = quote_npc_attack(self.ordinary_skill, r._npc(self.source), defender, policy=POLICY,
            rng=r.rng, catalog_data=r._npc_data(), aggregate_combo=False, incoming=incoming,
            incoming_modifiers=incoming_modifiers, now=self.at)
        plan.update(document_receipt=self.receipt, luxiaofeng_kind=self.kind)
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('陆栖梧来袭缺少同Store回执')


class LuXiaoFeng:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('陆栖梧原模板不符')
        self.pending = self.issued = self.command = None
        self.read = self.read_signature = None
        self.ground_query = None
        self.ground = {}
        self.nodes = {}
        self.history = []
        self.closed = self.failed = False
        self.link = SoloLink(self,'luxiaofeng',LuHit,270024,(0,300),rules()['link_ms'])

    @property
    def saved(self):
        return self.r.context['luxiaofeng']

    @property
    def token(self):
        return self.saved['token']

    def at_ms(self, at=None):
        return round((self.r.clock() if at is None else at) * 1000)

    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0)

    def expired(self):
        return (self.active() and (self.saved['trust'] == 0 or
            self.saved['deadline_ms'] is not None and self.at_ms() >= self.saved['deadline_ms']))

    def project(self, combatant):
        state = self.saved
        if combatant.actor_id == self.boss['actor']:
            if state['phase'] == 'fight1':
                floor = (combatant.max_hp * rules()['poetry_percent'] + 99) // 100
            elif state['phase'] == 'fight2':
                floor = (combatant.max_hp * rules()['lantern_percent'] + 99) // 100
            elif state['phase'] in ('released', 'closed'):
                floor = 0
            else:
                floor = combatant.hp
            return replace(combatant, hp_floor=floor)
        if combatant.actor_id in self.nodes:
            node = self.nodes[combatant.actor_id]
            return replace(combatant, hp_floor=combatant.hp, enemy=node['enemy'], visible=node['visible'])
        return combatant

    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('luxiaofeng_pending')

    def prepare_books(self, draft, changes):
        self.validate_store(draft)
        state = draft.travel['instance']['luxiaofeng']
        if state['phase'] != 'poetry':
            return
        if self.expired():
            raise DamageRejected('luxiaofeng_deadline')
        correct = rules()['correct_desks']
        for index, book in state['books'].items():
            actor, number = book['actor'], int(index)
            if actor not in changes or number in state['answered']:
                continue
            value = list(changes[actor])
            if value[1] != book['dingli'][1] or not 0 <= value[0] <= value[1]:
                raise ValueError('陆栖梧书案定力报价不符')
            before = book['dingli'][0]
            book['dingli'] = value
            if before > 0 and value[0] == 0:
                state['answered'].append(number)
                delta = rules()['correct_trust'] if number in correct else -rules()['failure_trust']
                if state['trust'] > 0:
                    state['trust'] = max(0, min(rules()['trust_max'], state['trust'] + delta))
        if state['trust'] > 0 and set(correct) <= set(state['answered']):
            state.update(phase='fight2', deadline_ms=None)

    def prepare_quoted_books(self, draft, primary, action=None):
        changes = dict(primary)
        if action is not None:
            for quote in action.quotes:
                changes[quote['target']] = tuple(quote['damage_plan']['new_dingli'])
            for patch in action.primitive.targets:
                if 'dingli' in patch.changes:
                    changes[patch.target.actor] = tuple(patch.changes['dingli'])
        self.prepare_books(draft, changes)

    def prepare_stage(self, draft, *, resetting=False):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        state = context['luxiaofeng']
        hp, previous = context['hp'][str(self.boss['actor'])], self.r.context['hp'][str(self.boss['actor'])]
        from native_career_action_read import now
        at = self.at_ms(now(self.r))
        if state['started_ms'] is None and hp[0] < previous[0]:
            state.update(started_ms=at, next_ms=at + rules()['basic_interval_ms'])
        if draft.powers[0][0] <= 0 or hp[0] <= 0:
            state.update(phase='closed', deadline_ms=None, carried=None)
            state.pop('pair',None)
        # pair 未出现代表尚未牵线，满20秒后保留 None，后续补伤不会重开。
        elif (state['phase']=='fight1' and 'pair' in state and state['pair'] is None
              and hp[0] * 100 <= hp[1] * rules()['poetry_percent']):
            state.update(phase='poetry_ready', trust=min(rules()['trust_max'], state['trust'] + rules()['fight_one_trust']))
        elif state['phase'] == 'fight2' and hp[0] * 100 <= hp[1] * rules()['lantern_percent']:
            state.update(phase='lantern_ready', trust=min(rules()['trust_max'], state['trust'] + rules()['fight_two_trust']))

    def store_committed(self):
        return None

    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('陆栖梧已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()

    def retry(self):
        pending = self.pending
        if (self.r.store.state is not pending['before'] or self.saved['serial'] != pending['serial']
                or self.token != pending['token'] or self.saved['round'] != pending['round']
                or vars(pending['draft']) != pending['content']):
            raise ValueError('陆栖梧原before/draft/完整内容已变化')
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
            raise ValueError('陆栖梧安装尾段未提交原draft')
        if pending['hit'] is not None:
            hit, plan = pending['hit'], pending['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, at=hit.at, committed_at=self.r.clock(),
                       damage=plan['damage'], hp_before=plan['expected_hp'], hp_after=plan['new_hp'])
            self.history.append(row)
            self.r.emit('luxiaofeng_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is pending:
            self.pending = None
        self.issued = None
        self.sync_books()
        if not self.closed:packets.extend(self.link.sync(pending['kind']))
        return packets

    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('陆栖梧原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('陆栖梧原玩家阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')

    def marker(self, kind, change, install=None):
        captured_ms = self.at_ms()
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        state = draft.travel['instance']['luxiaofeng']
        receipt = f'luxiaofeng:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context = draft.travel['instance']
        context['casts'] = (context['casts'] + [receipt])[-256:]
        state['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.r.emit('luxiaofeng_marker_committed', marker_kind=kind, receipt=receipt, phase=self.saved['phase'],
                        trust=self.saved['trust'], serial=self.saved['serial'],
                        captured_ms=captured_ms, deadline_ms=self.saved['deadline_ms'])
            return [] if install is None else install()
        return self.seal(draft, finish, kind=kind)

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        state = draft.travel['instance']['luxiaofeng']
        state['serial'] += 1
        if hit.pair_after is None:state['next_ms'] = self.at_ms(hit.at) + rules()['basic_interval_ms']
        else:state['pair'] = hit.pair_after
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
        if self.ground:
            return
        rows = resources()['placements'][str(self.r.context['map_id'])]
        layer = self.boss['physical'][3]
        points = [dict(key=f'{kind}:{i}', x=int(row['PosX']), y=int(row['PosY']), layer=layer)
                  for kind in ('desk', 'lantern', 'pool') for i, row in enumerate(rows[kind])]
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
            raise ValueError('陆栖梧机关地面场景不符')
        answers = {row['key']: row for row in answer['points']}
        ground = {}
        for point in points:
            value = answers[point['key']]
            if not value['ok']:
                return
            if ((value['x'], value['y'], value['layer']) != (point['x'], point['y'], layer)
                    or not all(math.isfinite(value[k]) for k in ('physical_z', 'wire_z'))
                    or not 0 <= round(value['wire_z']) < 2**24):
                raise ValueError('陆栖梧机关地面坐标不符')
            ground[point['key']] = dict(position=[value['x'], value['y'], value['physical_z'], layer],
                                       wire=[value['x'], value['y'], round(value['wire_z']), layer])
        self.ground = ground

    def book_node(self, number, book):
        point = resources()['placements'][str(self.r.context['map_id'])]['desk'][number]
        template = int(point['NPCID'])
        attrs = resources()['npcs'][str(template)]['attributes']
        hp = tuple(self.r.context['hp'][str(book['actor'])])
        row = dict(boss_id=1, template_id=template, name=attrs['szName'], level=int(attrs['nLevel']),
            max_hp=hp[1], skills=[], position=dict(zip(('x', 'y', 'z', 'layer'), book['wire'])),
            original_definition=dict(attributes=copy.deepcopy(attrs)))
        return dict(actor=book['actor'], row=row, hp=hp, dingli=tuple(book['dingli']),
            physical=tuple(book['position']), wire=tuple(book['wire']), spawn_physical=tuple(book['position']),
            spawn_wire=tuple(book['wire']), visible=True, enemy=True, service=False, target_is_boss=False,
            aggro=False, phase=0, step=None, next_attack=0, last_move=self.r.clock(), skill_ready={}, skill_index=0,
            owned_facing_radians=0., owned_facing_verified=True,
            owned_facing_origin='LOCAL static direction, original XY and sampled ground')

    def retire_books(self, draft):
        context = draft.travel['instance']
        for book in context['luxiaofeng']['books'].values():
            context['hp'].pop(str(book['actor']))
        context['luxiaofeng']['books'] = {}

    def remove_books(self):
        packets = []
        for actor, node in self.nodes.items():
            if self.r.dungeon_units.get(actor) is not node:
                raise ValueError('陆栖梧书案registry身份已变化')
            self.r.dungeon_units.pop(actor)
            if node['visible']:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.nodes.clear()
        return packets

    def sync_books(self):
        state = self.saved
        for key, book in state['books'].items():
            node = self.nodes.get(book['actor'])
            if node is not None:
                node['dingli'] = tuple(book['dingli'])
                node['enemy'] = state['phase'] == 'poetry' and int(key) not in state['answered']

    def start_poetry(self):
        at = self.at_ms()
        def change(draft):
            self.retire_books(draft)
            state = draft.travel['instance']['luxiaofeng']
            state.update(phase='poetry', poetry_cycle=state['poetry_cycle'] + 1,
                         answered=[], deadline_ms=at + rules()['poetry_ms'])
            rows = resources()['placements'][str(self.r.context['map_id'])]['desk']
            for i, row in enumerate(rows):
                attrs = resources()['npcs'][row['NPCID']]['attributes']
                identity = f'{self.r.instance}:{self.token}:{state["round"]}:{state["poetry_cycle"]}:desk:{row["InstanceID"]}'
                actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
                hp, dp = int(attrs['nMAX_HP']), int(attrs['nMAX_DINGLI'])
                state['books'][str(i)] = dict(actor=actor, dingli=[dp, dp], **copy.deepcopy(self.ground[f'desk:{i}']))
                draft.travel['instance']['hp'][str(actor)] = [hp, hp]
        def install():
            packets = self.remove_books()
            for key, book in self.saved['books'].items():
                node = self.book_node(int(key), book)
                actor, row = node['actor'], node['row']
                attrs = row['original_definition']['attributes']
                self.nodes[actor] = self.r.dungeon_units[actor] = node
                packets.extend([build_npc_spawn(NpcSpawn(actor, row['template_id'], *node['wire'][:3],
                    layer=node['wire'][3], name=row['name'], level=row['level'], hp=node['hp'],
                    camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
                    build_unit_powers(actor, hp=node['hp'], dingli=node['dingli'])])
            return packets + self.r._notice('诗词35秒。单人规则正确书案为1、3、5、7、9，使用技能破定。')
        return self.marker('poetry_start', change, install)

    def start_lantern(self):
        at = self.at_ms()
        def change(draft):
            self.retire_books(draft)
            state = draft.travel['instance']['luxiaofeng']
            state.update(phase='lantern', deadline_ms=at + rules()['lantern_ms'], used=[], carried=None,
                remaining=copy.deepcopy(rules()['pool_targets'][state['lantern_round']]), command_ms=None)
        return self.marker('lantern_start', change,
            lambda: self.remove_books() + self.r._notice('每轮40秒，取灯投池，使两池剩余数均为0。'))

    def cancel_uncommitted(self):
        if self.pending is not None:
            if self.r.store.state is not self.pending['before']:
                raise ValueError('陆栖梧截止不能撤销已提交安装尾段')
            self.pending = None
        self.issued = None
        self.read = self.read_signature = None
        self.r.c.active[0].entry_skills.cancel('luxiaofeng_deadline')
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '机关截止，原操作已撤销。')
        return self.r._clear_casts()

    def fail(self, reason, change=None):
        from native_dungeon_failure import prepare, commit
        at = self.r.clock()
        def stage(draft):
            if change is not None:
                change(draft)
            self.retire_books(draft)
            state = draft.travel['instance']['luxiaofeng']
            state.update(phase='closed', deadline_ms=None, carried=None, serial=state['serial'] + 1)
            self.prepare_stage(draft)
        proposal = prepare(self.r, self, f'luxiaofeng:{self.token}:{self.saved["round"]}:failure', reason, stage=stage)
        def finish():
            return commit(proposal, at=at) + self.cleanup()
        return self.seal(proposal['draft'], finish, kind='failure')

    def finish_lantern(self, success, *, command=None):
        state = self.saved
        delta = rules()['correct_trust'] if success else -rules()['failure_trust']
        trust = max(0, min(rules()['trust_max'], state['trust'] + delta))
        count, wins = state['lantern_round'] + 1, state['lantern_success'] + int(success)
        failed = trust == 0 or count == rules()['lantern_rounds'] and wins == 0
        def change(draft):
            value = draft.travel['instance']['luxiaofeng']
            value.update(trust=trust, lantern_round=count, lantern_success=wins,
                carried=None, deadline_ms=None, phase='released' if count == rules()['lantern_rounds'] else 'lantern_ready')
            if success:
                value['remaining'] = [0, 0]
            if command is not None:
                value['commands'].append(command['command_id'])
        if failed:
            return self.cancel_uncommitted() + self.fail('信任耗尽或两轮花灯均未完成', change)
        def install():
            if command is not None:
                self.finish_command(command, 'executed', '花灯轮次已保存。')
            return self.r._notice('花灯轮次完成。' if success else '花灯本轮失败，信任减少20。')
        return self.marker('lantern_success' if success else 'lantern_failure', change, install)

    def poll_deadline(self):
        if self.pending is not None and self.pending['kind'] in ('failure', 'poetry_timeout', 'lantern_failure'):
            return self.retry()
        if self.saved['trust'] == 0:
            return self.cancel_uncommitted() + self.fail('信任耗尽')
        if not self.expired():
            return []
        packets = self.cancel_uncommitted()
        if self.saved['phase'] == 'lantern':
            return packets + self.finish_lantern(False)
        def change(draft):
            self.retire_books(draft)
            value = draft.travel['instance']['luxiaofeng']
            value.update(trust=max(0, value['trust'] - rules()['failure_trust']),
                         phase='poetry_ready', deadline_ms=None, answered=[])
        if self.saved['trust'] <= rules()['failure_trust']:
            return packets + self.fail('诗词超时，信任耗尽', change)
        return packets + self.marker('poetry_timeout', change,
            lambda: self.remove_books() + self.r._notice('诗词超时，信任减少20，重新出题。'))

    def operations(self):
        if self.saved['phase'] != 'lantern':
            return []
        ready = self.active() and self.pending is None and self.command is None and not self.expired()
        state = self.saved
        result = []
        for i, value in enumerate(rules()['pickup_values']):
            ground = self.ground.get(f'lantern:{i}')
            result.append(dict(id=f'luxiaofeng_take:{i}', label=f'取{value}点花灯',
                enabled=ready and ground is not None and state['carried'] is None and i not in state['used'],
                position=None if ground is None else ground['position'], radius=rules()['interaction_cm']))
        for i, remaining in enumerate(state['remaining']):
            ground = self.ground.get(f'pool:{i}')
            result.append(dict(id=f'luxiaofeng_put:{i}', label=f'投向池{i+1}，剩余{remaining}',
                enabled=ready and ground is not None and state['carried'] is not None and remaining > 0,
                position=None if ground is None else ground['position'], radius=rules()['interaction_cm']))
        return result

    def snapshot(self):
        state = copy.deepcopy(self.saved)
        targets = [dict(actor=book['actor'], number=int(key) + 1, correct=int(key) in rules()['correct_desks'],
            dingli=book['dingli'], position=book['position']) for key, book in state['books'].items()]
        return dict(kind='wanmei_luxiaofeng', **state, title='陆栖梧', pending=self.pending is not None,
            geometry=self.link.geometry(),text=self.link.text()+'单人诗词按标记破定。花灯取放使两池归零。信任耗尽失败。',
            operations=self.operations(), targets=targets, mode='LOCAL_solo', shared_verified=False,
            unfinished=list(resources()['unfinished']))

    def finish_command(self, command, status, message):
        portal = self.r.c.portal
        with portal.lock:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=message)
        self.command = None

    def enqueue(self, command):
        if (not self.active() or self.command is not None or self.pending is not None or self.issued is not None
                or command['mechanic_token'] != self.token or command['mechanic_round'] != self.saved['round']):
            raise ValueError('陆栖梧机关场次已变化或正在提交')
        self.command = copy.deepcopy(command)

    def command_poll(self):
        command, state = self.command, self.saved
        cid = command['command_id']
        if cid in state['commands']:
            self.finish_command(command, 'executed', '该操作已经提交。')
            return []
        operation = next((row for row in self.operations() if row['id'] == command['operation']), None)
        sample = self.r._sample()
        if sample is None:
            return []
        valid = operation is not None and operation['position'] is not None
        if valid:
            point, target = sample[0], operation['position']
            valid = (point[3] == target[3] and math.dist(point[:2], target[:2]) <= operation['radius']
                and abs(point[2] - target[2]) <= rules()['interaction_height_cm']
                and (state['command_ms'] is None or self.at_ms() >= state['command_ms'] + rules()['carry_cooldown_ms']))
        number = int(operation['id'].split(':')[1]) if operation is not None else 0
        take = command['operation'].startswith('luxiaofeng_take:')
        if take:
            valid = valid and state['carried'] is None and number not in state['used']
        else:
            if valid:
                valid = state['carried'] is not None and state['remaining'][number] > 0
        if not valid:
            self.finish_command(command, 'rejected', '机关阶段、位置、冷却或持有物不符。')
            return []
        if not take:
            amount = rules()['pickup_values'][state['carried']]
            if amount > state['remaining'][number]:
                return self.finish_lantern(False, command=command)
            if amount == state['remaining'][number] and state['remaining'][1-number] == 0:
                return self.finish_lantern(True, command=command)
        at = self.at_ms()
        def change(draft):
            value = draft.travel['instance']['luxiaofeng']
            value['commands'].append(cid)
            value['command_ms'] = at
            if take:
                value['used'].append(number)
                value['carried'] = number
            else:
                value['remaining'][number] -= amount
                value['carried'] = None
        return self.marker('lantern_take' if take else 'lantern_put', change,
            lambda: (self.finish_command(command, 'executed', '花灯操作已保存。') or []))

    def poll(self):
        if self.active() and self.expired():
            return self.poll_deadline()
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
            return self.r._attack(self.issued.position, environment=self.issued)
        if self.command is not None:
            return self.command_poll()
        phase = self.saved['phase']
        if phase=='fight1' and self.saved['started_ms'] is not None:
            result = self.link.poll(sample)
            if result is not None:return result
        if phase == 'poetry_ready' and self.ground:
            return self.start_poetry()
        if phase == 'lantern_ready' and self.ground:
            return self.start_lantern()
        if phase != 'poetry' and self.saved['books']:
            return self.marker('retire_books', self.retire_books, self.remove_books)
        if phase not in ('fight1', 'fight2', 'released') or self.saved['next_ms'] is None:
            return []
        maximum = damage_nodes()[str(rules()['basic_skill'])]['selection']['distanceMax']
        if self.at_ms() < self.saved['next_ms'] or math.dist(point[:3], self.boss['physical'][:3]) > maximum:
            return []
        hit = LuHit(self, self.saved['serial'], (self.boss['actor'],), tuple(point), 0,
            skill_id=rules()['basic_skill'], source_actor=self.boss['actor'], ordinary_skill=rules()['basic_skill'],
            at=self.r.clock(), token=self.token, round=self.saved['round'])
        from native_juezhi_event_read import capture
        capture(self, hit)
        self.issued = hit
        return self.r._attack(hit.position, environment=hit)

    def reject_cast(self, skill):
        if self.pending is not None:
            return '陆栖梧正在重试原Store提案'
        if self.expired():
            return '陆栖梧机关截止正在结算'
        return None

    def cleanup(self, *, send_leave=True):
        if self.ground_query is not None:
            self.r.terrain.cancel_height(self.ground_query)
            self.ground_query = None
        self.ground.clear()
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '陆栖梧场次已结束。')
        packets = self.link.clear()+self.remove_books()
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('luxiaofeng_cleanup')
        return packets if send_leave else []
