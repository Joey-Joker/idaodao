"""由原已提交后台事务调用属性安装，保留前窗口及实际清理凭据。"""
import copy
from dataclasses import dataclass
from weakref import WeakValueDictionary

from native_career_event_read import EventReadWindow, _hash
from native_career_lifecycle import runtime_stamp
from native_career_mechanic_state import profile_fingerprint

_SEAL = object()
_PREPARED = WeakValueDictionary()


def _skills(coordinator):
    skills = coordinator.active[0]
    entry = skills.entry_skills
    return _hash((skills.profile, skills.resources, skills.entries,
        skills.learn_packet, skills.groups, skills.spells, skills.pending,
        skills.seen, entry.profile, entry._row_profile_revision,
        entry._town_panel_bonus, getattr(entry, '_career_cleanup', ()),
        getattr(entry, '_bianfu_cleanup', ()), runtime_stamp(entry)))


@dataclass(eq=False)
class ProfileChange:
    seal: object
    action: object
    before: object
    old_profile: object
    profile: object
    profile_hash: str
    proposed: object
    revision: int
    targets: dict
    rng: object
    provider: object
    equipment_effects: object = None
    effects: object = None
    signature: str = ''
    snapshot: object = None
    skills: str | None = None
    packets: tuple = ()
    completion_hash: str | None = None

    def digest(self):
        from native_fashion_expiry_action import _stage_digest
        effects = None if self.effects is None else (id(self.effects), self.effects.signature)
        return _hash((id(self.action), id(self.before), id(self.old_profile), id(self.profile),
            self.profile_hash, self.proposed, self.revision, self.targets, self.rng,
            id(self.provider), effects, _stage_digest(self.equipment_effects)))

    def _validate_source(self, action):
        if (self.seal is not _SEAL or _PREPARED.get(id(self)) is not self
                or action is not self.action or action.before is not self.before
                or self.signature != self.digest()
                or _hash(self.profile) != self.profile_hash):
            raise ValueError('到期属性安装须来自原准备能力与确切profile')
        action.boundary.validate(action.owner.document_mechanics)
        if self.effects is None:
            c = action.owner.c
            if ((self.provider is not c.cultivation and self.provider is not c.children)
                    or self.provider.post_commit != c.sync_shenbing_profile):
                raise ValueError('后台属性安装须绑定原养成或师妹回调')
        if self.effects is not None:
            from native_fashion_expiry_action import CompletedFashionEffects
            if type(self.effects) is not CompletedFashionEffects:
                raise ValueError('衣柜属性安装缺少原效果完成凭据')
            self.effects.validate_source(action)
            prepared=self.effects.prepared
            if prepared.primary_profile is not None and (self.profile is not prepared.primary_profile
                    or self.proposed.powers!=prepared.primary_proposal.powers):
                raise ValueError('持有称号属性安装偏离已提交的原HPMP与封存profile')

    def _validate_targets(self):
        from native_dungeon_units import rows
        current = dict(rows(self.action.owner))
        if (current.keys() != self.before.targets.keys()
                or any(current[actor] is not node or current[actor] != self.targets[actor]
                       for actor, (node, _) in self.before.targets.items())):
            raise ValueError('到期属性清理改变了原目标或预定路径取消以外的字段')

    def install(self, action):
        self._validate_source(action)
        action.validate()
        if self.snapshot is not None:
            raise ValueError('到期属性原安装只能执行一次')
        owner, c = action.owner, action.owner.c
        if action.entry.profile is not self.old_profile or c.profile is not self.old_profile:
            raise ValueError('到期属性安装之前原profile身份已变化')
        if self.effects is None:
            if owner.store.state is self.before.before_store or owner.store.state != self.proposed:
                raise ValueError('到期属性安装缺少原成功Store')
            # _restore 只安装已准备的库存及资源，职业profile尚是原窗口版本。
            restored = copy.copy(self.before)
            restored.before_store = owner.store.state
            restored.store_sha = _hash(owner.store.state)
            restored.before_effect = dict(self.before.before_effect)
            restored.before_effect.update(self.proposed.powers)
            restored.powers = dict(restored.before_effect)
            restored.validate()
            if runtime_stamp(action.entry) != self.before.lifecycle_stamp:
                raise ValueError('到期属性安装之前职业生命周期已变化')
            expected = dict(restored.before_effect)
            callback = self.provider.post_commit
            if callback != c.sync_shenbing_profile:
                raise ValueError('到期属性须由原Coordinator安装')
        else:
            self.effects.validate_before_profile(action)
            if (self.effects.fashion is not c.fashion or owner.store.state is not self.effects.after
                    or owner.store.state != self.proposed):
                raise ValueError('衣柜到期属性安装的原效果或Store已变化')
            expected = dict(self.effects.powers)
            callback = c.sync_shenbing_profile
        from native_dungeon_units import rows
        current = dict(rows(owner))
        if any(current[actor] is not node or current[actor] != state
               for actor, (node, state) in self.before.targets.items()):
            raise ValueError('到期属性安装之前目标已变化')
        store_after = owner.store.state
        equipment_packets=[] if self.equipment_effects is None else self.equipment_effects.install()
        action._cultivation_profile_install = self
        try:
            packets = [*equipment_packets,*callback(self.profile)]
        finally:
            action._cultivation_profile_install = None
        if (owner.store.state is not store_after or owner.store.state != self.proposed or c.profile is not self.profile
                or action.entry.profile is not self.profile
                or action.entry._row_profile_revision != self.revision + 1
                or owner.cooldowns != self.before.before_cooldowns
                or owner.rng.getstate() != self.rng):
            raise ValueError('原到期属性安装包含额外Store、冷却或随机状态变化')
        maximum = self.profile['powers'][3]
        expected[3] = (min(expected[3][0], maximum), maximum)
        if owner.effect.powers != expected:
            raise ValueError('原到期属性安装的最终资源不符')
        self._validate_targets()
        action.validate()
        context = copy.deepcopy(self.before.context)
        context.update(position=action.position, wire_position=action.wire_position,
            powers=expected, now=action.at)
        self.snapshot = EventReadWindow(owner, action.entry, context)
        self.skills = _skills(c)
        self.packets = tuple(packets)
        self.completion_hash = _hash((id(self.snapshot), self.skills, self.packets,
            self.snapshot.lifecycle_stamp))
        return list(self.packets)

    def complete(self, action):
        self._validate_source(action)
        if self.snapshot is None:
            raise ValueError('到期属性尚未经过原安装回调')
        self.validate(action, None)
        return self

    def validate(self, action, receipt):
        self._validate_source(action)
        if (self.snapshot is None or self.completion_hash != _hash((id(self.snapshot),
                self.skills, self.packets, self.snapshot.lifecycle_stamp))
                or _skills(action.owner.c) != self.skills
                or action.owner.c.profile is not self.profile
                or action.entry.profile is not self.profile
                or action.owner.rng.getstate() != self.rng):
            raise ValueError('到期属性完成状态或清理反馈已变化')
        self.snapshot.validate()
        self._validate_targets()
        if receipt is not None and (receipt.profile != self.profile
                or receipt.after is not self.snapshot.before_store
                or receipt.proposal != self.proposed):
            raise ValueError('到期属性完成凭据不属于同一原Store')
        return self


