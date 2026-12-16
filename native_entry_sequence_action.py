"""阿筑原动作边界上的 Entry 重施显示租约撤销。"""
from dataclasses import dataclass
import hashlib
import pickle
from weakref import WeakValueDictionary

from native_career_action_read import active
from native_career_lifecycle import runtime_stamp
import native_career_sequence as sequence

_SEAL = object()
_COMPLETED = WeakValueDictionary()


@dataclass(frozen=True, eq=False)
class CompletedSequence:
    seal: object
    action: object
    at: float
    proposal: object
    entry_state: object
    cooldowns: object
    bound_cooldowns: object
    lifecycle: dict
    rng: object
    signature: str

    @property
    def committed(self):
        return False

    def digest(self):
        before, p = self.action.before, self.proposal
        return hashlib.sha256(pickle.dumps((id(self.action), id(before),
            id(self.action.boundary), self.action.boundary.receive_sequence, self.at,
            before.before_state, before.before_cooldowns, before.lifecycle_stamp,
            before.headers, before.profile, before.store_sha, id(p.controller),
            p.before, p.after, p.scope, p.profile_sha256, p.packets, p.payload_sha256,
            id(self.entry_state), id(self.cooldowns), id(self.bound_cooldowns),
            self.lifecycle, self.rng), protocol=5)).hexdigest()

    def validate(self, action):
        p = self.proposal
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or type(p) is not sequence.Views
                or p.seal is not sequence._SEAL or p.controller is not action.entry
                or p.cooldown_owner is not None or self.signature != self.digest()
                or self.at != action.at or self.at != action.boundary.received_ns / 1_000_000_000):
            raise ValueError('Entry 重施显示完成凭据的原动作或提案已变化')
        action.boundary.validate(action.owner.document_mechanics)
        action.before.validate()
        e, owner = action.entry, action.owner
        after, packets = sequence._revoke_diff(e, p.before, self.cooldowns, self.at, expired_only=True)
        expected = dict(action.before.lifecycle_stamp)
        expected['sequence'] = (expected['sequence'][0], self.lifecycle['sequence'][1])
        if (p.scope != action.scope or p.profile_sha256 != action.before.profile
                or p.after != after or p.packets != tuple(packets)
                or e._career_recast_views != after or runtime_stamp(e) != expected
                or self.lifecycle != expected or e._career_cast_owner is not owner
                or e.state is not self.entry_state or owner.cooldowns is not self.cooldowns
                or getattr(e, '_career_cooldown_owner', None) is not self.bound_cooldowns
                or owner.rng.getstate() != self.rng):
            raise ValueError('Entry 重施显示完成凭据包含原撤销以外的变化')
        from native_dungeon_units import rows
        targets = dict(rows(owner))
        if (targets.keys() != action.before.targets.keys()
                or any(targets[actor] is not node or node != before
                       for actor, (node, before) in action.before.targets.items())):
            raise ValueError('Entry 重施显示完成凭据的原目标已变化')
        return self


def poll(coordinator):
    """返回 (反馈包列表, CompletedSequence 或 None)，由 Coordinator 注册。"""
    owner = coordinator.dungeon
    action = active(owner)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('Entry 重施显示步骤须属于当前阿筑原动作')
    action.before.validate()
    entry = action.entry
    if runtime_stamp(entry) != action.before.lifecycle_stamp:
        raise ValueError('Entry 重施显示步骤之前已有其他生命周期变化')
    if (entry.profile['id'] == 5 and entry.pending and entry.pending['index'] == 0
            and entry.pending['mode'] == 'open' and action.at >= entry.pending['next_at']):
        return [], None
    bound = getattr(entry, '_career_cast_owner', None)
    if bound is None or not getattr(entry, '_career_recast_views', {}):
        return [], None
    if bound is not owner:
        raise ValueError('Entry 重施显示步骤的原施法 owner 已变化')
    state = entry.state
    cooldowns = owner.cooldowns
    bound_cooldowns = getattr(entry, '_career_cooldown_owner', None)
    rng = owner.rng.getstate()
    proposal = sequence.prepare_revoke(entry, cooldowns, expired_only=True, at=action.at)
    if proposal.before == proposal.after and not proposal.packets:
        return [], None
    packets = sequence.committed_views(proposal)
    receipt = CompletedSequence(_SEAL, action, action.at, proposal, state,
        cooldowns, bound_cooldowns, runtime_stamp(entry), rng, '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return packets, receipt
