"""五毒原飞雀 landing 每次处理一个 pending，沿用原接受与空段退款事务。"""
import copy
from dataclasses import dataclass
import hashlib
import math
import pickle
from weakref import WeakValueDictionary

from native_azhu_scheduler import Step
from native_career_action_read import active, now as action_now
from native_career_lifecycle import runtime_stamp
from native_career_dedicated_bridge import enabled, _wudu_view, _clone_wudu
from native_dungeon_packets import build_cast_visual_probe
import native_career_feique_landing as landing

ROOT = 17104001
CHILD = 17104301
MARKER = 171041
_SEAL = object()
_COMPLETED = WeakValueDictionary()


def marker(owner):
    """原 marker 所有权及窗口，动作中使用已捕获时刻。"""
    wudu = getattr(owner.c.active[0], 'wudu_advanced', None)
    at = action_now(owner)
    if active(owner) is None:
        owner.feique_landed = {token for token in owner.feique_landed if token[1] > at}
    if wudu is None or wudu.actor != owner.mall.actor or not wudu._active(MARKER, at):
        return None
    return tuple(wudu._buffs[MARKER])


def steps(coordinator):
    for key, cast in tuple(coordinator.dungeon.casts.items()):
        pending = cast.get('landing')
        if pending is not None:
            yield Step('entry_feique', args=(key, cast, pending))


def capture_hit(owner, key, cast, pending, packet, commit, plan, *,
                transition=None, wind=None, rng_after=None):
    """原 accepted 安装后交还职业 Commit 或原话本输出事务。"""
    action = active(owner)
    if action is None:
        return
    if getattr(action, '_feique_source', None) != (key, id(cast), id(pending)):
        raise ValueError('飞雀命中必须属于本次原 pending')
    if hasattr(action, '_feique_hit'):
        raise ValueError('一次飞雀动作只能安装一个原 landing')
    wind_state = None if wind is None else dict(owner=id(wind['owner']),
        scope=wind['scope'], expected=wind['expected'], state=copy.deepcopy(wind['state']),
        packets=tuple(wind['packets']), serial=action.entry.serial)
    action._feique_hit = (commit, copy.deepcopy(plan), packet, transition, wind_state, rng_after)


def capture_root(owner, key, cast, packet, proposed, ordinary_transition):
    action = active(owner)
    request = None if action is None else getattr(action, '_feique_request', None)
    if request is None:
        return
    if (request['key'] != key or request['cast'] is not cast
            or packet not in request['generated'] or request['root'] is not None):
        raise ValueError('旧飞雀付款完成点不属于原收到的请求')
    request['root'] = (packet, copy.deepcopy(proposed), copy.deepcopy(ordinary_transition),
                       action.entry.serial)


def retire(owner, key, cast, pending, token):
    """动作内只退休当前原 pending，普通 poll 保留原同 marker 清理。"""
    if active(owner) is None:
        for other in owner.casts.values():
            if other.get('landing', {}).get('marker') == token:
                other.pop('landing', None)
                other['hit'] = True
    elif owner.casts.get(key) is cast and cast.get('landing') is pending:
        cast.pop('landing')
        cast['hit'] = True


