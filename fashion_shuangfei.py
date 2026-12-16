"""双飞的原空间约束和双方有限时姿态。"""
from functools import lru_cache
from contextvars import ContextVar
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
import hashlib
import json
import struct
from fashion_holding_hands import bind as bind_pair

ROOT = 20162400
BUFF = 300050
RECOVERY = 1114001
LINK = 'shuangfei_peer'
CYLINDER = ('370', '1557', '0.4', '0')
OUTGOING = 'shuangfei_recovery_cue'
_receiving = ContextVar('shuangfei_recovery_receiver', default=None)


@dataclass(frozen=True)
class RecoveryCue:
    serial: int
    target: tuple
    due: float


@dataclass(frozen=True)
class PendingRecovery:
    cue: RecoveryCue
    source: tuple
    generation: int
    cancellation: int


@lru_cache(maxsize=1)
def verify_buff():
    from literal_skill_books import buff_material

    raw = json.dumps(buff_material()[BUFF], sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != 'dba95d49f43bf60a44b3fc4f2383266c87d0438e650a00b5981709bbc2832b2e':
        raise ValueError('Original Shuangfei Buff changed')


def member(state, actor):
    row = state['buffs'].get(str(actor), {}).get(str(BUFF))
    return row if row is not None and LINK in row else None


def mark_started(entry, buff):
    pose = member(entry.state, entry.actor)
    if pose is not None and pose['serial'] == buff.serial:
        pose['shuangfei_default_sent'] = True
        entry.state['version'] += 1


def can_recover(state, actor, now):
    pose = member(state, actor)
    # 两条可用的原飞行动作在DEFAULT起始均带1004。本地权限止于本次300050。
    return bool(pose and pose.get('shuangfei_default_sent') and pose['until'] > now)


def bind(state, source, target):
    first, second = (state['buffs'][str(s.lease.actor)][str(BUFF)] for s in (source, target))
    bind_pair(first, second, source, target, key=LINK)


def receiving(entry):
    return _receiving.get() is entry


@contextmanager
def receive(entry):
    reset = _receiving.set(entry)
    try:
        yield
    finally:
        _receiving.reset(reset)


def phase_scope(host, entry, phase):
    if phase is not None and phase['root'] == RECOVERY:
        cast = host.casts.get((RECOVERY, phase['flow']))
        if (cast is not None and cast.get('shuangfei_recovery') is True
                and cast.get('entry_controller') == id(entry) and cast.get('entry_generation') == phase['generation']):
            return receive(entry)
    return nullcontext()


def record_recovery(entry, plan, now):
    if receiving(entry) or entry.state is None or entry.scope != plan['scope']:
        return
    previous = member(entry.state, entry.actor)
    if previous is None or previous['until'] <= now or member(plan['state'], entry.actor) is not None:
        return
    plan['state']['status'][OUTGOING] = dict(serial=previous['serial'], target=previous[LINK], due=now + .100)


def cue_for(owner, pose):
    token, scope, entry_id, _, serial = pose[LINK]
    source = owner.manager.snapshots.get(token)
    if source is None or source.entry_id != entry_id or not owner.tx.manager.peers.source_active((token, scope)):
        return None
    cue = source.state['status'].get(OUTGOING)
    entry = owner.entry
    expected = (owner.tx.lease.token, entry.scope, id(entry), BUFF, pose['serial'])
    if cue is not None and cue['serial'] == serial and cue['target'] == expected:
        return RecoveryCue(**cue)
    return None


def execute_recovery(owner):
    entry, host = owner.entry, owner.host
    context = owner.tx.context()
    direction = context['original_native_facing_radians']
    used = {key[1] for key in (*host.casts, *entry.seen)}
    # 各连接独立选择未占用的原u16施放流水号。
    flow = next(number for number in range(65535, -1, -1) if number not in used)
    body = struct.pack('>IIHBffQB', RECOVERY, RECOVERY, flow, 3, direction, 0., 0, 0)
    packet = struct.pack('>IIQQI', 28 + len(body), 0x172, flow, entry.actor, 0x172) + body
    with receive(entry):
        if host.preflight(0x172, packet) is not None:
            return []
        result = entry.handle_entry(RECOVERY, flow, direction, 0, sequence_id=RECOVERY)
        key = (RECOVERY, flow)
        if key not in entry.seen:
            return []
        host.casts[key]['shuangfei_recovery'] = True
        return host.c.accepted_combat(host.c.active[0].finish_entry(RECOVERY, flow, result))
