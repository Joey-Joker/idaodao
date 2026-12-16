"""原背包移动和即时恢复在阿筑动作内准备、提交并安装。"""
import copy
from dataclasses import dataclass
from weakref import WeakValueDictionary

from native_career_event_read import _hash
from native_career_lifecycle import runtime_stamp
from native_power4 import inventory_powers

_SEAL = object()
_COMPLETED = WeakValueDictionary()


@dataclass(frozen=True, eq=False)
class CompletedInventory:
    seal: object
    action: object
    items: object
    request: bytes
    proposal: object
    after: object
    powers: dict
    ready_at: dict
    next_guid: int
    last_effect: object
    transfer_result: object
    packets: tuple
    signature: str

    @property
    def committed(self):
        return True

    def digest(self):
        return _hash((id(self.action), id(self.items), self.request, self.proposal,
            self.after, self.powers, self.ready_at, self.next_guid, self.last_effect,
            self.transfer_result, self.packets))

    def validate(self, action):
        owner = action.owner
        items = self.items
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or items is not owner.c.active[1] or items is not owner.mall.items
                or owner.store.state is not self.after
                or self.after is action.before.before_store):
            raise ValueError('背包完成凭据不属于本次原请求和提交')
        action.boundary.validate_request(owner.c, 0x3e80, self.request)
        if ({key: value for key, value in vars(self.after).items() if key != 'achievements'}
                != {key: value for key, value in vars(self.proposal).items() if key != 'achievements'}):
            raise ValueError('背包提交结果偏离原操作草稿')
        effect = items.bag.effect_handler
        if (items.bag.items != {(item.container, item.position): item for item in self.after.items}
                or effect.powers != self.powers or effect.ready_at != self.ready_at
                or inventory_powers(effect.powers) != self.after.powers
                or effect.ready_at != self.after.ready_at
                or list(items.equipment) != self.after.equipped
                or items.transfers.next_guid != self.next_guid
                or effect.last_effect != self.last_effect
                or items.transfers.last_result != self.transfer_result):
            raise ValueError('原背包、资源、冷却或分堆分配器未完成安装')
        expected = copy.copy(action.before)
        expected.before_store = self.after
        expected.store_sha = _hash(self.after)
        expected.before_effect = self.powers
        expected.powers = dict(self.powers)
        expected.powers.update(self.after.powers)
        expected.validate()
        if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
            raise ValueError('背包操作改变了原职业阶段')
        from native_dungeon_units import rows
        targets = dict(rows(owner))
        if (targets.keys() != action.before.targets.keys()
                or any(targets[actor] is not node or node != before
                       for actor, (node, before) in action.before.targets.items())):
            raise ValueError('背包操作改变了原目标')
        return self


def handle(items, inner, action):
    from native_gameplay import Items
    from native_item_effects import ItemEffects
    from native_items import Inventory
    from native_inventory_transfer import BagTransfers
    from native_purchase_store import transaction_lock

    action.validate()
    action.before.validate()
    action.boundary.validate_request(action.owner.c, 0x3e80, inner)
    if (type(items) is not Items or type(items.bag) is not Inventory
            or type(items.bag.effect_handler) is not ItemEffects
            or type(items.transfers) is not BagTransfers
            or items is not action.owner.mall.items):
        raise ValueError('背包动作须使用本角色原 Items/Inventory/ItemEffects')
    store = action.owner.store
    worker = copy.copy(items)
    worker.bag = copy.copy(items.bag)
    worker.bag.items = dict(items.bag.items)
    worker.bag.effect_handler = effect = copy.copy(items.bag.effect_handler)
    effect.powers = dict(effect.powers)
    effect.ready_at = dict(effect.ready_at)
    effect.clock = lambda: action.at
    worker.transfers = copy.copy(items.transfers)
    worker.transfers.inventory = worker.bag
    events = []
    worker.emit = lambda event, **fields: events.append((event, fields))
    drafts = []

    def prepare_inventory():
        drafts.append(store.inventory_proposal(worker.bag.items.values(),
            inventory_powers(effect.powers), effect.ready_at, equipped=worker.equipment))

    worker.persist = prepare_inventory
    packets = worker.handle_request(0x3e80, inner)
    if not drafts:
        return packets
    if len(drafts) != 1:
        raise ValueError('单次原背包请求产生了多个持久化草稿')
    proposal = drafts[0]
    planned = copy.deepcopy(proposal)
    with transaction_lock(store):
        action.before.validate()
        store.assert_current_save()
        store._commit(proposal)
    items.bag.items = worker.bag.items
    items.bag.last_request = worker.bag.last_request
    items.bag.effect_handler.powers = effect.powers
    items.bag.effect_handler.ready_at = effect.ready_at
    items.bag.effect_handler.last_effect = effect.last_effect
    items.transfers.next_guid = worker.transfers.next_guid
    items.transfers.last_request = worker.transfers.last_request
    items.transfers.last_result = worker.transfers.last_result
    receipt = CompletedInventory(_SEAL, action, items, inner, planned, store.state,
        dict(effect.powers), dict(effect.ready_at), worker.transfers.next_guid,
        copy.deepcopy(effect.last_effect), copy.deepcopy(worker.transfers.last_result),
        tuple(packets), '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    action.record_inventory(receipt)
    for event, fields in events:
        items.emit(event, **fields)
    return packets