def _hash(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()


def _casts(owner):
    return tuple((key, id(cast), cast.get('hit'), id(cast.get('landing')),
                  copy.deepcopy(cast.get('landing'))) for key, cast in owner.casts.items())


def _state(action):
    from native_career_event_read import _headers, _tracking
    from native_dungeon_units import rows
    owner, entry = action.owner, action.entry
    return _hash((vars(owner.store.state), entry.state, entry.scope, entry.generation,
        entry.serial, runtime_stamp(entry),
        _headers(owner, entry), _tracking(owner), owner.effect.powers,
        owner.cooldowns, owner.rng.getstate(), owner.next_stage, owner.flow,
        tuple((actor, id(node), node) for actor, node in rows(owner))))


def _invalid(owner, pending, at):
    boss = owner.boss
    wudu = owner.c.active[0].wudu_advanced
    current = wudu._buffs.get(MARKER)
    return (not owner.active() or owner.store.state.powers[0][0] <= 0
        or not boss or boss['hp'][0] <= 0
        or (owner.instance, owner.scene, boss['actor']) !=
           (pending['instance'], pending['scene'], pending['boss'])
        or current != pending['marker'] or at >= pending['deadline']
        or pending['marker'] in owner.feique_landed
        or bool(owner.intros and owner.intros.blocked(boss['row']['boss_id'])))


@dataclass(frozen=True, eq=False)
class CompletedRequest:
    seal: object
    action: object
    raw: bytes
    key: tuple
    cast: object
    cast_before: dict
    pending: object
    source: object
    source_after: dict
    powers: dict
    generated: tuple
    expected_seen: object
    root: tuple
    store: object
    state: str
    packets: tuple
    signature: str

    @property
    def committed(self):
        return False

    def digest(self):
        return _hash((id(self.action), self.raw, self.key, id(self.cast), self.cast_before,
            id(self.pending), id(self.source), self.source_after, self.powers,
            self.generated, self.expected_seen, self.root, id(self.store), self.state, self.packets))

    def validate(self, action):
        from native_dungeon_runtime import FEIQUE_LANDING_DELAY
        from native_dungeon_damage import skill_metadata
        from native_skill_cooldowns import binding
        owner, entry, skills = action.owner, action.entry, action.owner.c.active[0]
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or enabled(entry, ROOT) or skills.wudu_advanced is not self.source
                or owner.casts.get(self.key) is not self.cast
                or self.cast.get('landing') is not self.pending
                or _wudu_view(self.source) != self.source_after
                or owner.effect.powers != self.powers or skills.seen != self.expected_seen
                or skills.pending or owner.store.state is not self.store
                or self.store is not action.before.before_store or _state(action) != self.state):
            raise ValueError('旧飞雀原请求、资源或 marker 安装不完整')
        action.boundary.validate_request(owner.c, 0x172, self.raw)
        original, proposed, ordinary, serial = self.root
        expected = dict(self.cast_before, accepted=True, charged=True)
        expected['landing'] = dict(instance=owner.instance, scene=owner.scene,
            boss=owner.boss['actor'], marker=self.source_after['buffs'][MARKER],
            due=action.at + FEIQUE_LANDING_DELAY,
            deadline=self.source_after['buffs'][MARKER][1], emitting=False)
        if (self.cast != expected or original not in self.generated
                or vars(proposed) != vars(self.store) or self.cast['created'] != action.at
                or self.source_after['buffs'][MARKER][1] != action.at + 1
                or runtime_stamp(entry) != action.before.lifecycle_stamp):
            raise ValueError('旧飞雀 root 未安装原请求的付款及落地窗口')
        state = action.before.before_state
        scope = action.before.lifetime[0]
        if ordinary is not None:
            state = copy.deepcopy(ordinary['state'])
            scope = ordinary['scope']
            if (ordinary['expected_version'] != action.before.working_state['version']
                    or state['version'] != ordinary['expected_version'] + 1):
                raise ValueError('旧飞雀 SkillOut 提案不属于原职业版本')
        if entry.state != state or entry.scope != scope or entry.serial != serial:
            raise ValueError('旧飞雀原 SkillOut 未完整安装')
        meta = skill_metadata(ROOT, owner.c.profile)
        cooldowns = copy.deepcopy(action.before.before_cooldowns)
        cooldowns[owner._cd_key(ROOT)] = action.at + meta['cooldown_ms'] / 1000
        if meta['mp_cost'] or owner.cooldowns != cooldowns:
            raise ValueError('旧飞雀零 MP 请求或逻辑冷却不符')
        cd = binding(ROOT)
        if cd and owner.active_cd_bindings.get(cd['cd_id']) != cd:
            raise ValueError('旧飞雀原冷却绑定尚未安装')
        from native_dungeon_units import rows
        nodes = dict(rows(owner))
        if (nodes.keys() != action.before.targets.keys()
                or any(nodes[actor] is not node or node != before
                       for actor, (node, before) in action.before.targets.items())):
            raise ValueError('旧飞雀请求尚未落地却改变了原目标')
        return self


