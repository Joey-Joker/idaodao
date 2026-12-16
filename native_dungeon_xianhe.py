"""仙鹤村第五阶段候选第一层。50%/60秒来自文档，失败对象来自用户决定。

LOCAL只负责把原傀儡模板登记为本营地友方和调度硬失败；未恢复原AI枚举。
前置流程由同Store的Preparation提交，独立层仍待公共验收。
"""
import copy
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import uuid

from native_career_action_read import now as action_now
from native_dungeon_damage import DamageRejected
from native_dungeon_packets import build_unit_dead, build_unit_powers
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from native_dungeon_azhu_exit import ExitRecovery


MAPS = (11620, 11621)


@lru_cache(maxsize=1)
def resources():
    path = Path(__file__).resolve().parent / 'static/dungeons/juezhi_xianhe.json'
    value = json.loads(path.read_text(encoding='utf-8'))
    if value['schema'] != 'offline-juezhi-xianhe-camp-v1':
        raise ValueError('仙鹤村候选资料版本不符')
    return value


def validate_saved(value, context, owner):
    fields = {'token', 'owner', 'boss', 'ally', 'mode', 'started_ms', 'deadline_ms'}
    if (type(value) is not dict or set(value) not in (fields, fields | {'preparation'}) or context['map_id'] not in MAPS
            or value['owner'] != owner or type(value['token']) is not str
            or re.fullmatch('[0-9a-f]{32}', value['token']) is None):
        raise ValueError('仙鹤村营地存档字段或作用域不符')
    for key in ('owner', 'boss', 'ally'):
        if type(value[key]) is not int or not 0 < value[key] < 2**64:
            raise ValueError('仙鹤村营地单位身份不符')
    if len({value['owner'], value['boss'], value['ally']}) != 3:
        raise ValueError('仙鹤村营地单位身份重复')
    mode = value['mode']
    if mode not in ('ready', 'timed', 'won', 'failed', 'aborted'):
        raise ValueError('仙鹤村营地阶段不符')
    start, deadline = value['started_ms'], value['deadline_ms']
    if start is None:
        if deadline is not None or mode in ('timed', 'failed'):
            raise ValueError('仙鹤村缺少喝药截止凭据')
    elif (type(start) is not int or not 0 < start < 2**63 or type(deadline) is not int
            or deadline - start != resources()['deadline_ms'] or mode == 'ready'):
        raise ValueError('仙鹤村喝药期限不符')
    hp = context['hp']
    ally = hp.get(str(value['ally']))
    if ally is None or ally[1] != resources()['ally']['max_hp']:
        raise ValueError('仙鹤村友方HP缺少同Store来源')
    if (mode == 'failed') != (ally[0] == 0 and value['ally'] in context['dead']):
        raise ValueError('仙鹤村营地失败与友方死亡不一致')
    if mode == 'won' and (hp[str(value['boss'])][0] != 0 or value['boss'] not in context['dead']):
        raise ValueError('仙鹤村胜利缺少原首领死亡凭据')
    if 'preparation' in value:
        from native_xianhe_preparation import validate_saved as validate_preparation
        validate_preparation(value['preparation'], context)


def clear_saved(context):
    saved = context.pop('xianhe', None)
    if saved is not None:
        actors = [saved['ally'], *saved.get('preparation', {}).get('actors', [])]
        for actor in actors:
            context['hp'].pop(str(actor), None)
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]


class XianheExitRecovery(ExitRecovery):
    """复用原死亡退出的资源同步和安装，只准备本营地的回退存档。"""
    def prepare(self, proposed):
        if self.r.store.state is not self.before:
            raise ValueError('仙鹤村死亡退出的原Store已变化')
        pending = proposed.travel['pending']
        previous = pending['previous_instance']
        if pending['scope'] != 'instance_exit' or previous['id'] != self.r.instance:
            raise ValueError('仙鹤村复起必须属于原退出事务')
        for index in (0, 1):
            proposed.powers[index] = self.powers[index]
        clear_saved(previous)
        hp = previous['hp'][str(self.r.boss['actor'])]
        if hp[0] > 0:
            hp[0] = hp[1]


