"""原衣柜到期、骑乘清理及属性回调的动作完成凭据。"""
import copy
from dataclasses import dataclass
from weakref import WeakValueDictionary

from native_career_action_read import active
from native_career_event_read import _hash
from native_career_lifecycle import runtime_stamp
from native_cultivation_expiry_action import wall_at

_SEAL = object()
_PREPARED = WeakValueDictionary()
_EFFECTS = WeakValueDictionary()
_COMPLETED = WeakValueDictionary()


def _expired(state, now):
    from wardrobe_title import expired as expired_titles
    return (frozenset((fid, deadline) for fid, deadline in state.fashion_owned.items()
                      if deadline and deadline <= now),
            frozenset((style, deadline) for style, deadline in state.head_print.get('timed', {}).items()
                      if deadline <= now),frozenset(expired_titles(state,now)))


def _stage_digest(stage):
    if stage is None:
        return None
    from native_career_speed_owner import _payload
    projection = stage.speed
    return _hash((id(stage), id(stage.controller), stage.before, stage.effects,
        stage.packets, stage.serial_before, stage.serial_after, stage.retired_skills,
        None if projection is None else (id(projection), id(projection.token),
            projection.payload_sha256, _payload(projection))))


@dataclass(eq=False)
class PreparedExpiry:
    action: object
    fashion: object
    now: float
    expired: frozenset
    heads: frozenset
    titles: frozenset
    seen: frozenset
    head_seen: frozenset
    title_seen: frozenset
    profile: object
    profile_hash: str
    revision: int
    rng: object
    primary_profile: object = None
    primary_profile_hash: str | None = None
    primary_proposal: object = None
    signature: str = ''
    effects: object = None
    profile_install: object = None

    def digest(self):
        return _hash((id(self.action), id(self.action.before), id(self.fashion),
            self.action.at, self.action.clock_pair, self.now, self.expired, self.heads,self.titles,
            self.seen, self.head_seen,self.title_seen, id(self.profile), self.profile_hash, self.revision, self.rng,
            id(self.primary_profile),self.primary_profile_hash,self.primary_proposal))

    def validate_source(self, action):
        if (_PREPARED.get(id(self)) is not self or self.action is not action
                or self.fashion is not action.owner.c.fashion
                or self.fashion.mall is not action.owner.mall
                or self.signature != self.digest() or _hash(self.profile) != self.profile_hash
                or self.now != wall_at(action)
                or _expired(action.before.before_store, self.now) != (self.expired, self.heads,self.titles)
                or _hash(action.before.before_store) != action.before.store_sha):
            raise ValueError('衣柜到期准备来源、时刻或原集合已变化')
        action.boundary.validate(action.owner.document_mechanics)
        from native_title_attributes import expired_primary_profile
        if expired_primary_profile(self.profile,self.titles-self.title_seen)!=(self.primary_profile is not None):
            raise ValueError('持有称号到期属性准备条件已变化')
        if self.primary_profile is not None:
            from progression_state import clamped_powers
            if (_hash(self.primary_profile)!=self.primary_profile_hash
                    or self.primary_proposal.powers!=clamped_powers(action.before.before_effect,self.primary_profile)):
                raise ValueError('持有称号到期profile或真实HPMP准备已变化')


def _window_digest(window):
    return _hash((id(window), id(window.before_store), window.store_sha,
        window.before_state, window.lifetime, window.headers, window.before_effect,
        window.powers, window.lifecycle_stamp, window.before_cooldowns,
        window.profile, window.tracking, (id(window.document[0]), *window.document[1:]), window.team,
        window.services, window.motions))