def received(coordinator, mid, inner, **cast_args):
    """原 preflight 后、wudu_entry_pose 内处理 description=false 飞雀。"""
    from skill_protocol import decode_cast_request
    owner, skills = coordinator.dungeon, coordinator.active[0]
    action = active(owner)
    request = decode_cast_request(inner)
    key = request['spell_id'], request['request_flow']
    if action is None or mid != 0x172 or key[0] != ROOT or enabled(action.entry, ROOT):
        raise ValueError('旧飞雀请求须来自原收到的 ActionRead')
    action.boundary.validate_request(coordinator, mid, inner)
    if key in skills.seen:
        raw = skills.handle_request(mid, inner, **cast_args)
        return coordinator.accepted_combat(raw), None
    cast, source = owner.casts[key], skills.wudu_advanced
    if cast['request'] != request or cast['created'] != action.at or cast['charged'] or cast['accepted']:
        raise ValueError('旧飞雀请求缺少本次未付款 preflight')
    clone = _clone_wudu(source)
    clone.clock = lambda: action.at
    generated = tuple(clone.handle_entry(ROOT, key[1], request['caster_direction'], request['selected_target_id']))
    expected_seen = skills.seen.copy()
    for row in skills.pending:
        expected_seen[(row[2], row[3])] = []
    expected_seen[key] = list(generated)
    while len(expected_seen) > 256:
        expected_seen.popitem(last=False)
    captured = dict(key=key, cast=cast, generated=generated, root=None)
    action._feique_request = captured
    cast_before = dict(cast)
    raw = skills.handle_request(mid, inner, **cast_args)
    if tuple(raw) != generated or _wudu_view(source) != _wudu_view(clone):
        raise ValueError('旧飞雀原请求结果与逻辑时刻提案不符')
    packets = coordinator.accepted_combat(raw)
    if not clone.last_result['accepted']:
        return packets, None
    if captured['root'] is None:
        raise ValueError('旧飞雀请求缺少原 root 完成凭据')
    receipt = CompletedRequest(_SEAL, action, inner, key, cast, cast_before, cast['landing'],
        source, _wudu_view(clone), copy.deepcopy(clone.power_effect.powers), generated,
        expected_seen, captured['root'], owner.store.state, _state(action), tuple(packets), '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return packets, receipt


@dataclass(frozen=True, eq=False)
class Completed:
    seal: object
    action: object
    key: tuple
    cast: object
    pending: object
    original: dict
    kind: str
    proof: object
    transition: object
    wind: object
    rng_after: object
    plan: object
    packet: bytes
    before_casts: tuple
    after_casts: tuple
    before_markers: frozenset
    after_markers: frozenset
    wudu: object
    wudu_state: dict
    store: object
    state: str
    packets: tuple
    signature: str

    @property
    def committed(self):
        return self.kind in ('hit', 'empty')

    def digest(self):
        return _hash((id(self.action), id(self.action.boundary), self.action.at,
            self.key, id(self.cast), id(self.pending), self.original, self.kind,
            id(self.proof), id(self.transition), self.wind, self.rng_after,
            self.plan, self.packet, self.before_casts, self.after_casts,
            self.before_markers, self.after_markers, id(self.wudu), self.wudu_state,
            id(self.store), self.state, self.packets))

    def validate(self, action):
        owner, entry = action.owner, action.entry
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or owner.casts.get(self.key) is not self.cast
                or not self.cast.get('charged') or not self.cast.get('accepted')
                or _casts(owner) != self.after_casts or owner.feique_landed != self.after_markers
                or owner.c.active[0].wudu_advanced is not self.wudu
                or _wudu_view(self.wudu) != self.wudu_state
                or owner.store.state is not self.store or _state(action) != self.state):
            raise ValueError('飞雀原 pending、marker 或完成状态已变化')
        action.boundary.validate(owner.document_mechanics)
        pending = dict(self.original)
        if self.kind == 'hit':
            pending['emitting'] = True
        if self.pending != pending:
            raise ValueError('飞雀原 pending 或 marker 在完成后被修改')
        expected = tuple((row[0], row[1], True, id(None), None) if row[0] == self.key else row
                         for row in self.before_casts)
        if self.after_casts != expected:
            raise ValueError('飞雀单步改变了其他原 pending')
        markers = self.before_markers | {self.original['marker']} if self.kind == 'hit' else self.before_markers
        if self.after_markers != markers:
            raise ValueError('飞雀单步改变了本次落地以外的 marker')
        if not self.committed:
            if (self.kind != 'cancel' or self.proof is not None
                    or self.store is not action.before.before_store
                    or not _invalid(owner, self.original, action.at)):
                raise ValueError('飞雀取消缺少原场景或窗口失效条件')
            action.before.validate()
            if runtime_stamp(entry) != action.before.lifecycle_stamp:
                raise ValueError('飞雀取消改变了原 Entry')
            return self
        if self.kind == 'hit' and self.proof is None:
            self._validate_legacy(action)
            return self
        from native_career_phase_bridge import Commit, _SEAL as phase_seal
        from native_career_action_owner import _fingerprint
        proof = self.proof.commit if self.kind == 'empty' else self.proof
        if (type(proof) is not Commit or proof.seal is not phase_seal
                or proof.store is not self.store or proof.phase.owner is not owner
                or proof.phase.controller is not entry or proof.phase.facts['now'] != action.at
                or proof.action.action_read is not action
                or proof.action.payload_sha256 != _fingerprint(proof.action)
                or proof.action.before_state != action.before.before_state
                or vars(proof.action.before_store) != vars(action.before.before_store)
                or entry._career_action_installed.get(proof.action.token) is not True
                or entry.state != proof.action.state
                or owner.rng.getstate() != proof.action.rng_after):
            raise ValueError('飞雀原阶段与同 Store 安装不完整')
        powers = copy.deepcopy(action.before.before_effect)
        powers.update(self.store.powers)
        powers.update(proof.changes)
        if owner.effect.powers != powers:
            raise ValueError('飞雀原资源未完整安装')
        if self.kind == 'empty':
            p = self.proof
            if (type(p) is not landing.Landing or p.seal is not landing._SEAL
                    or p.payload != landing._fingerprint(p) or not p.private
                    or p.owner is not owner or p.entry is not entry or p.cast is not self.cast
                    or p.job is not self.pending or p.key != self.key or p.quotes
                    or action.at < self.original['deadline']):
                raise ValueError('飞雀空段须来自原到期退款提案')
        else:
            from native_zhenwu_dungeon import signature
            source = proof.phase.issued['dedicated_source']
            receipt = f'{owner.instance}:{self.key[0]}:{self.key[1]}'
            node, before = action.before.targets[self.plan['target']]
            if (source['key'] != self.key or source['cast'] is not self.cast
                    or source['packet'] != self.packet
                    or signature(self.packet) != (CHILD, entry.actor, self.key[1], 0x101)
                    or not self.original['due'] <= action.at < self.original['deadline']
                    or receipt not in owner.context['casts']
                    or tuple(before['hp']) != tuple(self.plan['expected_hp'])
                    or tuple(node['hp']) != tuple(self.plan['new_hp'])
                    or self.store.travel['instance']['hp'][str(node['actor'])] != list(self.plan['new_hp'])):
                raise ValueError('飞雀原命中与 landing 消费不符')
        return self

    def _validate_legacy(self, action):
        from native_dungeon_azhu_combat import Transition, validate
        from native_zhenwu_dungeon import signature
        owner, entry = action.owner, action.entry
        transition = self.transition
        if enabled(entry, ROOT) or type(transition) is not Transition:
            raise ValueError('旧飞雀命中须由原阿筑输出事务认证')
        validate(transition, self.store, after_store=True)
        receipt = f'{owner.instance}:{self.key[0]}:{self.key[1]}'
        node, before = action.before.targets[self.plan['target']]
        if (transition.store_before is not action.before.before_store
                or transition.mechanic is not owner.document_mechanics
                or transition.target is not node or transition.scope != owner.document_mechanics.bound_scope
                or transition.payload['impacts'] != [dict(receipt=receipt, plans=[self.plan])]
                or transition.payload['controls']
                or owner.document_mechanics.finished_serial != transition.payload['state']['serial']
                or signature(self.packet) != (CHILD, entry.actor, self.key[1], 0x101)
                or not self.original['due'] <= action.at < self.original['deadline']
                or self.plan['skill_id'] != CHILD or self.plan['maximum_reach'] != 600
                or receipt in action.before.before_store.travel['instance']['casts']
                or owner.context['casts'] != (action.before.before_store.travel['instance']['casts'] + [receipt])[-256:]
                or tuple(before['hp']) != tuple(self.plan['expected_hp'])
                or tuple(node['hp']) != tuple(self.plan['new_hp'])
                or tuple(node['dingli']) != tuple(self.plan['new_dingli'])
                or self.store.travel['instance']['hp'][str(node['actor'])] != list(self.plan['new_hp'])
                or owner.rng.getstate() != self.rng_after):
            raise ValueError('旧飞雀原伤害、RNG 或目标事务未完整安装')
        if runtime_stamp(entry) != action.before.lifecycle_stamp:
            raise ValueError('旧飞雀命中改变了其他原 Entry 阶段')
        if self.wind is None:
            if entry.state != action.before.before_state or entry.serial != action.before.lifetime[2]:
                raise ValueError('旧飞雀无穿风提案时改变了 Entry')
        elif (self.wind['owner'] != id(entry) or self.wind['scope'] != action.scope
                or self.wind['expected'] != action.before.working_state['version']
                or entry.scope != self.wind['scope'] or entry.state != self.wind['state']
                or entry.state['version'] != self.wind['expected'] + 1
                or entry.serial != self.wind['serial']
                or any(packet not in self.packets for packet in self.wind['packets'])):
            raise ValueError('旧飞雀原穿风提案未完整安装')
        powers = copy.deepcopy(action.before.before_effect)
        powers.update(self.store.powers)
        if owner.effect.powers != powers:
            raise ValueError('旧飞雀原资源未完整安装')


