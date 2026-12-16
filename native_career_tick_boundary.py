"""原单次 Tick 完成 Store 和全部安装后签发的动作接力凭据。"""
import copy
from dataclasses import dataclass
import hashlib
import pickle
from weakref import WeakValueDictionary

_SEAL = object()
_COMPLETED = WeakValueDictionary()


def _digest(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()


def _state(action):
    from native_career_lifecycle import runtime_stamp
    from native_dungeon_units import rows
    e, owner = action.entry, action.owner
    return _digest((vars(owner.store.state), e.state, e.scope, e.generation, e.serial,
        runtime_stamp(e), owner.effect.powers, owner.cooldowns, owner.rng.getstate(),
        tuple((actor, id(node), node) for actor, node in rows(owner)),
        getattr(e, '_career_tick_cursor', None), owner.next_stage))


def begin(e, action):
    from native_career_action_read import active
    from native_career_lifecycle import runtime_stamp
    if action is None or active(e) is not action or action.entry is not e:
        raise ValueError('职业周期步骤须属于当前原动作')
    action.before.validate()
    if runtime_stamp(e) != action.before.lifecycle_stamp:
        raise ValueError('职业周期步骤之前已有其他生命周期变化')


def validate_proposal(p, action):
    from native_career_tick_owner import Tick, _SEAL as seal, _payload
    begin(action.entry, action)
    if (type(p) is not Tick or p.seal is not seal or _payload(p) != p.payload_sha256
            or p.owner is not action.owner or p.controller is not action.entry
            or p.action.action_read is not action or p.context['now'] != action.at
            or p.context['scope'] != action.scope
            or vars(p.action.before_store) != vars(action.before.before_store)
            or p.action.before_state != action.before.before_state):
        raise ValueError('职业周期提案不属于本次原动作和 Store')


@dataclass(frozen=True, eq=False)
class Completed:
    seal: object
    action: object
    proposal: object
    cursor: dict
    state: str
    signature: str

    @property
    def committed(self):
        return self.proposal.store is not self.action.before.before_store

    def digest(self):
        return _digest((id(self.action), id(self.proposal), self.proposal.payload_sha256,
                        self.cursor, self.state))

    def validate(self, action):
        from native_career_tick_owner import Tick, _SEAL as seal, _payload
        from native_career_action_owner import _fingerprint
        p = self.proposal
        e, owner = action.entry, action.owner
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or type(p) is not Tick or p.seal is not seal or _payload(p) != p.payload_sha256
                or p.action.payload_sha256 != _fingerprint(p.action)
                or p.owner is not owner or p.controller is not e or p.action.action_read is not action
                or vars(p.action.before_store) != vars(action.before.before_store)
                or owner.store.state is not p.store or not self.committed
                or p.context['now'] != action.at or p.context['scope'] != action.scope
                or e._career_action_installed.get(p.action.token) is not True
                or e._career_tick_cursor != self.cursor or _state(action) != self.state):
            raise ValueError('职业周期完成凭据或原单次安装状态已变化')
        action.boundary.validate(owner.document_mechanics)
        return self


def complete(p, action):
    """只由原 installed 尾部调用，原 action token 和 cursor 均须已安装。"""
    from native_career_mechanic_state import profile_fingerprint
    e = action.entry
    cursor = e._career_tick_cursor
    if (cursor['at'] != action.at or cursor['scope'] != e.scope
            or cursor['profile'] != profile_fingerprint(e.profile)
            or e._career_action_installed.get(p.action.token) is not True):
        raise ValueError('职业周期原安装尚未完成')
    receipt = Completed(_SEAL, action, p, copy.deepcopy(cursor), _state(action), '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return receipt
