"""师妹原后台事务的边界草稿、失败重试和完成凭据。"""
import copy
from dataclasses import dataclass
from weakref import WeakKeyDictionary, WeakValueDictionary

from native_career_action_read import active
from native_career_event_read import _hash
from native_career_lifecycle import runtime_stamp

_SEAL = object()
_PREPARED = WeakValueDictionary()
_WRITES = WeakKeyDictionary()
_COMPLETED = WeakValueDictionary()


def wall_at(action):
    mono, wall = action.clock_pair
    return wall + action.at - mono


def preparation_store(store, action):
    if action is None:
        return store
    source = copy.copy(store)
    now = wall_at(action)
    source.wall_clock = lambda: now
    return source


@dataclass(frozen=True, eq=False)
class PreparedChildrenBackground:
    seal: object
    children: object
    boundary: object
    before: object
    before_hash: str
    kind: str
    now: int
    proposal: object
    result: object
    profile: object
    old_profile: object
    revision: int
    rng: object
    signature: str

    def digest(self):
        return _hash((id(self.children), id(self.boundary), id(self.before),
            self.before_hash, self.kind, self.now, self.proposal, self.result,
            id(self.profile), self.profile, id(self.old_profile), self.revision, self.rng))

    def validate(self, action):
        owner, c = action.owner, action.owner.c
        if (self.seal is not _SEAL or _PREPARED.get(id(self)) is not self
                or self.signature != self.digest() or self.children is not c.children
                or self.children.mall is not owner.mall or owner.mall is not c.active[2]
                or self.children.mall.store is not owner.store
                or self.boundary is not action.boundary
                or self.before is not action.before.before_store
                or self.before_hash != action.before.store_sha
                or _hash(self.before) != self.before_hash
                or self.now != int(wall_at(action))):
            raise ValueError('师妹后台草稿不属于原owner、Store或动作边界')
        action.boundary.validate(owner.document_mechanics)
        if self.profile is not None and (
                self.children.prepare_profile != c.prepare_identity_profile
                or self.children.post_commit != c.sync_shenbing_profile):
            raise ValueError('师妹后台属性须沿原Coordinator回调')
        if owner.rng.getstate() != self.rng:
            raise ValueError('师妹后台改变了原战斗随机状态')
        return self

    def validate_before_commit(self, action):
        self.validate(action)
        if (action.owner.c.profile is not self.old_profile
                or action.entry.profile is not self.old_profile
                or action.entry._row_profile_revision != self.revision):
            raise ValueError('师妹后台提交前原profile身份或版本已变化')
        return self


def retry(children, action, kind):
    if action is None:
        return None
    action.validate()
    action.before.validate()
    prepared = children._background_pending
    if prepared is None:
        return None
    if prepared.boundary is not action.boundary:
        children._background_pending = None
        return None
    prepared.validate_before_commit(action)
    if prepared.kind != kind:
        raise ValueError('同一师妹后台边界不能改换结算种类')
    return prepared


def prepare(children, action, kind, proposed, result, now, profile=None):
    if action is None:
        return None
    action.validate()
    action.before.validate()
    proposal, result = copy.deepcopy((proposed, result))
    prepared = PreparedChildrenBackground(_SEAL, children, action.boundary,
        action.before.before_store, action.before.store_sha, kind, now,
        proposal, result, profile, action.entry.profile,
        action.entry._row_profile_revision, action.owner.rng.getstate(), '')
    object.__setattr__(prepared, 'signature', prepared.digest())
    _PREPARED[id(prepared)] = prepared
    prepared.validate(action)
    children._background_pending = prepared
    return prepared


def commit(prepared, action):
    """原提交会补记成就，使用本次实际IO墙钟封存其确定性增量。"""
    prepared.validate_before_commit(action)
    action.before.validate()
    if action in _WRITES:
        raise ValueError('一个师妹后台动作只能提交一次原Store')
    store = prepared.children.mall.store
    draft = copy.deepcopy(prepared.proposal)
    expected = copy.deepcopy(draft)
    expected.children['skills'].setdefault('request_ids', [])
    from achievement_events import record_changes
    source = copy.copy(store)
    io_wall = store.wall_clock()
    source.wall_clock = lambda: io_wall
    record_changes(prepared.before, expected, source)
    # 旧抽奖档首次补记的完成时间来自上述原函数，writer保留自然配对时钟。
    from fitting_lottery_shop import ACHIEVEMENTS
    from achievement_state import ensure
    lottery_ids = {str(aid) for aid in ACHIEVEMENTS}
    completed = draft.achievements.get('completed', {})
    timestamps = {key: value for key, value in expected.achievements.get('completed', {}).items()
                  if key in lottery_ids and key not in completed}
    if timestamps:
        ensure(draft)['completed'].update(timestamps)
    change = None
    if prepared.profile is not None:
        from native_cultivation_expiry_profile import prepare_children
        change = prepare_children(action.before, action, prepared.profile, expected)
    store._commit(draft)
    if store.state is not draft or draft != expected:
        raise ValueError('师妹后台原Store提交偏离封存草稿及原成就增量')
    _WRITES[action] = id(prepared), id(draft), _hash(expected), id(change)
    return expected, change


