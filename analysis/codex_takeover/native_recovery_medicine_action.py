"""回复药品原单次 Store 与背包、资源、持久化期限的动作完成凭据。"""
import copy
from dataclasses import dataclass
from weakref import WeakValueDictionary

from native_career_action_read import active
from native_career_event_read import _hash
from native_career_lifecycle import runtime_stamp

_SEAL = object()
_COMPLETED = WeakValueDictionary()


def times(store, action):
    if action is None:
        return store.mono_clock(), store.wall_clock()
    action.validate()
    if action.owner.store is not store:
        raise ValueError('回复药品时钟须属于原动作 Store')
    mono, wall = action.clock_pair
    return action.at, wall + action.at - mono


@dataclass(frozen=True, eq=False)
class CompletedMedicine:
    seal: object
    action: object
    mall: object
    request: object
    proposal: object
    after: object
    powers: dict
    packets: tuple
    signature: str

    @property
    def committed(self):
        return True

    def digest(self):
        return _hash((id(self.action), id(self.mall), self.request, self.proposal,
                      self.after, self.powers, self.packets))

    def validate(self, action):
        owner, mall = action.owner, self.mall
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or mall is not owner.mall or mall is not owner.c.active[2]
                or mall.store is not owner.store or owner.store.state is not self.after
                or self.after is action.before.before_store):
            raise ValueError('回复药品完成凭据不属于本次原动作和提交')
        if self.request is not None:
            action.boundary.validate_request(owner.c, 0x3e80, self.request)
        # 原 Store 可在 observe_request 内合并成就，药品其他字段须等于原草稿。
        if ({key: value for key, value in vars(self.after).items() if key != 'achievements'}
                != {key: value for key, value in vars(self.proposal).items() if key != 'achievements'}):
            raise ValueError('回复药品提交结果偏离原消耗、回复或期限草稿')
        items, state = mall.items, self.after
        effect = items.bag.effect_handler
        if (items is not owner.c.active[1] or effect is not action.before.effect
                or items.bag.items != {(item.container, item.position): item for item in state.items}
                or list(items.equipment) != state.equipped
                or effect.powers != self.powers or effect.ready_at != state.ready_at
                or items.bag_slots != state.bag_slots or items.installed_bags != tuple(state.installed_bags)):
            raise ValueError('回复药品原背包、资源或冷却未完整安装')
        expected = copy.copy(action.before)
        expected.before_store = self.after
        expected.store_sha = _hash(self.after)
        expected.before_effect = self.powers
        expected.powers = dict(self.powers)
        expected.powers.update(self.after.powers)
        expected.validate()
        if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
            raise ValueError('回复药品改变了原职业阶段')
        from native_dungeon_units import rows
        targets = dict(rows(owner))
        if (targets.keys() != action.before.targets.keys()
                or any(targets[actor] is not node or node != before
                       for actor, (node, before) in action.before.targets.items())):
            raise ValueError('回复药品改变了原目标状态或身份')
        return self


def prepare(coordinator, action, draft, *, request=None):
    if action is None:
        return None
    action.validate()
    action.before.validate()
    mall = coordinator.active[2]
    if action.owner.c is not coordinator or action.owner.store is not mall.store:
        raise ValueError('回复药品须使用本角色原 Store')
    if request is not None:
        action.boundary.validate_request(coordinator, 0x3e80, request)
    powers = dict(action.before.before_effect)
    powers.update(draft.powers)
    return action, mall, request, copy.deepcopy(draft), powers


def complete(prepared, packets):
    action, mall, request, draft, powers = prepared
    receipt = CompletedMedicine(_SEAL, action, mall, request, draft, mall.store.state,
                                powers, tuple(packets), '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return receipt


def poll(coordinator):
    from native_recovery_medicine import _poll
    action = active(coordinator.active[0].entry_skills)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('回复药品步骤须属于当前阿筑原动作')
    action.before.validate()
    return _poll(coordinator, action)
