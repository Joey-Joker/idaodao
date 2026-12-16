"""原物品到期事务在阿筑动作边界内的完成凭据。"""
import copy
from dataclasses import dataclass
from weakref import WeakValueDictionary

from native_career_action_read import active
from native_career_event_read import _hash
from native_career_lifecycle import runtime_stamp
from native_item_lifetime import epoch_seconds, expires_at
from wenxin_item import COLLECTION_CONTAINER, without_owned_items

_SEAL = object()
_COMPLETED = WeakValueDictionary()


def wall_at(action):
    mono, wall = action.clock_pair
    return wall + action.at - mono


def _proposal(before, now):
    expired = tuple(item for item in [*before.items, *before.equipped, *before.wenxin_collection]
                    if (deadline := expires_at(item)) and deadline <= now)
    guids = {item.guid for item in expired}
    draft = copy.deepcopy(before)
    draft.items = [item for item in draft.items if item.guid not in guids]
    draft.equipped = [item for item in draft.equipped if item.guid not in guids]
    draft.wenxin_collection = [item for item in draft.wenxin_collection if item.guid not in guids]
    draft.cultivation['fusion'] = without_owned_items(draft.cultivation['fusion'], guids)
    changed = draft.cultivation['fusion'] != before.cultivation['fusion']
    needs_profile = changed or any(item.container not in (2, COLLECTION_CONTAINER) for item in expired)
    return expired, draft, changed, needs_profile


@dataclass(frozen=True, eq=False)
class CompletedCultivationExpiry:
    seal: object
    action: object
    cultivation: object
    now: int
    expired: tuple
    proposal: object
    after: object
    profile: object
    powers: dict
    profile_revision: int
    packets: tuple
    profile_install: object
    rng: object
    signature: str

    @property
    def committed(self):
        return True

    def digest(self):
        return _hash((id(self.action), id(self.action.before), id(self.cultivation),
            id(self.action.boundary), self.action.at, self.action.clock_pair,
            self.now, self.expired, self.proposal, id(self.after), self.after,
            self.profile, self.powers, self.profile_revision, self.packets,
            id(self.profile_install), self.rng))

    def validate(self, action):
        owner, c = action.owner, action.owner.c
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or self.cultivation is not c.cultivation
                or self.cultivation.mall is not owner.mall or owner.mall is not c.active[2]
                or self.after is not owner.store.state or self.after is action.before.before_store
                or action.at != action.boundary.received_ns / 1_000_000_000
                or self.now != epoch_seconds(wall_at(action))):
            raise ValueError('物品到期完成凭据不属于原动作、期限或Store')
        action.boundary.validate(owner.document_mechanics)
        if _hash(action.before.before_store) != action.before.store_sha:
            raise ValueError('物品到期原Store捕获被修改')
        if owner.rng.getstate() != self.rng:
            raise ValueError('物品到期改变了原战斗随机状态')
        expired, draft, changed, needs_profile = _proposal(action.before.before_store, self.now)
        if (expired != self.expired or needs_profile != (self.profile is not None)
                or needs_profile != (self.profile_install is not None)):
            raise ValueError('物品到期集合或原profile更新条件已改变')
        if needs_profile:
            from progression_state import scaled_powers
            draft.powers = scaled_powers(action.before.before_store.powers, self.profile)
        if draft != self.proposal or self.after != self.proposal:
            raise ValueError('物品到期提交包含原删除、交融清理和资源重算以外的变化')
        from original_bag_layout import update_packets
        cleared = tuple(update_packets([], [(item.container, item.position) for item in expired]))
        if self.packets[:len(cleared)] != cleared:
            raise ValueError('物品到期反馈未保留原清槽包')
        items, effect = owner.mall.items, owner.effect
        if (items.bag.items != {(item.container, item.position): item for item in self.after.items}
                or list(items.equipment) != self.after.equipped
                or effect.powers != self.powers or effect.ready_at != self.after.ready_at
                or items.bag_slots != self.after.bag_slots
                or items.installed_bags != tuple(self.after.installed_bags)):
            raise ValueError('物品到期原背包、已穿装备或资源未完成安装')
        expected_powers = dict(action.before.before_effect)
        expected_powers.update(self.proposal.powers)
        if self.profile is not None:
            maximum = self.profile['powers'][3]
            expected_powers[3] = (min(expected_powers[3][0], maximum), maximum)
        if self.powers != expected_powers:
            raise ValueError('物品到期最终资源偏离原_restore/post_commit规则')
        if action.entry._row_profile_revision != self.profile_revision:
            raise ValueError('物品到期职业资源版本已变化')
        if self.profile_install is not None:
            self.profile_install.validate(action, self)
        else:
            expected = copy.copy(action.before)
            expected.before_store = self.after
            expected.store_sha = _hash(self.after)
            expected.before_effect = self.powers
            expected.powers = dict(self.powers)
            expected.powers.update(self.after.powers)
            expected.validate()
            if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
                raise ValueError('普通物品到期改变了原职业阶段')
            from native_dungeon_units import rows
            targets = dict(rows(owner))
            if (targets.keys() != action.before.targets.keys()
                    or any(targets[actor] is not node or node != before
                           for actor, (node, before) in action.before.targets.items())):
                raise ValueError('普通物品到期改变了原目标')
        return self


