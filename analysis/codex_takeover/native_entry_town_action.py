"""阿筑原动作边界上的镇派窗口撤销与原属性面板刷新。"""
import copy
from dataclasses import dataclass
import hashlib
import pickle
from weakref import WeakValueDictionary

from native_career_action_read import active
from native_career_lifecycle import runtime_stamp
from native_zhenpai_recast import poll as recast_poll
from native_zhenpai_combat import panel_update

_SEAL = object()
_COMPLETED = WeakValueDictionary()


def _prepare(entry, state, panel, at):
    worker = copy.copy(entry)
    worker.state = copy.deepcopy(state)
    worker._town_panel_bonus = copy.deepcopy(panel)
    packets = recast_poll(worker, at=at)
    packets.extend(panel_update(worker, worker.state, at))
    return worker.state, worker._town_panel_bonus, tuple(packets)


@dataclass(frozen=True, eq=False)
class CompletedTown:
    seal: object
    action: object
    at: float
    cooldown_owner: object
    panel_before: dict
    state: object
    panel_after: dict
    packets: tuple
    rng: object
    signature: str

    @property
    def committed(self):
        return False

    def digest(self):
        before = self.action.before
        return hashlib.sha256(pickle.dumps((id(self.action), id(before), self.at,
            id(self.cooldown_owner), before.before_state, before.lifecycle_stamp,
            before.headers, self.panel_before, self.state, self.panel_after,
            self.packets, self.rng), protocol=5)).hexdigest()

    def validate(self, action):
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or self.at != action.at or self.at != action.boundary.received_ns / 1_000_000_000):
            raise ValueError('镇派完成凭据的原动作、时间或封存结果已变化')
        action.boundary.validate(action.owner.document_mechanics)
        entry = action.entry
        if (getattr(entry, '_town_cooldown_owner', None) is not self.cooldown_owner
                or self.cooldown_owner is not None and self.cooldown_owner is not action.owner):
            raise ValueError('镇派完成凭据的原冷却 owner 已变化')
        expected = copy.copy(action.before)
        expected.before_state = self.state
        expected.validate()
        state, panel, packets = _prepare(entry, action.before.before_state, self.panel_before, self.at)
        if (self.state != state or self.panel_after != panel or self.packets != packets
                or entry.state != state or entry._town_panel_bonus != panel
                or runtime_stamp(entry) != action.before.lifecycle_stamp
                or action.owner.rng.getstate() != self.rng):
            raise ValueError('镇派完成凭据包含窗口撤销或面板刷新以外的变化')
        from native_dungeon_units import rows
        targets = dict(rows(action.owner))
        if (targets.keys() != action.before.targets.keys()
                or any(targets[actor] is not node or node != before
                       for actor, (node, before) in action.before.targets.items())):
            raise ValueError('镇派完成凭据的原目标已变化')
        return self


def poll(coordinator):
    """返回原反馈包与完成凭据，供 Coordinator 注册并继续原动作窗口。"""
    owner = coordinator.dungeon
    action = active(owner)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('镇派步骤须属于当前阿筑原动作')
    action.before.validate()
    entry = action.entry
    if runtime_stamp(entry) != action.before.lifecycle_stamp:
        raise ValueError('镇派步骤之前已有其他生命周期变化')
    cooldown_owner = getattr(entry, '_town_cooldown_owner', None)
    if cooldown_owner is not None and cooldown_owner is not owner:
        raise ValueError('镇派步骤的冷却须属于当前动作 owner')
    panel_before = copy.deepcopy(entry._town_panel_bonus)
    rng = owner.rng.getstate()
    state, panel, packets = _prepare(entry, action.before.before_state, panel_before, action.at)
    if state == action.before.before_state and panel == panel_before and not packets:
        return [], None
    entry.state = state
    entry._town_panel_bonus = panel
    receipt = CompletedTown(_SEAL, action, action.at, cooldown_owner, panel_before,
                            copy.deepcopy(state), copy.deepcopy(panel), packets, rng, '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return list(packets), receipt