@dataclass(frozen=True, eq=False)
class CompletedChildrenBackground:
    seal: object
    action: object
    prepared: object
    proposal: object
    after: object
    profile: object
    powers: dict
    profile_install: object
    packets: tuple
    signature: str

    @property
    def committed(self):
        return True

    @property
    def kind(self):
        return self.prepared.kind

    def digest(self):
        return _hash((id(self.action), id(self.prepared), self.prepared.signature,
            self.proposal, id(self.after), self.after, id(self.profile), self.profile,
            self.powers, id(self.profile_install), self.packets))

    def validate(self, action):
        p, owner = self.prepared, action.owner
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or self.after is not owner.store.state or self.after is p.before
                or self.after != self.proposal or self.profile is not p.profile):
            raise ValueError('师妹后台完成凭据不属于本次原提交')
        p.validate(action)
        if _WRITES.get(action) != (id(p), id(self.after), _hash(self.proposal), id(self.profile_install)):
            raise ValueError('师妹后台缺少原writer成功结果及完整草稿封存')
        items, effect = owner.mall.items, owner.effect
        from equipment_state import active_container
        if (items is not owner.c.active[1] or effect is not action.before.effect
                or items.bag.items != {(item.container, item.position): item for item in self.after.items}
                or list(items.equipment) != self.after.equipped
                or items.active_equipment_container != active_container(self.after.cultivation['equipment'])
                or items.bag_slots != self.after.bag_slots
                or items.transfers.bag_slots != self.after.bag_slots
                or items.installed_bags != tuple(self.after.installed_bags)
                or effect.ready_at != self.after.ready_at or effect.powers != self.powers):
            raise ValueError('师妹后台原背包、资源或冷却未完整安装')
        powers = dict(action.before.before_effect)
        powers.update(self.proposal.powers)
        if self.profile is not None:
            maximum = self.profile['powers'][3]
            powers[3] = (min(powers[3][0], maximum), maximum)
        if self.powers != powers or action.entry._row_profile_revision != p.revision + (self.profile is not None):
            raise ValueError('师妹后台资源或职业属性版本偏离原安装')
        if self.profile_install is not None:
            self.profile_install.validate(action, self)
        else:
            if (self.profile is not None or owner.c.profile is not p.old_profile
                    or action.entry.profile is not p.old_profile):
                raise ValueError('师妹后台缺少原属性安装凭据')
            expected = copy.copy(action.before)
            expected.before_store = self.after
            expected.store_sha = _hash(self.after)
            expected.before_effect = self.powers
            expected.powers = dict(self.powers)
            expected.powers.update(self.after.powers)
            expected.validate()
            if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
                raise ValueError('师妹后台改变了原职业阶段')
            from native_dungeon_units import rows
            targets = dict(rows(owner))
            if (targets.keys() != action.before.targets.keys()
                    or any(targets[actor] is not node or node != before
                           for actor, (node, before) in action.before.targets.items())):
                raise ValueError('师妹后台改变了原目标状态或身份')
        return self


def complete(prepared, action, packets, proposal, change):
    installed = None if change is None else change.complete(action)
    receipt = CompletedChildrenBackground(_SEAL, action, prepared, proposal,
        prepared.children.mall.store.state, prepared.profile,
        dict(action.owner.effect.powers), installed, tuple(packets), '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    prepared.children._background_pending = None
    return receipt


def poll(coordinator, kind):
    action = active(coordinator.dungeon)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('师妹后台步骤须属于当前阿筑原动作')
    action.validate()
    action.before.validate()
    children = coordinator.children
    callbacks = dict(care=children.poll_care, lessons=children.poll_lessons,
                     quests=children.poll_quests)
    return callbacks[kind](action=action)