def prepare(before, action, profile, proposed, *, effects=None, provider=None, equipment_effects=None):
    action.validate()
    if action.before is not before or before.owner is not action.owner:
        raise ValueError('到期属性准备须使用原动作前窗口')
    if provider is None:
        provider = action.owner.c.cultivation
    if effects is None:
        before.validate()
    else:
        from native_fashion_expiry_action import CompletedFashionEffects
        if type(effects) is not CompletedFashionEffects:
            raise ValueError('衣柜属性准备缺少原效果完成凭据')
        effects.validate_before_profile(action)
        if effects.fashion is not action.owner.c.fashion or effects.proposal != proposed:
            raise ValueError('衣柜属性准备须对应本次原效果及Store草稿')
    from native_career_target_motion_bridge import ATTR
    if equipment_effects is not None:
        from native_fashion_mount import WardrobeSpeedChange
        from native_career_speed_owner import validate
        if (provider is not action.owner.c.cultivation or effects is not None
                or type(equipment_effects) is not WardrobeSpeedChange
                or equipment_effects.controller is not action.entry
                or equipment_effects.before!=before.before_state
                or equipment_effects.speed is None
                or equipment_effects.speed.action_read is not action
                or equipment_effects.speed.expected_store!=proposed):
            raise ValueError('实体装备到期效果须属于本次原动作与草稿')
        validate(equipment_effects.speed)
    targets = {actor: copy.deepcopy(state) for actor, (_, state) in before.targets.items()}
    if profile_fingerprint(profile) != before.profile:
        for bridge in getattr(action.entry, ATTR, {}).values():
            service = copy.copy(bridge.service)
            service.epoch += 1
            changes, _ = service.prepare_poll(action.at)
            for actor, _, node, after, _, _ in changes:
                if node is not None:
                    if actor not in before.targets or before.targets[actor][0] is not node:
                        raise ValueError('到期属性路径清理含非本场目标')
                    targets[actor] = after
    prepared = ProfileChange(_SEAL, action, before, action.entry.profile, profile, _hash(profile),
        copy.deepcopy(proposed), action.entry._row_profile_revision,
        targets, action.owner.rng.getstate(), provider, effects=effects, equipment_effects=equipment_effects)
    prepared.signature = prepared.digest()
    _PREPARED[id(prepared)] = prepared
    return prepared


def prepare_fashion(before, action, profile, effects):
    return prepare(before, action, profile, effects.proposal, effects=effects)


def prepare_children(before, action, profile, proposed):
    c = action.owner.c
    if (c.children.prepare_profile != c.prepare_identity_profile
            or c.children.post_commit != c.sync_shenbing_profile):
        raise ValueError('师妹属性准备须使用原Coordinator回调')
    return prepare(before, action, profile, proposed, provider=c.children)


def owns_profile_change(owner, entry):
    """原回调正在从旧Entry属性切换到本次已提交的新属性。"""
    from native_career_action_read import active
    action = active(owner)
    change = None if action is None else getattr(action, '_cultivation_profile_install', None)
    if type(change) is not ProfileChange:
        return False
    change._validate_source(action)
    return (entry is action.entry and entry.profile is change.old_profile
        and owner.c.profile is change.profile
        and profile_fingerprint(entry.profile) == change.before.profile
        and owner.store.state == change.proposed)