@dataclass(frozen=True, eq=False)
class CompletedFashionEffects:
    seal: object
    action: object
    fashion: object
    stage: object
    proposal: object
    after: object
    powers: dict
    prepared: object
    expected: object
    speed_receipts: tuple
    signature: str

    @property
    def committed(self):
        return (self.stage is not None or self.prepared.primary_proposal is not None
                and self.prepared.primary_proposal!=self.action.before.before_store)

    def digest(self):
        return _hash((id(self.action), id(self.fashion), _stage_digest(self.stage),
            self.proposal, id(self.after), self.after, self.powers,
            id(self.prepared), self.prepared.signature, _window_digest(self.expected),
            self.speed_receipts))

    def validate_source(self, action):
        if (self.seal is not _SEAL or _EFFECTS.get(id(self)) is not self
                or self.action is not action or self.prepared.effects is not self
                or self.signature != self.digest()):
            raise ValueError('衣柜效果须来自原封存准备与一次安装')
        self.prepared.validate_source(action)
        if (self.after is not action.owner.store.state or self.after != self.proposal
                or (self.after is not action.before.before_store) != self.committed):
            raise ValueError('衣柜效果Store身份或原草稿不符')
        if self.stage is not None and self.stage.speed is not None:
            current = tuple((id(token), value) for token, value in
                            action.entry._career_speed_receipts.items())
            if current != self.speed_receipts:
                raise ValueError('衣柜原速度安装凭据已变化')
        return self

    def validate_before_profile(self, action):
        self.validate_source(action)
        p = self.prepared
        if (action.entry.profile is not p.profile or action.owner.c.profile is not p.profile
                or action.entry._row_profile_revision != p.revision
                or action.owner.rng.getstate() != p.rng):
            raise ValueError('衣柜效果后原profile、版本或随机状态已变化')
        self.expected.validate()
        from native_entry_action_phase import _expanded_stamp
        if _expanded_stamp(runtime_stamp(action.entry)) != _expanded_stamp(self.expected.lifecycle_stamp):
            raise ValueError('衣柜效果安装包含原准备以外的阶段变化')
        from native_dungeon_units import rows
        current = dict(rows(action.owner))
        if (current.keys() != action.before.targets.keys()
                or any(current[actor] is not node or node != state
                       for actor, (node, state) in action.before.targets.items())):
            raise ValueError('衣柜效果安装改变了原目标')
        items = self.fashion.items
        if (items.bag.items != {(item.container, item.position): item for item in self.after.items}
                or list(items.equipment) != self.after.equipped
                or action.owner.effect.ready_at != self.after.ready_at):
            raise ValueError('衣柜效果未完成原库存安装')
        return self.expected


