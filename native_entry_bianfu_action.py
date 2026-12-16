"""阿筑原动作边界上的蝙蝠速度优先清理与普通护盾 poll。"""
import copy
from dataclasses import dataclass
import hashlib
import pickle
from weakref import WeakValueDictionary

import native_bianfu_entry as bianfu
from native_career_action_read import active
from native_career_lifecycle import runtime_stamp

_SEAL = object()
_COMPLETED = WeakValueDictionary()


@dataclass(frozen=True, eq=False)
class CompletedBianfu:
    seal: object
    action: object
    proposal: object
    priority: bool
    rng: object
    next_stage: float
    signature: str

    @property
    def committed(self):
        return True

    def digest(self):
        a, p = self.action, self.proposal
        return hashlib.sha256(pickle.dumps((id(a), id(a.before), id(a.boundary),
            a.boundary.receive_sequence, a.at, a.before.store_sha, a.before.before_state,
            a.before.lifecycle_stamp, a.before.headers, a.before.before_cooldowns,
            a.before.profile, id(p), p.payload_sha256, self.priority, self.rng,
            a.before_flow, self.next_stage), protocol=5)).hexdigest()

    def validate(self, action):
        p = self.proposal
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or bianfu._INSTALLED_POLLS.get(id(p)) is not p
                or p.action is not action or p.owner is not action.owner or p.controller is not action.entry
                or p.at != action.at or p.at != action.boundary.received_ns / 1_000_000_000
                or p.before_store is not action.before.before_store):
            raise ValueError('蝙蝠完成凭据的原动作或封存提案已变化')
        action.boundary.validate(action.owner.document_mechanics)
        bianfu.validate_poll(p, installed=True)
        e, owner = action.entry, action.owner
        if (runtime_stamp(e) != action.before.lifecycle_stamp or owner.rng.getstate() != self.rng
                or owner.flow != action.before_flow or owner.next_stage != self.next_stage):
            raise ValueError('蝙蝠完成凭据包含原 poll 以外的生命周期变化')
        from native_career_event_read import _hash
        expected = copy.copy(action.before)
        expected.before_store = p.store
        expected.store_sha = _hash(p.store)
        expected.before_state = p.after_state
        expected.before_effect = dict(p.local_fx.before_powers)
        expected.before_effect.update(p.store.powers)
        expected.before_effect.update(p.local_fx.changes)
        expected.powers = dict(expected.before_effect)
        expected.lifetime = (p.local_fx.scope, p.local_fx.generation_before,
                             max(p.local_fx.serial_before, p.local_fx.serial_after))
        expected.validate()
        from native_dungeon_units import rows
        targets = dict(rows(owner))
        changed = {row.actor: row for row in p.local_fx.targets}
        if targets.keys() != action.before.targets.keys():
            raise ValueError('蝙蝠完成凭据的原目标集合已变化')
        for actor, (node, before) in action.before.targets.items():
            after = changed[actor].after if actor in changed else before
            if targets[actor] is not node or node != after:
                raise ValueError('蝙蝠完成凭据的原目标已变化')
        return self


def poll(coordinator, *, priority=False):
    """Return (packets, CompletedBianfu or None); priority identifies Entry's early return."""
    owner = coordinator.dungeon
    action = active(owner)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('蝙蝠 poll 须属于当前阿筑原动作')
    action.before.validate()
    entry = action.entry
    if runtime_stamp(entry) != action.before.lifecycle_stamp:
        raise ValueError('蝙蝠 poll 之前已有其他生命周期变化')
    bound = getattr(entry, '_bianfu_local_owner', None)
    if bound is None:
        return [], None
    if bound is not owner:
        raise ValueError('蝙蝠 poll 的原绑定 owner 已变化')
    marker = (entry.state or {}).get('status', {}).get('bianfu_native_speed')
    alive = owner.store.state.powers[0][0] > 0
    early = marker is not None and (not alive or action.at >= marker['until'])
    if priority != early:
        return [], None
    if (not priority and entry.profile['id'] == 5 and entry.pending
            and entry.pending['index'] == 0 and entry.pending['mode'] == 'open'
            and action.at >= entry.pending['next_at']):
        return [], None
    proposal = bianfu.prepare_poll(entry, speed_expiry_only=priority and alive, action_read=action)
    if proposal is None:
        return [], None
    receipt = CompletedBianfu(_SEAL, action, proposal, priority,
                             owner.rng.getstate(), owner.next_stage, '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    packets = bianfu.commit_poll(proposal)
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return packets, receipt
