"""生产羽林宫多人规则：owner准备、共同准入/激活、共享宿主战斗、逐人领奖退出。

TeamRuns由生产Registry持有；场景切换和加载仍由当前成员owner线程执行。
战斗动作属于明确标注的本地GM宿主规则，不代表原生技能或敌人AI。

此域的锁顺序固定为Registry.lock -> purchase_save_guard；共同写盘期间保持
真实lease/session/roster围栏。不得从已持Store锁的外层调用，也不在锁内发包
或运行Coordinator回调。journal前再次校验20秒截止和确认；提交后确认消费，
FamilySavePending明确返回save_pending，不回滚已提交准入。
"""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
import re
import uuid

import native_purchase_store as saves
import native_yulingong as game
import native_yulingong_team_combat as combat
import native_yulingong_team_entry as entry
from native_raid_team import TeamRejected
from native_yulingong_team_store import commit
from travel_state import receipt
import yulingong_protocol as wire


@dataclass
class _Run:
    review: object
    instance_id: int
    admission: str
    prepared: dict = field(default_factory=dict)
    loaded: set = field(default_factory=set)
    exited: set = field(default_factory=set)
    phase: str = 'preparing'
    save_pending: bool = False
    load_deadline: float = 0.


_FIELDS = dict(hit={'operation', 'boss_id', 'amount'},
    hurt={'operation', 'boss_id', 'amount'}, capture={'operation', 'boss_id'},
    wood_battle={'operation'}, fire={'operation', 'action'}, tick={'operation'})


def saved_team_entry(store):
    """供Travel/战斗启动辨认持久多人实例，避免走普通单人恢复。"""
    context = store.state.travel['instance']
    if context is None:
        return None
    for token, row in store.state.gm_history.items():
        if (row['command'].get('kind') == 'yulingong_team_entry'
                and row['result']['instance_id'] == context['id']):
            return token, deepcopy(row)
    return None