def install_effects(fashion, action, proposed, stage):
    prepared = action._fashion_expiry
    prepared.validate_source(action)
    action.before.validate()
    if (runtime_stamp(action.entry) != action.before.lifecycle_stamp
            or fashion is not prepared.fashion or prepared.effects is not None
            or fashion.expiry_seen != prepared.seen
            or fashion.head_print_expiry_seen != prepared.head_seen
            or fashion.title_expiry_seen != prepared.title_seen):
        raise ValueError('衣柜到期效果准备前原状态已变化')
    primary=prepared.primary_proposal
    if primary is not None and (proposed.powers!=primary.powers or stage is None and proposed!=primary):
        raise ValueError('持有称号到期草稿偏离原封存资源')
    committed=stage is not None or primary is not None and primary!=action.before.before_store
    expected = action.before
    if stage is not None or primary is not None:
        expected=copy.copy(action.before)
        expected.before_effect=dict(action.before.before_effect)
        expected.before_effect.update(proposed.powers)
        expected.powers=dict(expected.before_effect)
    speed_receipts = ()
    packets = []
    if stage is not None:
        from native_fashion_mount import WardrobeSpeedChange
        from native_career_state_patch import apply
        from native_career_speed_owner import validate, merge_state
        if (type(stage) is not WardrobeSpeedChange or stage.controller is not action.entry
                or stage.before != action.before.before_state
                or stage.serial_before != action.before.lifetime[2]):
            raise ValueError('衣柜到期须使用原骑乘准备')
        expected.before_state = apply(stage.before, stage.effects)
        expected.lifetime = (*action.before.lifetime[:2], stage.serial_after)
        if stage.speed is not None:
            validate(stage.speed)
            if (stage.speed.action_read is not action or stage.speed.owner is not action.owner
                    or stage.speed.expected_store != proposed):
                raise ValueError('衣柜速度须属于同次原动作和草稿')
            expected.before_state = merge_state(stage.speed, expected.before_state)
            rows = list(getattr(action.entry, '_career_speed_receipts', {}).items())
            rows.append((stage.speed.token, True))
            speed_receipts = tuple((id(token), value) for token, value in rows[-256:])
        pending = action.entry.pending
        if pending is not None and pending['plan']['spell'] in stage.retired_skills:
            from native_entry_action_phase import _expanded_stamp, _updated_stamp
            stamp = _expanded_stamp(action.before.lifecycle_stamp)
            entry = stamp['entry']
            issued = entry[4]
            changed = []
            for key, row in issued[2]:
                if dict(row[2])[('str', 'valid')][1]:
                    row = _updated_stamp(row, cancel_reason='fashion_changed')
                changed.append((key, _updated_stamp(row, valid=False)))
            stamp['entry'] = (entry[0], entry[1] + 1, entry[2] + 1,
                              ('NoneType', None), (*issued[:2], tuple(changed)))
            expected.lifecycle_stamp = stamp
            headers = copy.deepcopy(action.before.headers[1])
            for _, row in headers.values():
                if row['valid']:
                    row['cancel_reason'] = 'fashion_changed'
                row['valid'] = False
            expected.headers = (action.before.headers[0], headers,
                (id(None), dict(spell=None, flow=None, generation=None)))
            from native_basic_attacks import interrupt
            interrupt(expected.before_state)
    draft = copy.deepcopy(proposed)
    stage_signature = _stage_digest(stage)
    if committed:
        fashion.mall.store._commit(proposed)
        fashion.mall._restore()
        expected.before_store = fashion.mall.store.state
        expected.store_sha = _hash(expected.before_store)
    elif primary is not None:
        action.owner.effect.powers.update(primary.powers)
    if stage is not None:packets=stage.install()
    if stage_signature!=_stage_digest(stage) or fashion.mall.store.state!=(draft if committed else action.before.before_store):
        raise ValueError('衣柜原安装改变了已准备效果或Store草稿')
    proposal = copy.deepcopy(fashion.mall.store.state)
    receipt = CompletedFashionEffects(_SEAL, action, fashion, stage, proposal,
        fashion.mall.store.state, dict(expected.before_effect), prepared, expected,
        speed_receipts, '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _EFFECTS[id(receipt)] = receipt
    prepared.effects = receipt
    receipt.validate_before_profile(action)
    return packets


def install_profile(coordinator, profile):
    action = active(coordinator.dungeon)
    prepared = action._fashion_expiry
    if prepared.profile_install is not None:
        raise ValueError('衣柜到期原属性回调只能执行一次')
    if prepared.primary_profile is not None and profile is not prepared.primary_profile:
        raise ValueError('持有称号到期须安装同一封存profile')
    from native_cultivation_expiry_profile import prepare_fashion
    change = prepare_fashion(action.before, action, profile, prepared.effects)
    packets = change.install(action)
    prepared.profile_install = change.complete(action)
    return packets


@dataclass(frozen=True, eq=False)
class CompletedFashionExpiry:
    seal: object
    action: object
    prepared: object
    effects: object
    profile_install: object
    packets: tuple
    signature: str

    @property
    def committed(self):
        return self.effects.committed

    @property
    def after(self):
        return self.effects.after

    @property
    def proposal(self):
        return self.effects.proposal

    @property
    def profile(self):
        return None if self.profile_install is None else self.profile_install.profile

    def digest(self):
        return _hash((id(self.action), id(self.prepared), self.prepared.signature,
            id(self.effects), self.effects.signature, id(self.profile_install), self.packets))

    def validate(self, action):
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()):
            raise ValueError('衣柜到期完成须来自原动作完整流程')
        self.effects.validate_source(action)
        p = self.prepared
        if (p.fashion.expiry_seen != (p.expired if p.expired - p.seen else p.seen)
                or p.fashion.head_print_expiry_seen != p.head_seen | p.heads
                or p.fashion.title_expiry_seen != p.title_seen | p.titles
                or action.owner.rng.getstate() != p.rng):
            raise ValueError('衣柜到期完成集合或随机状态已变化')
        from native_title_attributes import expired_profile
        needs_profile = bool(p.expired - p.seen and (p.profile.get('_literal_book_skills')or p.profile.get('_title_wear_buffs')or p.profile.get('_title_primary_refs'))
                             or expired_profile(p.profile,p.titles-p.title_seen))
        if needs_profile != (self.profile_install is not None):
            raise ValueError('衣柜或佩戴称号到期未经过原属性回调')
        if self.profile_install is None:
            self.effects.validate_before_profile(action)
        else:
            self.profile_install.validate(action, self)
        return self