def poll(coordinator, key, cast, pending):
    owner = coordinator.dungeon
    action = active(owner)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('飞雀 landing 必须使用本连接原动作边界')
    if owner.casts.get(key) is not cast or cast.get('landing') is not pending:
        return [], None
    if key[0] != ROOT or not cast.get('accepted') or not cast.get('charged'):
        raise ValueError('飞雀 landing 必须来自原已付款 cast')
    action.before.validate()
    original = copy.deepcopy(pending)
    before_serial = action.entry.serial
    before_state = _state(action)
    before_casts = _casts(owner)
    before_markers = frozenset(owner.feique_landed)
    wudu = coordinator.active[0].wudu_advanced
    wudu_state = _wudu_view(wudu)
    packets, proof, plan, packet, kind = [], None, None, b'', None
    transition, wind, rng_after = None, None, None
    if (action.at >= pending['deadline'] and enabled(action.entry, ROOT)
            and pending['marker'] not in owner.feique_landed):
        try:
            proof = landing.prepare_private_empty(owner, key, cast, pending)
        except ValueError:
            proof = None
        if proof is not None:
            landing.validate(proof)
            owner._commit(proof.store)
            packets, _, _ = landing.installed(proof)
            kind = 'empty'
    if kind is None and _invalid(owner, pending, action.at):
        kind = 'cancel'
        owner.emit('dungeon_followup_cancelled', spell=key[0], flow=key[1], reason='landing_scope_or_window')
    if kind is None:
        if action.at < pending['due'] or cast.get('_career_target_ground_pending') is not None:
            return [], None
        from native_dungeon_units import target, request_target
        node = target(owner, request_target(cast['request']))
        if node is None or node['hp'][0] <= 0:
            return [], None
        position = action.target_position(node)[0]
        radius = landing.radius(action.entry) if enabled(action.entry, ROOT) else 600
        if action.position[3] != position[3] or math.dist(action.position[:3], position[:3]) > radius:
            return [], None
        packet = build_cast_visual_probe(CHILD, action.entry.actor, key[1], routine=0x101,
                                         caster_direction=cast['request']['caster_direction'])
        action._feique_source = key, id(cast), id(pending)
        pending['emitting'] = True
        try:
            packets = owner.accepted([packet])
        except OSError:
            if owner.store.state is action.before.before_store:
                pending['emitting'] = original['emitting']
                action.entry.serial = before_serial
            raise
        if cast.get('_career_target_ground_pending') is not None:
            return packets, None
        proof, plan, accepted, transition, wind, rng_after = action._feique_hit
        if accepted != packet:
            raise ValueError('飞雀返回了其他原 landing')
        kind = 'hit'
    if cast.get('landing') is pending:
        cast.pop('landing')
        cast['hit'] = True
    if kind == 'cancel' and _state(action) != before_state:
        raise ValueError('飞雀取消改变了原 pending 以外的战斗状态')
    completed = Completed(_SEAL, action, key, cast, pending, original, kind,
        proof, transition, wind, rng_after, plan, packet, before_casts, _casts(owner), before_markers,
        frozenset(owner.feique_landed), wudu, wudu_state, owner.store.state,
        _state(action), tuple(packets), '')
    object.__setattr__(completed, 'signature', completed.digest())
    _COMPLETED[id(completed)] = completed
    completed.validate(action)
    return packets, completed
