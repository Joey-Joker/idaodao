"""原已提交目标路径在动作时刻推进，并认证零存档的坐标安装。"""
import copy
from dataclasses import dataclass
from weakref import WeakValueDictionary

from native_career_action_read import active
from native_career_event_read import _hash
from native_career_lifecycle import runtime_stamp
import native_career_target_motion_bridge as bridge_module

_SEAL = object()
_COMPLETED = WeakValueDictionary()


def _leases(service):
    return tuple((actor, id(lease), {key: id(value) if key in ('path', 'node', 'source_phase')
        else copy.deepcopy(value) for key, value in lease.items()})
        for actor, lease in service.active.items())


def _validate_before_targets(action):
    action.before.validate()
    from native_dungeon_units import rows
    current = dict(rows(action.owner))
    if (current.keys() != action.before.targets.keys()
            or any(current[actor] is not node or current[actor] != state
                   for actor, (node, state) in action.before.targets.items())):
        raise ValueError('目标路径推进前目标身份或状态已变化')


@dataclass(frozen=True, eq=False)
class CompletedMotion:
    seal: object
    action: object
    bridge: object
    before: tuple
    after: tuple
    targets: dict
    packets: tuple
    signature: str

    @property
    def committed(self):
        return False

    def digest(self):
        return _hash((id(self.action), id(self.bridge), self.before, self.after,
                      self.targets, self.packets))

    def validate(self, action):
        service = self.bridge.service
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or getattr(action.entry, bridge_module.ATTR, {}).get(id(action.owner)) is not self.bridge
                or self.bridge.owner is not action.owner or self.bridge.e is not action.entry
                or _leases(service) != self.after
                or runtime_stamp(action.entry) != action.before.lifecycle_stamp):
            raise ValueError('目标路径推进凭据或原运动来源已变化')
        action.before.validate()
        from native_dungeon_units import rows
        current = dict(rows(action.owner))
        if (current.keys() != action.before.targets.keys()
                or any(current[actor] is not node or current[actor] != self.targets[actor]
                       for actor, (node, _) in action.before.targets.items())):
            raise ValueError('目标路径推进包含其他目标身份或状态变化')
        return self


def poll(coordinator, bridge):
    action = active(coordinator.dungeon)
    if (action is None or type(bridge) is not bridge_module.Bridge
            or bridge.owner is not action.owner or bridge.e is not action.entry
            or getattr(action.entry, bridge_module.ATTR, {}).get(id(action.owner)) is not bridge):
        raise ValueError('目标路径推进须属于本动作原地形桥')
    _validate_before_targets(action)
    service = bridge.service
    before = _leases(service)
    rows, packets = service.prepare_poll(action.at)
    if not rows:
        return [], None
    targets = {actor: copy.deepcopy(state) for actor, (_, state) in action.before.targets.items()}
    for actor, lease, node, after, updated, keep in rows:
        if node is not None:
            if action.before.targets[actor][0] is not node:
                raise ValueError('目标路径推进不属于动作前原目标')
            targets[actor] = after
    _validate_before_targets(action)
    service.install_poll(rows)
    receipt = CompletedMotion(_SEAL, action, bridge, before, _leases(service),
        targets, packets, '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return list(packets), receipt