def expire(fashion, action):
    action.validate()
    action.before.validate()
    now = wall_at(action)
    state = fashion.mall.store.state
    expired, heads, titles = _expired(state, now)
    if not (expired - fashion.expiry_seen or heads - fashion.head_print_expiry_seen or titles-fashion.title_expiry_seen):
        return [], None
    prepared = PreparedExpiry(action, fashion, now, expired, heads,titles,
        frozenset(fashion.expiry_seen), frozenset(fashion.head_print_expiry_seen),frozenset(fashion.title_expiry_seen),
        action.entry.profile, _hash(action.entry.profile), action.entry._row_profile_revision,
        action.owner.rng.getstate())
    from native_title_attributes import expired_primary_profile
    if expired_primary_profile(prepared.profile,titles-prepared.title_seen):
        if fashion.title_profile_hooks[2]()is not prepared.profile:
            raise ValueError('持有称号到期须使用原当前profile')
        before_effect=action.before.before_effect
        proposed=fashion.mall.store.inventory_proposal(fashion.items.bag.items.values(),
            {i:before_effect[i]for i in(0,1)},fashion.items.bag.effect_handler.ready_at,equipped=fashion.items.equipment)
        prepared.primary_profile=fashion.title_profile_hooks[0](proposed)
        from progression_state import clamped_powers
        proposed.powers=clamped_powers(before_effect,prepared.primary_profile)
        prepared.primary_proposal=copy.deepcopy(proposed)
        prepared.primary_profile_hash=_hash(prepared.primary_profile)
    prepared.signature = prepared.digest()
    _PREPARED[id(prepared)] = prepared
    action._fashion_expiry = prepared
    try:
        from native_head_print import initial as head_print_sync
        packets = list(head_print_sync(state, now)) if heads - prepared.head_seen else []
        if titles-prepared.title_seen:
            from wardrobe_title import expiry_packets
            packets.extend(expiry_packets(state,now,titles-prepared.title_seen,actor=fashion.mall.actor))
        if expired - prepared.seen:
            if prepared.primary_profile is None:
                packets.extend(fashion.commit(effects_only=True,action=action))
            else:
                packets.extend(fashion.commit_proposal(copy.deepcopy(prepared.primary_proposal),effects_only=True,action=action))
            from fashion_protocol import build_equip_result
            packets.extend([fashion.initial(now=now),build_equip_result(state.fashion_active)])
            if prepared.primary_profile is not None:
                packets.extend(install_profile(action.owner.c,prepared.primary_profile))
            elif fashion.post_commit:packets.extend(fashion.post_commit())
            from child_fashion import definitions, project
            if state.children['children'] and any(fid in definitions() for fid, _ in expired - prepared.seen):
                from child_protocol import build_full
                packets.append(build_full(project(fashion.mall.store.state, now)))
        else:
            proposed=state if prepared.primary_proposal is None else copy.deepcopy(prepared.primary_proposal)
            install_effects(fashion,action,proposed,None)
            if prepared.primary_profile is not None:
                packets.extend(install_profile(action.owner.c,prepared.primary_profile))
            else:
                from native_title_attributes import expired_profile
                if expired_profile(prepared.profile,titles-prepared.title_seen):
                    packets.extend(fashion.post_commit())
        fashion.head_print_expiry_seen.update(heads)
        fashion.title_expiry_seen.update(titles)
        if expired - prepared.seen:
            fashion.expiry_seen = set(expired)
        receipt = CompletedFashionExpiry(_SEAL, action, prepared, prepared.effects,
            prepared.profile_install, tuple(packets), '')
        object.__setattr__(receipt, 'signature', receipt.digest())
        _COMPLETED[id(receipt)] = receipt
        receipt.validate(action)
        return packets, receipt
    finally:
        action._fashion_expiry = None


def poll(coordinator):
    action = active(coordinator.dungeon)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('衣柜到期步骤须属于当前原动作')
    return coordinator.fashion.expire(action=action)