def prepare(cultivation, action, now, expired, draft, profile, plans_changed, packets, *, equipment_effects=None):
    action.validate()
    action.before.validate()
    c = action.owner.c
    if cultivation is not c.cultivation or cultivation.mall.store is not action.owner.store:
        raise ValueError('物品到期须来自本角色原Cultivation')
    if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
        raise ValueError('物品到期准备前原职业阶段已变化')
    from native_dungeon_units import rows
    targets = dict(rows(action.owner))
    if (targets.keys() != action.before.targets.keys()
            or any(targets[actor] is not node or node != before
                   for actor, (node, before) in action.before.targets.items())):
        raise ValueError('物品到期准备前原目标已变化')
    expected_expired, expected, changed, needs_profile = _proposal(action.before.before_store, now)
    if (tuple(expired) != expected_expired or plans_changed != changed
            or needs_profile != (profile is not None) or now != epoch_seconds(wall_at(action))):
        raise ValueError('物品到期准备未沿原时效字段')
    profile_change = None
    if profile is not None:
        if (cultivation.prepare_profile != c.prepare_cultivation_profile
                or cultivation.post_commit != c.sync_shenbing_profile):
            raise ValueError('已穿到期须使用原Coordinator profile回调')
        from progression_state import scaled_powers
        expected.powers = scaled_powers(action.before.before_store.powers, profile)
    if draft != expected:
        raise ValueError('物品到期准备草稿含原规则以外的变化')
    from original_bag_layout import update_packets
    if packets != update_packets([], [(item.container, item.position) for item in expired]):
        raise ValueError('物品到期准备反馈不等于原清槽包')
    if profile is not None:
        from native_cultivation_expiry_profile import prepare as prepare_profile
        profile_change = prepare_profile(action.before, action, profile, expected, equipment_effects=equipment_effects)
    return (action, cultivation, now, expected_expired, copy.deepcopy(draft),
            copy.deepcopy(profile), action.entry._row_profile_revision, profile_change,
            action.owner.rng.getstate())


def complete(prepared, packets):
    action, cultivation, now, expired, draft, profile, revision, profile_change, rng = prepared
    profile_install = None
    if profile_change is not None:
        profile_install = profile_change.complete(action)
    receipt = CompletedCultivationExpiry(_SEAL, action, cultivation, now, expired,
        draft, cultivation.mall.store.state, profile, dict(action.owner.effect.powers),
        revision + (profile is not None), tuple(packets), profile_install, rng, '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return receipt


def poll(coordinator):
    action = active(coordinator.dungeon)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('物品到期步骤须属于当前阿筑原动作')
    action.before.validate()
    return coordinator.cultivation._expire_items(action)