class Xianhe:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        row = self.boss['row']
        if (runtime.context['map_id'] not in MAPS
                or (row['boss_id'], row['template_id'], row['max_hp']) != (5, 20252237, 4000000)):
            raise ValueError('仙鹤村需要两图现有第五阶段原首领')
        self.scope = (runtime.instance, runtime.scene, runtime.mall.actor)
        self.token = uuid.uuid4().hex
        raw = f'xianhe-camp:{runtime.instance}:{self.token}'
        self.actor = (2 << 48) | int.from_bytes(hashlib.sha256(raw.encode()).digest()[:6], 'big')
        self.wall_origin = runtime.store.wall_clock() - action_now(runtime)
        self.ground = None
        self.retry_at = 0
        self.pending = None
        self.failure = None
        self.node = None
        self.failed = False
        self.closed = False
        self.noticed = False
        from native_xianhe_preparation import Preparation
        self.preparation = Preparation(self)

    @property
    def saved(self):
        context = self.r.context
        return context.get('xianhe') if context is not None else None

    def now_ms(self, *, action=False):
        at = action_now(self.r) if action else self.r.clock()
        return round((self.wall_origin + at) * 1000)

    def expired(self):
        saved = self.saved
        return (saved is not None and saved['mode'] == 'timed'
                and round(self.r.clock() * 1_000_000_000)
                >= round((saved['deadline_ms'] / 1000 - self.wall_origin) * 1_000_000_000))

    def active(self):
        r = self.r
        return (not self.closed and r.document_mechanics is self and r.boss is self.boss
                and r.context is not None and self.scope == (r.instance, r.scene, r.mall.actor))

    def blocked(self):
        saved = self.saved
        return (not self.active() or saved is None or self.pending is not None
                or self.failure is not None or saved['mode'] in ('failed', 'aborted')
                or self.expired())

    def stage_boundary(self, draft, *, resetting=False):
        context = draft.travel.get('instance')
        if context is None or context['id'] != self.scope[0]:
            return
        if resetting:
            clear_saved(context)
            return
        saved = context.get('xianhe')
        if saved is None:
            return
        if saved['mode'] in ('failed', 'aborted', 'won'):
            self.preparation.stage_boundary(draft)
            return
        hp = context['hp'][str(self.boss['actor'])]
        if hp[0] <= 0:
            saved['mode'] = 'won'
        elif draft.powers[0][0] <= 0:
            saved['mode'] = 'aborted'
        elif saved['mode'] == 'ready' and hp[0] * 100 <= hp[1] * resources()['drink_hp_percent']:
            saved.update(mode='timed', started_ms=self.now_ms(action=True))
            saved['deadline_ms'] = saved['started_ms'] + resources()['deadline_ms']
        self.preparation.stage_boundary(draft)

    def validate_commit(self, draft):
        if self.preparation.pending is not None and draft is not self.preparation.pending['draft']:
            raise DamageRejected('xianhe_preparation_pending')
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('xianhe_camp_initialization_pending')
        if (self.failure is not None and not self.failure['completed']
                and draft is not self.failure['draft']):
            raise DamageRejected('xianhe_camp_failure_pending')
        saved = self.saved
        context = draft.travel.get('instance')
        if saved is None or context is None or context['id'] != self.scope[0]:
            return
        current_hp = self.r.context['hp'][str(self.boss['actor'])]
        hp = context['hp'][str(self.boss['actor'])]
        if hp != current_hp and (self.expired() or saved['mode'] in ('failed', 'aborted')):
            raise DamageRejected('xianhe_camp_deadline')

    def _prepare_spawn(self, point):
        r = self.r
        source = resources()['ally']
        attrs = source['attributes']
        wire = (round(point['x']), round(point['y']), round(point['wire_z']), self.boss['wire'][3])
        physical = (point['x'], point['y'], point['physical_z'], wire[3])
        maximum = source['max_hp']
        dingli = int(attrs['nMAX_DINGLI'])
        row = dict(boss_id=5, template_id=source['template_id'], name=source['name'],
                   level=int(attrs['nLevel']), max_hp=maximum, skills=[],
                   position=dict(map_id=r.context['map_id'], x=wire[0], y=wire[1], z=wire[2], layer=wire[3]),
                   original_definition=dict(attributes=attrs))
        node = dict(row=row, actor=self.actor, hp=(maximum, maximum), dingli=(dingli, dingli),
                    wire=wire, physical=physical, spawn_wire=wire, spawn_physical=physical,
                    step=None, aggro=False, phase=0, next_attack=0, skill_ready={},
                    last_move=r.clock(), skill_index=0, target_is_boss=False, enemy=False,
                    visible=True, service=False, owned_facing_radians=0., owned_facing_verified=True,
                    owned_facing_origin='LOCAL friendly camp with original NPC/terrain')
        spawn = build_npc_spawn(NpcSpawn(self.actor, source['template_id'], *wire[:3], layer=wire[3],
            name=row['name'], level=row['level'], hp=node['hp'],
            camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude'])))
        before = r.store.state
        draft = copy.deepcopy(before)
        context = draft.travel['instance']
        context['hp'][str(self.actor)] = [maximum, maximum]
        context['xianhe'] = dict(token=self.token, owner=r.mall.actor, boss=self.boss['actor'],
            ally=self.actor, mode='ready', started_ms=None, deadline_ms=None)
        self.pending = dict(before=before, draft=draft, sealed=copy.deepcopy(draft), node=node,
                            packets=[spawn, build_unit_powers(self.actor, hp=node['hp'], dingli=node['dingli'])])

    def _commit_spawn(self):
        p = self.pending
        if self.r.store.state is not p['before'] or p['draft'] != p['sealed']:
            raise ValueError('仙鹤村原出生提案已变化')
        self.r._commit(p['draft'])
        self.node = p['node']
        self.r.dungeon_units[self.actor] = self.node
        self.pending = None
        self.r.emit('xianhe_camp_ready', instance=self.scope[0], actor=self.actor,
                    template=self.node['row']['template_id'], hp=self.node['hp'], local=True)
        return p['packets']

    def maintain(self):
        if not self.active():
            return []
        saved = self.saved
        if saved is None or saved['mode'] not in ('timed', 'failed'):
            return []
        packets = []
        if saved['mode'] == 'timed' and not self.noticed and not self.expired():
            packets.extend(self.r._notice('感染体首领已喝药，60秒内击败首领，保护营地傀儡。'))
            self.noticed = True
            self.r.emit('xianhe_camp_drink', instance=self.scope[0], token=self.token,
                        started_ms=saved['started_ms'], deadline_ms=saved['deadline_ms'])
        if saved['mode'] == 'failed' or not self.expired():
            return packets
        from native_dungeon_failure import prepare, commit
        if self.failure is None:
            def stage(draft):
                context = draft.travel['instance']
                context['xianhe']['mode'] = 'failed'
                context['hp'][str(self.actor)] = [0, self.node['hp'][1]]
                context['dead'].append(self.actor)
                self.preparation.stage_boundary(draft)
            receipt = f'xianhe-failure:{self.scope[0]}:{self.token}'
            self.failure = prepare(self.r, self, receipt, '营地防守失败，首领毁灭友方傀儡', stage=stage)
        packets.extend(commit(self.failure, at=self.r.clock()))
        self.node['hp'] = tuple(self.r.context['hp'][str(self.actor)])
        packets.extend([build_unit_powers(self.actor, hp=self.node['hp']),
                        build_unit_dead(self.actor, timestamp=int(self.r.store.wall_clock()))])
        self.r.emit('xianhe_camp_failed', instance=self.scope[0], actor=self.actor,
                    receipt=self.failure['receipt'], deadline_ms=saved['deadline_ms'])
        return packets

    def poll(self):
        if not self.active():
            return []
        if self.saved is not None:
            return self.preparation.poll()
        if self.pending is not None:
            return self._commit_spawn()
        r = self.r
        if self.ground is not None:
            response = r.terrain.take(self.ground['id'])
            if response is None:
                if r.clock() >= self.ground['deadline']:
                    r.terrain.cancel_height(self.ground['id'])
                    self.ground = None
                    self.retry_at = r.clock() + 1
                return []
            query = self.ground
            self.ground = None
            points = [p for p in response['points'] if p.get('ok') and p['key'] == query['key']]
            if response.get('timeout') or response['scene'] != r.scene or len(points) != 1:
                self.retry_at = r.clock() + 1
                return []
            point = points[0]
            if any(not math.isfinite(point[key]) for key in ('x', 'y', 'wire_z', 'physical_z')):
                raise ValueError('仙鹤村地形结果不是有限坐标')
            self._prepare_spawn(point)
            return self._commit_spawn()
        if r.clock() >= self.retry_at:
            origin = resources()['ally']['position']
            key = f'xianhe:{self.token}:camp'
            rid = r.terrain.request(r.scene, r.mall.actor, r.context['map_id'],
                [dict(key=key, x=origin['x'], y=origin['y'], layer=self.boss['wire'][3])],
                self.boss['wire'][2])
            if rid:
                self.ground = dict(id=rid, key=key, deadline=r.clock() + 9)
            else:
                self.retry_at = r.clock() + 1
        return []

    def cleanup(self, *, send_leave=True):
        if self.closed:
            return []
        packets = self.preparation.cleanup(send_leave=send_leave)
        self.closed = True
        if self.ground is not None:
            self.r.terrain.cancel_height(self.ground['id'])
        self.ground = self.pending = self.failure = None
        node = self.r.dungeon_units.pop(self.actor, None)
        if node is not None and node['visible']:
            node['visible'] = False
            if send_leave:
                packets.append(build_npc_leave(self.actor))
        return packets

    def snapshot(self):
        saved = self.saved
        preparation = self.preparation.snapshot()
        return dict(kind='juezhi_xianhe_camp', title='仙鹤村营地', token=self.token, round=1,
                    mode='initializing' if saved is None else saved['mode'],
                    deadline_ms=None if saved is None else saved['deadline_ms'],
                    text=preparation['text'] + ' 首领50%喝药后，60秒内击败首领保护傀儡。',
                    original_f_verified=False, operations=preparation['operations'], targets=[],
                    preparation=preparation['preparation'],
                    entities=preparation['entities'] + ([] if self.node is None else [dict(
                        actor=self.actor, name=self.node['row']['name'], hp=list(self.node['hp']),
                        friendly=True, position=list(self.node['physical']))]))

    def holding(self):
        return self.blocked() or self.preparation.held()

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def open_stage(self, job, position):
        return None, []
