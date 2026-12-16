"""阿筑原动作边界上的通用 Entry Buff 到期与临时技能反馈。"""
import copy
from dataclasses import dataclass
import hashlib
import pickle
from weakref import WeakValueDictionary

from native_buff_protocol import build_buff_remove
from native_career_action_read import active
from native_career_lifecycle import runtime_stamp
from fashion_temporary_skills import changes as temporary_changes

_SEAL = object()
_COMPLETED = WeakValueDictionary()


def _prepare(entry, before, at):
    state = copy.deepcopy(before)
    packets = []
    if state:
        for target, buffs in list(state['buffs'].items()):
            for key, row in list(buffs.items()):
                if at >= row['until']:
                    if row.get('native'):
                        packets.append(build_buff_remove(int(target), row['id'], row['serial']))
                    del buffs[key]
            if not buffs:
                del state['buffs'][target]
        packets.extend(temporary_changes(entry, before, state, at=at))
    return state, tuple(packets)


@dataclass(frozen=True, eq=False)
class CompletedExpiry:
    seal: object
    action: object
    at: float
    state: object
    packets: tuple
    rng: object
    signature: str

    @property
    def committed(self):
        return False

    def digest(self):
        before = self.action.before
        return hashlib.sha256(pickle.dumps((id(self.action), id(before), self.at,
            before.before_state, before.lifecycle_stamp, before.headers,
            self.state, self.packets, self.rng), protocol=5)).hexdigest()

    def validate(self, action):
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or self.at != action.at or self.at != action.boundary.received_ns / 1_000_000_000):
            raise ValueError('Entry 到期完成凭据的原动作或边界已变化')
        action.boundary.validate(action.owner.document_mechanics)
        state, packets = _prepare(action.entry, action.before.before_state, self.at)
        if (self.state != state or self.packets != packets or action.entry.state != state
                or runtime_stamp(action.entry) != action.before.lifecycle_stamp
                or action.owner.rng.getstate() != self.rng):
            raise ValueError('Entry 到期完成凭据包含原到期删除以外的变化')
        expected = copy.copy(action.before)
        expected.before_state = self.state
        expected.validate()
        from native_dungeon_units import rows
        targets = dict(rows(action.owner))
        if (targets.keys() != action.before.targets.keys()
                or any(targets[actor] is not node or node != before
                       for actor, (node, before) in action.before.targets.items())):
            raise ValueError('Entry 到期完成凭据的原目标已变化')
        return self


def poll(coordinator):
    """返回 (反馈包列表, 完成凭据或 None)，由 Coordinator 注册动作完成。"""
    owner = coordinator.dungeon
    action = active(owner)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('Entry 到期步骤须属于当前阿筑原动作')
    from fashion_private_scene import contains
    if contains(owner, action.scope):
        raise ValueError('时装私有场景须使用其原到期 owner')
    action.before.validate()
    entry = action.entry
    if runtime_stamp(entry) != action.before.lifecycle_stamp:
        raise ValueError('Entry 到期步骤之前已有其他生命周期变化')
    if (entry.profile['id'] == 5 and entry.pending and entry.pending['index'] == 0
            and entry.pending['mode'] == 'open' and action.at >= entry.pending['next_at']):
        return [], None
    rng = owner.rng.getstate()
    state, packets = _prepare(entry, action.before.before_state, action.at)
    if state == action.before.before_state and not packets:
        return [], None
    entry.state = state
    receipt = CompletedExpiry(_SEAL, action, action.at, copy.deepcopy(state), packets, rng, '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return list(packets), receipt