class TeamRuns:
    def __init__(self, host):
        self.host = host
        self.registry = host.registry
        self._runs = {}

    @contextmanager
    def _guard(self):
        with self.registry.lock, saves.purchase_save_guard:
            yield

    def _member(self, c, run):
        team = self.host._caller(c)
        for index, member in enumerate(run.review.members):
            if member.lease is team.lease and member.nonce == c.session_nonce:
                return index
        raise TeamRejected('羽林宫共享实例不属于当前真实连接')

    def _run(self, token):
        if type(token) is not str or token not in self._runs:
            raise TeamRejected('羽林宫共享实例编号已失效')
        return self._runs[token]

    def _fence(self, run, *, confirmation=False, battle=False):
        ticket = run.review.ticket
        room = self.registry.rooms.get(ticket.team_id)
        if (room is None or room.revision != ticket.revision or room.leader != ticket.leader
                or len(room.members) != len(ticket.leases)
                or any(a is not b for a, b in zip(room.members, ticket.leases))):
            raise TeamRejected('羽林宫共享实例实际成员或队伍版本已改变')
        for member in run.review.members:
            peer = self.registry._peer(member.lease)
            if (peer.nonce != member.nonce or peer.departing
                    or peer.social_store is not member.store):
                raise TeamRejected('羽林宫共享实例会话或Store绑定已改变')
            if battle and member.lease.actor not in run.exited:
                context = member.store.state.travel['instance']
                if (not peer.ready or peer.member.get('instance') != run.instance_id
                        or context is None or peer.member['map_id'] != context['map_id']):
                    raise TeamRejected('羽林宫共享战斗需要全部成员仍在同一实际就绪场景')
        if confirmation:
            self.host.confirmations._expire(self.registry.clock())
            record = self.host.confirmations._records.get(ticket.token)
            if record is None or record.phase != 'ready':
                raise TeamRejected('羽林宫全员确认已失效')
            if self.host.confirmations._roster_issue(record):
                raise TeamRejected('羽林宫确认成员已不再就绪')
            if any(member.store.persisted_sha256 != member.persisted_sha256
                   for member in run.review.members):
                raise TeamRejected('羽林宫确认后成员Store版本已改变')
            roster = (ticket.team_id, ticket.revision, ticket.leader, ticket.leases,
                      ticket.nonces, tuple(member.store for member in run.review.members))
            if tuple(member.difficulty for member in self.host._versions(roster)) != ticket.difficulties:
                raise TeamRejected('羽林宫成员实际难度资格已改变')

    @staticmethod
    def _view(run):
        return dict(token=run.review.ticket.token, instance_id=run.instance_id,
            phase=run.phase, prepared=tuple(run.prepared), loaded=tuple(sorted(run.loaded)),
            exited=tuple(sorted(run.exited)), save_pending=run.save_pending,
            local_rules=True, policy='local-yulingong-team-run-v1')

    def _write(self, run, proposals, *, confirmation=False):
        try:
            commit(proposals, before_journal=(lambda: self._fence(run, confirmation=True))
                   if confirmation else None)
        except saves.FamilySavePending:
            run.save_pending = True
        else:
            run.save_pending = False

    def prepare(self, c, token):
        with self._guard():
            if token not in self._runs:
                review = self.host.ready(c, token)
                if len(self._runs) >= self.host.confirmations.capacity:
                    raise TeamRejected('羽林宫共享实例宿主容量已满')
                self._runs[token] = _Run(review, int.from_bytes(uuid.uuid4().bytes[:8], 'big'),
                    hashlib.sha256(('yulingong-team:' + token).encode()).hexdigest())
            run = self._run(token)
            index = self._member(c, run)
            if run.phase != 'preparing':
                return self._view(run)
            self._fence(run, confirmation=True)
            if index in run.prepared:
                return self._view(run)
            leader_index = next(i for i, member in enumerate(run.review.members)
                                if member.lease.actor == run.review.ticket.leader)
            if index != leader_index and leader_index not in run.prepared:
                raise TeamRejected('羽林宫需要队长先准备共同场景')
            req = wire.decode(run.review.ticket.raw, wire.CHALLENGE, run.review.ticket.leader)
            proposal = entry.prepare(c, req, instance_id=run.instance_id,
                admission=run.admission, now=int(c.active[2].store.wall_clock()),
                shared_challenge=run.prepared[leader_index][2].travel['instance']['yulingong']
                                 if index != leader_index else None)
            if index != leader_index:
                proposal[2].travel['instance']['created'] = run.prepared[leader_index][2].travel['instance']['created']
            # 这里只产生分离草稿；任何成员失败均不发布、不扣费、不切图。
            run.prepared[index] = proposal
            return self._view(run)

    def admit(self, c, token):
        with self._guard():
            run = self._run(token)
            self._member(c, run)
            if c.role['actor_id'] != run.review.ticket.leader:
                raise TeamRejected('羽林宫共同准入只能由原队长提交')
            if run.phase != 'preparing':
                return self._view(run)
            self._fence(run, confirmation=True)
            if len(run.prepared) != len(run.review.members):
                raise TeamRejected('羽林宫尚有成员未在所属线程准备')
            command = dict(kind='yulingong_team_entry', request_id=run.review.ticket.request_id,
                raw=run.review.ticket.raw.hex(), members=[m.lease.actor for m in run.review.members])
            result = dict(instance_id=run.instance_id, admission=run.admission)
            proposals = [run.prepared[index] for index in range(len(run.review.members))]
            for store, before, draft in proposals:
                if token in before.gm_history:
                    raise TeamRejected('羽林宫确认编号已经持久提交')
                draft.gm_history[token] = dict(command=deepcopy(command), result=deepcopy(result))
            self._write(run, proposals, confirmation=True)
            run.phase = 'loading'
            run.load_deadline = self.registry.clock() + 60
            self.host.confirmations._records[token].phase = 'admitted'
            return self._view(run)

    def _proposals(self, run):
        proposals = []
        shared = None
        for member in run.review.members:
            if member.lease.actor in run.exited:
                continue
            store = member.store
            context = store.state.travel['instance']
            saved = store.state.gm_history.get(run.review.ticket.token)
            if (context is None or context['id'] != run.instance_id
                    or saved is None or saved['result'] != dict(instance_id=run.instance_id, admission=run.admission)
                    or context['session'] != member.nonce):
                raise TeamRejected('羽林宫共享实例Store/session已改变')
            current = tuple(context[key] for key in ('plane_id', 'map_id', 'created',
                                                      'phase', 'hp', 'dead', 'casts', 'yulingong'))
            if shared is None:
                shared = current
            elif current != shared:
                raise TeamRejected('羽林宫共享战斗镜像失配，拒绝覆盖成员状态')
            proposals.append((store, store.state, deepcopy(store.state)))
        return proposals

    def commit_native(self, c, proposed):
        """提交原生羽林宫战斗结果，并把实例结算原子镜像到全队Store。"""
        with self._guard():
            saved = saved_team_entry(c.active[2].store)
            if saved is None:
                raise TeamRejected('原生羽林宫战斗缺少持久多人准入凭证')
            run = self._run(saved[0])
            self._member(c, run)
            self._fence(run, battle=True)
            proposals = self._proposals(run)
            source_store = c.active[2].store
            source = next((row for row in proposals if row[0] is source_store), None)
            if source is None or source[1] is not source_store.state or proposed is source[1]:
                raise TeamRejected('原生羽林宫战斗Store在共同提交前已改变')
            source_context = proposed.travel['instance']
            current_context = source_store.state.travel['instance']
            if (source_context is None or current_context is None
                    or source_context['id'] != run.instance_id
                    or current_context['id'] != run.instance_id
                    or source_context['session'] != c.session_nonce):
                raise TeamRejected('原生羽林宫战斗实例或会话已改变')
            now = int(source_store.wall_clock())
            if source_context['phase'] == 'complete' and 'cycle_result' not in source_context['yulingong']:
                game.prepare_failure(proposed, now=now)
            outcome = source_context['yulingong'].get('cycle_result')
            rows_by_store = []
            for store, before, _ in proposals:
                if store is source_store:
                    draft = proposed
                else:
                    draft = deepcopy(before)
                    context = draft.travel['instance']
                    for key in ('phase', 'hp', 'dead', 'casts', 'yulingong'):
                        context[key] = deepcopy(source_context[key])
                    previous = before.travel['instance']['yulingong'].get('cycle_result')
                    if outcome is not None and previous is None:
                        challenge = context['yulingong']
                        challenge.pop('cycle_result', None)
                        if outcome in ('win', 'training'):
                            context['phase'] = 'active'
                            game.prepare_victory(draft, game.battle_rows(context), now=now)
                        else:
                            context['phase'] = 'complete'
                            game.prepare_failure(draft, now=now)
                rows_by_store.append((store, before, draft))
            self._write(run, rows_by_store)
            run.phase = source_context['phase']
            return dict(instance_id=run.instance_id, phase=run.phase, save_pending=run.save_pending)

    def commit_member_update(self, c, token, proposed):
        """由本连接owner提交仅属于自己的成长属性刷新。"""
        with self._guard():
            run = self._run(token)
            self._member(c, run)
            self._fence(run)
            proposals = self._proposals(run)
            store = c.active[2].store
            source = next((row for row in proposals if row[0] is store), None)
            if source is None or proposed is source[1] or proposed.travel['instance'] != source[1].travel['instance']:
                raise TeamRejected('羽林宫成员属性刷新不能改变共享实例')
            self._write(run, [(store, source[1], proposed)])
            return dict(instance_id=run.instance_id, save_pending=run.save_pending)

    def loaded(self, c, token, map_id):
        with self._guard():
            run = self._run(token)
            self._member(c, run)
            self._fence(run)
            if run.phase not in ('loading', 'active', 'complete'):
                raise TeamRejected('羽林宫共享实例尚未共同准入')
            context = c.active[2].store.state.travel['instance']
            if context is None or map_id != context['map_id'] or context['id'] != run.instance_id:
                raise TeamRejected('羽林宫加载确认不是当前共享地图')
            if run.phase != 'loading':
                return self._view(run)
            run.loaded.add(c.role['actor_id'])
            if len(run.loaded) == len(run.review.members):
                proposals = self._proposals(run)
                now = max(int(store.wall_clock()) for store, _, _ in proposals)
                for _, _, draft in proposals:
                    entry.activate(draft, now=now)
                self._write(run, proposals)
                run.phase = 'active'
            return self._view(run)

    def act(self, c, token, command, request_id):
        if type(command) is not dict or command.get('operation') not in _FIELDS:
            raise ValueError('未知羽林宫本地战斗命令')
        if command.keys() != _FIELDS[command['operation']]:
            raise ValueError('羽林宫本地战斗命令字段不符')
        if type(request_id) is not str or re.fullmatch('[0-9a-f]{32}', request_id) is None:
            raise ValueError('羽林宫本地战斗请求编号须为32位小写十六进制')
        with self._guard():
            run = self._run(token)
            self._member(c, run)
            self._fence(run, battle=True)
            if c.role['actor_id'] in run.exited:
                raise TeamRejected('羽林宫成员已经退出共享场景')
            proposals = self._proposals(run)
            actual = dict(kind='yulingong_team_action', instance_id=run.instance_id,
                          source=c.role['actor_id'], **deepcopy(command))
            previous = [store.state.gm_history.get(request_id) for store, _, _ in proposals]
            if any(previous):
                if not all(row and row['command'] == actual and row == previous[0] for row in previous):
                    raise TeamRejected('羽林宫本地请求编号已被不同命令或实例使用')
                return dict(deepcopy(previous[0]['result']), save_pending=run.save_pending)
            if run.phase != 'active':
                raise TeamRejected('羽林宫共享战斗尚未全员加载或已经结束')
            source_index = next(i for i, row in enumerate(proposals) if row[0].actor == c.role['actor_id'])
            now = int(c.active[2].store.wall_clock())
            drafts = [draft for _, _, draft in proposals]
            # 先推进共同截止；超时后不再执行迟到的命令。
            combat.apply(drafts, source_index, dict(operation='tick'), now=now)
            if drafts[0].travel['instance']['phase'] == 'active' and command['operation'] != 'tick':
                combat.apply(drafts, source_index, command, now=now)
            result = dict(instance_id=run.instance_id, phase=drafts[0].travel['instance']['phase'])
            for draft in drafts:
                draft.gm_history[request_id] = dict(command=deepcopy(actual), result=deepcopy(result))
            self._write(run, proposals)
            run.phase = result['phase']
            return dict(result, save_pending=run.save_pending)

    def claim(self, c, token):
        import dungeon_journal
        with self._guard():
            run = self._run(token)
            index = self._member(c, run)
            if c.role['actor_id'] in run.exited:
                raise TeamRejected('羽林宫成员已经退出；已保存奖励沿普通投递领取')
            # 领奖不依赖其他成员是否仍在线，也不修改他们的Store。
            store = run.review.members[index].store
            context = store.state.travel['instance']
            if context is None or context['id'] != run.instance_id or context['session'] != c.session_nonce:
                raise TeamRejected('羽林宫领奖Store/session已改变')
            challenge = context['yulingong']
            if context['phase'] != 'complete' or challenge.get('cycle_result') != 'win':
                return dict(delivered=0, pending=False)
            identity = f'yulingong:{context["id"]}:{challenge["node_id"]}'
            key = dungeon_journal.reward_key(identity)
            if 'wood' in challenge and not challenge['training'] and game.wood_reward_open(context, store.wall_clock()):
                draft = deepcopy(store.state)
                _, created = dungeon_journal.enqueue(draft, identity, context['map_id'],
                    challenge['node_id'], game.random_reward_items(context), now=int(store.wall_clock()))
                if created:
                    self._write(run, [(store, store.state, draft)])
            delivered = dungeon_journal.claim(store, only=key)
            return dict(delivered=len(delivered),
                        pending=key in store.state.travel.get('dungeons', {}).get('pending', {}),
                        save_pending=run.save_pending)

    def abort(self, c, token):
        with self._guard():
            run = self._run(token)
            self._member(c, run)
            if run.phase in ('aborted', 'complete'):
                return self._view(run)
            if run.phase == 'preparing':
                run.phase = 'aborted'
                record = self.host.confirmations._records.get(token)
                if record is not None:
                    record.phase, record.reason = 'cancelled', 'host_aborted'
                return self._view(run)
            proposals = self._proposals(run)
            for store, _, draft in proposals:
                if run.phase == 'loading':
                    from yulingong_state import MAX_STAMINA, progress, refreshed
                    pending = draft.travel['pending']
                    state = refreshed(progress(draft.travel), int(store.wall_clock()))
                    state['stamina'] = min(MAX_STAMINA, state['stamina'] + pending.get('yulingong_stamina', 0))
                    draft.travel['yulingong'] = state
                    draft.travel['instance'] = deepcopy(pending['previous_instance'])
                    draft.travel['location'] = deepcopy(pending['origin'])
                    draft.travel['pending'] = None
                    receipt(draft.travel, run.admission, 'refunded')
                else:
                    combat.fail(draft, now=int(store.wall_clock()))
            self._write(run, proposals)
            run.phase = 'aborted' if run.phase == 'loading' else 'complete'
            return self._view(run)

    def exit(self, c, token):
        with self._guard():
            run = self._run(token)
            index = self._member(c, run)
            if c.role['actor_id'] in run.exited:
                return self._view(run)
            if run.phase in ('loading', 'active', 'preparing'):
                self.abort(c, token)
            store = run.review.members[index].store
            before = store.state
            context = before.travel['instance']
            if context and context['id'] == run.instance_id:
                draft = deepcopy(before)
                draft.travel['location'] = deepcopy(context['origin'])
                draft.travel['instance'] = None
                draft.travel['pending'] = None
                self._write(run, [(store, before, draft)])
            run.exited.add(c.role['actor_id'])
            return self._view(run)

    def poll(self, c, token):
        with self._guard():
            run = self._run(token)
            index = self._member(c, run)
            if run.phase == 'loading' and self.registry.clock() >= run.load_deadline:
                self.abort(c, token)
            store = run.review.members[index].store
            return dict(self._view(run), actor=store.actor,
                context=deepcopy(store.state.travel['instance']),
                pending=deepcopy(store.state.travel['pending']),
                location=deepcopy(store.state.travel['location']),
                persisted_sha256=store.persisted_sha256)

    def binding(self, c):
        with self.registry.lock:
            team = self.host._caller(c)
            return tuple(token for token, run in self._runs.items()
                if any(member.lease is team.lease and member.nonce == c.session_nonce
                       for member in run.review.members)
                and c.role['actor_id'] not in run.exited)

    def has_run(self, c, token):
        with self.registry.lock:
            run = self._runs.get(token)
            if run is None:
                return False
            try:
                self._member(c, run)
            except TeamRejected:
                return False
            return True

    def expire(self):
        # 不碰其他owner的运行时；只清理已全部退出的宿主记录。
        with self.registry.lock:
            for token, run in tuple(self._runs.items()):
                if len(run.exited) == len(run.review.members):
                    del self._runs[token]
                elif run.phase == 'preparing' and self.registry.clock() >= run.review.ticket.deadline:
                    del self._runs[token]
                elif run.phase == 'aborted' and self.registry.clock() >= run.review.ticket.deadline + 60:
                    del self._runs[token]

    def command(self, c, command):
        if type(command) is not dict:
            raise ValueError('羽林宫多人宿主命令必须为字典')
        operation = command.get('operation')
        if operation in ('prepare', 'admit', 'claim', 'abort', 'exit', 'poll'):
            if command.keys() == {'operation', 'token'}:
                return getattr(self, operation)(c, command['token'])
        elif operation == 'loaded' and command.keys() == {'operation', 'token', 'map_id'}:
            return self.loaded(c, command['token'], command['map_id'])
        elif operation == 'act' and command.keys() == {'operation', 'token', 'action', 'request_id'}:
            return self.act(c, command['token'], command['action'], command['request_id'])
        raise ValueError('未知或字段不符的羽林宫多人宿主命令')
