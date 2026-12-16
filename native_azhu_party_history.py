"""共享阿筑实际位置、生命发布及已提交机关批次。

位置仍由TerrainBridge签收。跨连接读取只持不可变Sample，不移动成员游标。
机关批次只在团长原Store和EventRead安装后发布，各受方确认后才裁剪。
"""
from dataclasses import dataclass, replace
import copy
import hashlib
import pickle

from npc_position_history import HistoryPaused
from native_azhu_party_yanwu import Participant


def digest(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()


@dataclass(frozen=True)
class Life:
    at_ns: int
    participant: Participant
    alive: bool


@dataclass(frozen=True)
class Frame:
    start_ns: int
    end_ns: int
    elapsed: float
    until: float
    fans: tuple
    flowers: tuple
    source: dict
    terminal: bool
    proof: str

    def time_at(self, at_ns):
        if not self.start_ns <= at_ns <= self.end_ns:
            raise ValueError('共享阿筑时刻不在原团长批次内')
        if self.until == self.elapsed:
            return self.elapsed
        return min(self.until, self.elapsed + (at_ns - self.start_ns) / 1_000_000)


class Hub:
    def __init__(self, member):
        self.encounter = member.encounter
        self.registry = member.manager.registry
        self.owner = member
        self.generation = member.runtime.document_mechanics.token
        self.npc_identity = id(member.runtime.boss)
        self.source = copy.deepcopy(member.runtime.boss)
        self.ground = copy.deepcopy(member.runtime.document_mechanics.state['ground'])
        self.lives = {}
        self.histories = {}
        self.frames = []
        self.consumers = {}
        self.end_ns = member.runtime.terrain.player_history.cursor.received_ns
        self.closed = False

    def validate(self):
        encounter = self.encounter
        if (encounter.azhu_party is not self or encounter.closed or self.closed
                or encounter.npc_identity != self.npc_identity
                or self.owner.runtime.boss is None
                or id(self.owner.runtime.boss) != self.npc_identity):
            raise ValueError('共享阿筑原机关代次已撤销')

    def record(self, member):
        """调用者持Registry锁，字段来自该成员本人刚发布的实际快照。"""
        if member.runtime is None:
            return
        history = member.runtime.terrain.player_history
        if history is None:
            return
        participant = Participant(member.lease.actor, member.lease.token,
                                  member.scene, history.epoch)
        mechanic = member.runtime.document_mechanics
        alive = (not member.closed and member.ready and mechanic is not None and mechanic.ready
                 and not mechanic.closed and member.runtime.store.state.powers[0][0] > 0)
        at_ns = round(self.registry.clock() * 1_000_000_000)
        rows = self.lives.setdefault(member.lease.token, [])
        if not rows or (rows[-1].participant, rows[-1].alive) != (participant, alive):
            rows.append(Life(at_ns, participant, alive))
            rows.sort(key=lambda row: row.at_ns)
        previous = self.histories.get(participant)
        if previous is not history:
            if previous is not None:
                previous.release_reader(self)
            self.histories[participant] = history
            history.retain_reader(self, self.end_ns)

    def snapshot(self, start_ns, end_ns):
        with self.registry.lock:
            self.validate()
            lives = copy.deepcopy(self.lives)
            paths = {}
            participants = {row.participant for rows in lives.values() for row in rows
                            if row.alive and row.at_ns <= end_ns}
            for participant in participants:
                history = self.histories[participant]
                with history.lock:
                    if history.epoch == participant.epoch:
                        samples = tuple(history.rows)
                        if history.cursor is not None and (not samples or history.cursor.received_ns < samples[0].received_ns):
                            samples = (history.cursor, *samples)
                    else:
                        _, samples = history.archived[participant.epoch]
                    if not samples:
                        continue
                    left = max(start_ns, samples[0].received_ns)
                    right = min(end_ns, samples[-1].received_ns)
                if right >= left:
                    paths[participant] = history.read_interval(left, right, epoch=participant.epoch)
            return PartySnapshot(self, lives, paths, start_ns, end_ns)

    def limit(self, window, requested_ns):
        """原动作可跨多个Store历史段，回调仍等待原received右端。"""
        if window.mechanic.r is not self.owner.runtime:
            with self.registry.lock:
                self.validate()
                if self.frames and self.frames[-1].terminal:
                    return requested_ns
                return min(requested_ns, self.end_ns)
        state = window.before
        if not state['started'] or state['closed']:
            return requested_ns
        next_event = min(state['next_mark'], *(mark['due'] for mark in state['marks'])) if state['marks'] else state['next_mark']
        return min(requested_ns, window.start_ns + max(1, round((next_event - state['elapsed']) * 1_000_000)))

    def committed(self, window):
        read = window.read
        if not read.installed or read.committed_store is not self.owner.runtime.store.state:
            raise ValueError('共享阿筑机关批次须先完成原Store安装')
        timeline = window.timeline
        before = window.before
        fans = {row['id']: copy.deepcopy(row) for row in before['fans']}
        fans.update((row['id'], copy.deepcopy(row)) for row in timeline.party_fans)
        flowers = {row['id']: copy.deepcopy(row) for row in before['flowers']}
        flowers.update((row['id'], copy.deepcopy(row)) for row in timeline.party_flowers)
        with self.registry.lock:
            self.validate()
            frame = Frame(window.start_ns, read.batch.after.received_ns,
                          before['elapsed'], timeline.state['elapsed'], tuple(fans.values()),
                          tuple(flowers.values()), copy.deepcopy(read.targets[window.mechanic.boss['actor']][1]),
                          timeline.state['closed'], window.sealed)
            if self.frames and frame.start_ns != self.end_ns:
                raise ValueError('共享阿筑机关发布批次不连续')
            self.frames.append(frame)
            self.end_ns = frame.end_ns
            for history in self.histories.values():
                history.retain_reader(self, self.end_ns)
            self.trim()

    def segment(self, start_ns, end_ns):
        with self.registry.lock:
            self.validate()
            terminal = bool(self.frames and self.frames[-1].terminal)
            if end_ns > self.end_ns and not terminal:
                raise HistoryPaused('azhu-party-await-owner', requested=end_ns, published=self.end_ns)
            result = tuple(frame for frame in self.frames
                           if (frame.end_ns > start_ns or frame.terminal) and frame.start_ns < end_ns)
            cursor = start_ns
            for frame in result:
                if frame.start_ns > cursor:
                    raise ValueError('共享阿筑机关历史已缺失')
                cursor = max(cursor, frame.end_ns)
            if cursor < end_ns and not terminal:
                raise HistoryPaused('azhu-party-await-owner', requested=end_ns, published=cursor)
            return result

    def stop_after_action(self, relay):
        action = relay.action
        runtime = self.owner.runtime
        relay.validate(action.previous, runtime, action.entry, relay.snapshot.context)
        if action.owner is not runtime or not runtime.document_mechanics.closed:
            raise ValueError('共享阿筑终止须原团长已安装动作')
        with self.registry.lock:
            self.validate()
            if self.end_ns != action.boundary.received_ns:
                raise ValueError('共享阿筑终止动作须接续已发布的历史右端')
            if self.frames:
                self.frames[-1] = replace(self.frames[-1], terminal=True)
            else:
                elapsed = runtime.document_mechanics.state['elapsed']
                self.frames.append(Frame(self.end_ns, self.end_ns, elapsed, elapsed,
                    (), (), copy.deepcopy(runtime.boss), True, action.token))

    def acknowledge(self, member, received_ns):
        with self.registry.lock:
            self.consumers[member.lease.token] = received_ns
            self.trim()

    def life_installed(self, window):
        member = window.mechanic.member
        with self.registry.lock:
            self.record(member)

    def trim(self):
        live = [at for token, at in self.consumers.items()
                if token in self.encounter.members and not self.encounter.members[token].closed]
        if not live:
            self.frames[:] = self.frames[-1:]
            return
        oldest = min(live)
        self.frames[:] = [frame for frame in self.frames
                         if frame.end_ns > oldest or frame is self.frames[-1]]

    def retire(self):
        self.closed = True
        for history in self.histories.values():
            history.release_reader(self)


class PartySnapshot:
    def __init__(self, hub, lives, paths, start_ns, end_ns):
        self.hub = hub
        self.lives = lives
        self.paths = paths
        self.start_ns = start_ns
        self.end_ns = end_ns
        self.signature = digest((lives, paths, start_ns, end_ns))

    def validate(self):
        self.hub.validate()
        if digest((self.lives, self.paths, self.start_ns, self.end_ns)) != self.signature:
            raise ValueError('共享阿筑封存位置/生命来源被修改')

    def living(self, at_ns):
        self.validate()
        result = []
        for rows in self.lives.values():
            row = next((row for row in reversed(rows) if row.at_ns <= at_ns), None)
            if row is not None and row.alive:
                result.append(row.participant)
        return tuple(result)


def owner_hub(runtime):
    member = runtime.c.shared_npc
    if member is None or not member.encounter.azhu_admission or not member.is_owner or member.closed:
        return None
    return member.encounter.azhu_party


def bind_owner(runtime):
    member = runtime.c.shared_npc
    if member is None or not member.encounter.azhu_admission or not member.is_owner:
        return
    with member.manager.registry.lock:
        prior = member.encounter.azhu_party
        if prior is not None and prior.npc_identity == id(runtime.boss):
            return
        if prior is not None:
            prior.retire()
        hub = Hub(member)
        member.encounter.azhu_party = hub
        hub.record(member)


def record_member(member):
    hub = member.encounter.azhu_party
    if hub is not None and not hub.closed:
        with member.manager.registry.lock:
            hub.record(member)
