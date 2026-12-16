"""共享阿筑各受方读取队友离渊的实际发布历史。"""
from dataclasses import dataclass, field
import copy
import hashlib
import pickle
from weakref import WeakKeyDictionary

ROOT = 18106001
FIELDS = {'scope', 'position', 'hp', 'generation', 'sources',
          'published_at', 'lease_token', 'team_id'}
IMAGE_FIELDS = {'yihua_mirrors', 'remote_image_hits', 'remote_image_acks'}


def event_peer(peer):
    # 镜像由施放、命中和队友回执结算。历史来袭只读取同一时点的阵法等效果。
    return {k: v for k, v in peer.items() if k not in IMAGE_FIELDS}


def supported(snapshot):
    return snapshot is None or (
        all(source['root'] == ROOT for source in snapshot['sources'])
        and not any(value for key, value in snapshot.items() if key not in FIELDS and key not in IMAGE_FIELDS))


@dataclass
class History:
    registry: object
    encounter: object
    rows: list = field(default_factory=list)
    readers: object = field(default_factory=WeakKeyDictionary)


def record(registry, team_id):
    """调用者持有原Registry锁，记录发布完成后的实际同小队快照。"""
    manager = getattr(registry, '_longshou_party', None)
    encounter = None if manager is None else manager.encounters.get(team_id)
    if encounter is None or not encounter.azhu_admission or encounter.closed:
        return
    history = encounter.azhu_team_history
    if history is None:
        return
    owner = registry.peers.get(encounter.owner_lease.token)
    room = registry.rooms.get(team_id)
    peers = {}
    if owner is not None and room is not None and encounter.owner_lease in room.members:
        for member in encounter.members.values():
            receiver = registry.peers.get(member.lease.token)
            if receiver is None or member.closed or member.lease not in room.members:
                continue
            peers[member.lease.token] = tuple(event_peer(peer) for peer in registry._combat_peers(receiver, same_subteam=True)
                          if supported(peer) and peer['sources']
                          and peer['scope'][1] == encounter.map_id
                          and peer['scope'][3] == encounter.instance
                          and peer['lease_token'] in encounter.members
                          and encounter.members[peer['lease_token']].ready
                          and not encounter.members[peer['lease_token']].closed)
    if history.rows and history.rows[-1][1] == peers:
        return
    at_ns = round(registry.clock() * 1_000_000_000)
    if history.rows and at_ns < history.rows[-1][0]:
        raise ValueError('阿筑队友来源发布时钟倒退')
    history.rows.append((at_ns, copy.deepcopy(peers)))


def capture(window):
    member = window.owner.c.shared_npc
    if member is None or not member.encounter.azhu_admission or member.closed:
        return None
    registry = member.manager.registry
    with registry.lock:
        encounter = member.encounter
        if encounter.azhu_team_history is None:
            encounter.azhu_team_history = History(registry, encounter)
            record(registry, encounter.team_id)
        history = encounter.azhu_team_history
        history.readers[window.owner] = window.cursor.received_ns
        return history


def bind(snapshot, batch):
    history = snapshot.history
    if history is None:
        return
    with history.registry.lock:
        if snapshot.history_rows is not None:
            raise ValueError('阿筑队友来源批次不能重复绑定')
        start_ns = max(batch.before.received_ns, round(snapshot.window.since * 1_000_000_000))
        end_ns = batch.after.received_ns
        selected = []
        prior = (start_ns, ())
        token = snapshot.window.owner.c.shared_npc.lease.token
        for at_ns, receivers in history.rows:
            peers = receivers.get(token, ())
            if at_ns <= start_ns:
                prior = (at_ns, peers)
            elif at_ns <= end_ns:
                selected.append((at_ns, peers))
        snapshot.history_rows = copy.deepcopy((prior, *selected))
        snapshot.history_signature = hashlib.sha256(
            pickle.dumps(snapshot.history_rows, protocol=5)).hexdigest()
        history.readers[snapshot.window.owner] = end_ns
        live = {member.runtime for member in history.encounter.members.values()
                if not member.closed and member.runtime is not None}
        for owner in tuple(history.readers):
            if owner not in live:history.readers.pop(owner)
        oldest = min(history.readers.values(), default=start_ns)
        anchor = max((at for at, _ in history.rows if at <= oldest), default=0)
        history.rows[:] = [row for row in history.rows if row[0] >= anchor]


def validate(snapshot):
    if snapshot.history is None:
        return
    member = snapshot.window.owner.c.shared_npc
    if (member is None or member.encounter is not snapshot.history.encounter
            or member.encounter.azhu_team_history is not snapshot.history):
        raise ValueError('阿筑历史队友来源所属场次已变化')
    if snapshot.history_rows is not None:
        signature = hashlib.sha256(pickle.dumps(snapshot.history_rows, protocol=5)).hexdigest()
        if signature != snapshot.history_signature:
            raise ValueError('阿筑冻结队友发布历史被修改')


def peers(snapshot, at):
    if snapshot.history is None:
        return snapshot.team[2]
    validate(snapshot)
    if snapshot.history_rows is None:
        raise ValueError('阿筑队友事件读取须先绑定原位置批次')
    at_ns = round(at * 1_000_000_000)
    result = ()
    for published_ns, values in snapshot.history_rows:
        if published_ns > at_ns:
            break
        result = values
    return result

