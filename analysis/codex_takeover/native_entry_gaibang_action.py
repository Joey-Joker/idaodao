"""阿筑丐帮原 root 与单阶段动作，写前提案认证和同边界重试。"""
import copy
from dataclasses import dataclass
import hashlib
import pickle
from weakref import WeakKeyDictionary, WeakValueDictionary

from native_career_action_read import active
from native_career_lifecycle import runtime_stamp
from native_gaibang_xp import GaibangXP, ROOT

_SEAL = object()
_RUNNING = WeakKeyDictionary()
_PREPARED = WeakValueDictionary()
_COMPLETED = WeakValueDictionary()
_FIELDS = ('generation', 'active', 'token', 'issued', 'seen', 'last_result')


def _hash(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()


def _view(source):
    return copy.deepcopy({name: getattr(source, name) for name in _FIELDS})


def _clone(source, at):
    clone = copy.copy(source)
    for name, value in _view(source).items():
        setattr(clone, name, value)
    clone.authority = None
    clone.clock = lambda: at
    clone.emit = lambda *a, **kw: None
    return clone


def _memory(action):
    from native_dungeon_units import rows
    owner, entry = action.owner, action.entry
    skills = owner.c.active[0]
    return copy.deepcopy(dict(entry=entry.state, scope=entry.scope,
        generation=entry.generation, serial=entry.serial, pending=entry.pending,
        issued=entry.issued, cancellation=entry.cancellation_serial,
        interruption=entry.interruption_serial, casts=owner.casts,
        skills_pending=skills.pending, skills_seen=skills.seen,
        cooldowns=owner.cooldowns, bindings=owner.active_cd_bindings,
        rng=owner.rng.getstate(), next_stage=owner.next_stage, flow=owner.flow,
        targets=tuple((actor, id(node), node) for actor, node in rows(owner))))


def _state(action):
    return _hash((_memory(action), vars(action.owner.store.state),
                  action.owner.effect.powers, runtime_stamp(action.entry)))


@dataclass(eq=False)
class _Frame:
    action: object
    source: object
    before: dict
    expected: dict
    memory: dict
    raw: tuple = ()
    ticket: object = None


@dataclass(frozen=True, eq=False)
class _Prepared:
    action: object
    source: object
    kind: str
    cast: object
    receipt: str
    draft: object
    expected_store: object
    phase: dict
    commit: object
    quote: dict
    expected_memory: dict
    document: object = None
    signature: str = ''

    def digest(self):
        from native_career_action_owner import _fingerprint
        return _hash((id(self.action), id(self.source), self.kind, id(self.cast),
            self.receipt, id(self.draft), vars(self.expected_store), self.phase,
            id(self.commit), None if self.commit is None else _fingerprint(self.commit.action),
            self.quote, self.expected_memory, id(self.document),
            None if self.document is None else (self.document.sha256, self.document.payload)))


def _frame(owner):
    action = active(owner)
    if action is None:
        return None
    action.validate()
    frame = _RUNNING.get(action)
    if frame is None or frame.ticket is not None:
        raise ValueError('丐帮 Store 须属于当前单次 root 或原阶段动作')
    return frame


def _seal(frame, kind, cast, receipt, proposed, *, phase=None, commit=None,
          quote=None, memory=None, document=None):
    from achievement_events import record_changes
    expected = copy.deepcopy(proposed)
    expected.children['skills'].setdefault('request_ids', [])
    record_changes(frame.action.owner.store.state, expected, frame.action.owner.store)
    ticket = _Prepared(frame.action, frame.source, kind, cast, receipt, proposed,
        expected, copy.deepcopy(phase), commit, copy.deepcopy(quote), memory, document)
    object.__setattr__(ticket, 'signature', ticket.digest())
    _PREPARED[id(ticket)] = ticket
    frame.ticket = ticket
    return ticket


def _project_root(frame, proposal, resource_packets, scope):
    """在隔离 owner 上执行原取消及原 GaibangXP 安装。"""
    action = frame.action
    owner = copy.copy(action.owner)
    owner.c = copy.copy(owner.c)
    skills = copy.copy(owner.c.active[0])
    owner.c.active = [skills, *owner.c.active[1:]]
    entry = copy.copy(action.entry)
    entry.state = copy.deepcopy(entry.state)
    entry.pending = copy.deepcopy(entry.pending)
    entry.issued = copy.deepcopy(entry.issued)
    entry.emit = lambda *a, **kw: None
    skills.entry_skills = entry
    skills.pending = copy.deepcopy(skills.pending)
    skills.seen = copy.deepcopy(skills.seen)
    skills.emit = entry.emit
    source = _clone(frame.source, action.at)
    skills.gaibang_xp = source
    owner.casts = copy.deepcopy(owner.casts)
    owner.emit = entry.emit
    key = (ROOT, proposal['flow'])
    owner._cancel_followups('new_gaibang_xp', except_key=key)
    source.authority = lambda p: (dict(scope), list(resource_packets))
    request = owner.casts[key]['request']
    packets = source.handle_entry(ROOT, key[1], request['caster_direction'], request['selected_target_id'])
    skills._cancel_pending()
    skills.seen[key] = packets
    while len(skills.seen) > 256:
        skills.seen.popitem(last=False)
    frame.expected = _view(source)
    expected = copy.deepcopy(frame.memory)
    expected.update(entry=entry.state, pending=entry.pending, issued=entry.issued,
        cancellation=entry.cancellation_serial, interruption=entry.interruption_serial,
        casts=owner.casts, skills_pending=skills.pending, skills_seen=skills.seen)
    return expected


def prepare_root(owner, proposal, proposed, receipt, resource_packets):
    """原 _gaibang_entry 在 _commit 前调用，普通场景返回 None。"""
    frame = _frame(owner)
    if frame is None:
        return None
    from native_dungeon_damage import skill_metadata
    from native_skill_cooldowns import binding, build_skill_cooldown
    from native_dungeon_packets import build_unit_powers
    from native_zhenwu_dungeon import signature
    action, source = frame.action, frame.source
    key = (ROOT, proposal['flow'])
    cast = owner.casts[key]
    meta = skill_metadata(ROOT, action.entry.profile)
    xp, maximum = action.before.before_store.powers[4]
    mp, mmax = action.before.before_store.powers[1]
    prefix = f'{owner.instance}:{ROOT}:{key[1]}:xp:{source.generation + 1}:{owner.scene}'
    scope = dict(actor=action.entry.actor, instance=owner.instance, scene=owner.scene,
                 map_id=owner.context['map_id'], boss=owner.boss['actor'])
    if (proposal['generation'] != source.generation + 1 or proposal['plan_sha'] != source.plan_sha
            or proposal['expected_xp'] != (xp, maximum) or xp < 500
            or signature(proposal['ack']) != (ROOT, action.entry.actor, key[1], 1)
            or cast['charged'] or cast['accepted'] or receipt != prefix + ':cost'
            or receipt in action.before.before_store.travel['instance']['casts']):
        raise ValueError('丐帮原 root 请求、代次或付款凭据不符')
    expected = copy.deepcopy(action.before.before_store)
    expected.powers[4] = (xp - 500, maximum)
    expected.powers[1] = (mp - meta['mp_cost'], mmax)
    expected.travel['instance']['casts'] = (expected.travel['instance']['casts'] + [receipt])[-256:]
    changes = {4: expected.powers[4]}
    if meta['mp_cost']:
        changes[1] = expected.powers[1]
    packets = [build_unit_powers(action.entry.actor, powers=changes)]
    cd = binding(ROOT)
    if cd:
        packets.append(build_skill_cooldown(cd, total_ms=meta['cooldown_ms']))
    if vars(proposed) != vars(expected) or list(resource_packets) != packets:
        raise ValueError('丐帮 root 提案超出原 XP500、MP、冷却反馈和凭据')
    memory = _project_root(frame, proposal, packets, scope)
    memory['casts'][key].update(accepted=True, charged=True,
        gaibang_generation=proposal['generation'], gaibang_controller=id(source),
        gaibang_prefix=prefix, gaibang_scope=scope)
    cdkey = owner._cd_key(ROOT)
    memory['cooldowns'][cdkey] = action.at + meta['cooldown_ms'] / 1000
    if cd:
        memory['bindings'][cdkey] = cd
    return _seal(frame, 'root', cast, receipt, proposed, memory=memory)


def prepare_stage(owner, cast, phase, proposed, receipt, *, commit=None, quote=None, death_at=None):
    """原命中/落空分支在各自 _commit 前调用。"""
    frame = _frame(owner)
    if frame is None:
        return None
    action, source = frame.action, frame.source
    raw, = frame.raw
    if (source.authorize(raw) != phase or phase['kind'] != 'stage_default'
            or phase['ordinal'] in cast.get('gaibang_applied', ())
            or owner.casts.get((ROOT, phase['flow'])) is not cast
            or cast.get('gaibang_controller') != id(source)
            or cast.get('gaibang_generation') != source.generation
            or receipt != owner._gaibang_receipt(cast, phase)
            or receipt in action.before.before_store.travel['instance']['casts']):
        raise ValueError('丐帮阶段须来自原当前发放及未消费预算')
    memory = copy.deepcopy(frame.memory)
    memory['casts'][(ROOT, phase['flow'])].setdefault('gaibang_applied', []).append(phase['ordinal'])
    document = None
    if commit is None and quote is None:
        expected = copy.deepcopy(action.before.before_store)
        expected.travel['instance']['casts'] = (expected.travel['instance']['casts'] + [receipt])[-256:]
        if vars(proposed) != vars(expected):
            raise ValueError('丐帮落空提案只能追加原阶段消费凭据')
    elif commit is None:
        from dataclasses import replace
        from native_dungeon_units import target, prepare_death
        from native_normal_event_bridge import arguments
        from native_shenbing_hit import quote_player
        from native_dungeon_runtime import POLICY
        node = target(owner, quote['target'])
        npc = owner._npc(node)
        if node.get('step'):
            npc = replace(npc, position=action.target_position(node)[0])
        caster = owner._player(action.position)
        if phase['skill_id'] not in caster.learned_skills:
            caster = replace(caster, learned_skills=(*caster.learned_skills, phase['skill_id']))
        clone = copy.copy(owner)
        clone.rng = copy.deepcopy(owner.rng)
        original = quote_player(clone, phase['skill_id'], caster, npc, root=ROOT,
            flow=phase['flow'], policy=POLICY, rng=clone.rng, resolved_spell=None,
            **arguments(owner, (ROOT, phase['flow']), cast, phase['skill_id'], node['actor']))
        expected = copy.deepcopy(action.before.before_store)
        from native_dungeon_combat import begin, advance
        combat = begin(owner, expected)
        ctx = expected.travel['instance']
        ctx['hp'][str(node['actor'])] = list(original['new_hp'])
        ctx['casts'] = (ctx['casts'] + [receipt])[-256:]
        advance(combat, expected, receipt, [original], clone.rng)
        if original['killed']:
            if type(death_at) is not int:
                raise ValueError('丐帮旧语义击杀须复用原奖励准备墙钟秒')
            prepare_death(owner, expected, node, clone.rng, at=death_at)
        document = combat.seal(expected)
        if quote != original:
            changed = [key for key in quote.keys() | original.keys() if quote.get(key) != original.get(key)]
            raise ValueError('丐帮旧语义原阶段报价不符 ' + repr(changed))
        if vars(proposed) != vars(expected):
            changed = [key for key in vars(proposed) if getattr(proposed, key) != getattr(expected, key)]
            raise ValueError('丐帮旧语义原 Store 草稿不符 ' + repr(changed))
        memory['rng'] = clone.rng.getstate()
    else:
        from native_career_phase_bridge import Commit, _SEAL as seal
        from native_career_action_owner import _fingerprint, validate_store_draft
        p = commit.action
        if (type(commit) is not Commit or commit.seal is not seal or proposed is not commit.store
                or commit.phase.owner is not owner or commit.phase.controller is not action.entry
                or p.action_read is not action or p.payload_sha256 != _fingerprint(p)
                or p.before_state != action.before.before_state
                or vars(p.before_store) != vars(action.before.before_store)
                or commit.phase.facts['now'] != action.at or commit.phase.scope != action.scope
                or {k: v for k, v in commit.phase.issued.items() if k != 'dedicated_source'} != dict(root=ROOT, flow=phase['flow'],
                    generation=action.entry.generation, ordinal=phase['ordinal'],
                    skill=phase['skill_id'], kind='dedicated')
                or commit.phase.issued['dedicated_source']['cast'] is not cast
                or commit.phase.issued['dedicated_source']['packet'] != raw
                or quote['skill_id'] != phase['skill_id']
                or receipt not in proposed.travel['instance']['casts']):
            raise ValueError('丐帮伤害须复用原封存 phase Commit')
        validate_store_draft(p, proposed, death_owner_prepared=commit.deaths)
    kind = 'hit' if commit is not None else 'legacy_hit' if quote is not None else 'miss'
    return _seal(frame, kind, cast, receipt,
                 proposed, phase=phase, commit=commit, quote=quote, memory=memory, document=document)


@dataclass(frozen=True, eq=False)
class CompletedGaibang:
    seal: object
    action: object
    source: object
    before: dict
    expected: dict
    expected_memory: dict
    ticket: object
    after_store: object
    packets: tuple
    state: str
    signature: str = ''

    @property
    def committed(self):
        return self.ticket is not None

    def digest(self):
        return _hash((id(self.action), id(self.action.boundary), self.action.at,
            id(self.source), self.before, self.expected, self.expected_memory,
            id(self.ticket), id(self.after_store), self.packets, self.state))

    def validate(self, action):
        owner, entry = action.owner, action.entry
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or owner.c.active[0].gaibang_xp is not self.source
                or _view(self.source) != self.expected or owner.store.state is not self.after_store
                or _state(action) != self.state):
            raise ValueError('丐帮完成凭据、原阶段或安装状态已变化')
        action.boundary.validate(owner.document_mechanics)
        ticket = self.ticket
        if ticket is None:
            action.before.validate()
            if self.after_store is not action.before.before_store or _memory(action) != self.expected_memory:
                raise ValueError('丐帮 OPEN、等待或结束改变了原 Store 或其他状态')
            return self
        if (_PREPARED.get(id(ticket)) is not ticket or ticket.action is not action
                or ticket.source is not self.source or ticket.signature != ticket.digest()
                or ticket.draft is not self.after_store or self.after_store is action.before.before_store
                or vars(self.after_store) != vars(ticket.expected_store)
                or ticket.receipt not in owner.context['casts']):
            raise ValueError('丐帮原写前提案与单次 Store 未完成')
        if ticket.kind in ('root', 'miss'):
            if _memory(action) != ticket.expected_memory:
                raise ValueError('丐帮付款或落空包含原安装以外的状态变化')
            powers = dict(action.before.before_effect)
            powers.update(self.after_store.powers)
        else:
            p = ticket.commit
            from native_career_action_owner import _fingerprint
            if p is not None and (p.action.payload_sha256 != _fingerprint(p.action)
                    or entry._career_action_installed.get(p.action.token) is not True
                    or entry.state != p.action.state or owner.rng.getstate() != p.action.rng_after):
                raise ValueError('丐帮原 phase 状态、随机源尚未安装')
            memory = _memory(action)
            expected = ticket.expected_memory
            if p is None and (entry.state != expected['entry'] or entry.serial != expected['serial']
                              or owner.rng.getstate() != expected['rng']):
                raise ValueError('丐帮旧语义阶段改变了原 Entry 或报价随机源')
            if p is None:
                from native_dungeon_azhu_combat import validate
                validate(ticket.document, self.after_store, after_store=True)
                if owner.document_mechanics.finished_serial != ticket.document.payload['state']['serial']:
                    raise ValueError('丐帮旧语义原阿筑输出事务未安装')
            for name in ('scope', 'generation', 'pending', 'issued', 'cancellation',
                         'interruption', 'skills_pending', 'skills_seen', 'cooldowns', 'bindings', 'flow'):
                if memory[name] != expected[name]:
                    raise ValueError('丐帮阶段改变了原预算以外的 ' + name)
            expected_casts = copy.deepcopy(expected['casts'])
            if ticket.quote['killed']:
                expected_casts[(ROOT, ticket.phase['flow'])]['hit'] = True
            if memory['casts'] != expected_casts:
                raise ValueError('丐帮原阶段消费记录未安装')
            next_stage = action.at + 3 if ticket.quote['killed'] else expected['next_stage']
            if owner.next_stage != next_stage:
                raise ValueError('丐帮原死亡推进时间不符')
            from native_dungeon_units import rows
            nodes = dict(rows(owner))
            target = ticket.quote['target']
            if (nodes[target]['hp'] != tuple(ticket.quote['new_hp'])
                    or nodes[target]['dingli'] != tuple(ticket.quote['new_dingli'])
                    or self.after_store.travel['instance']['hp'][str(target)] != list(nodes[target]['hp'])):
                raise ValueError('丐帮原目标 HP 或定力尚未安装')
            for actor, identity, node in expected['targets']:
                if id(nodes[actor]) != identity or actor != target and nodes[actor] != node:
                    raise ValueError('丐帮阶段改变了其他目标或代次')
            powers = dict(action.before.before_effect)
            powers.update(self.after_store.powers)
            if p is not None:
                powers.update(p.changes)
        if owner.effect.powers != powers:
            raise ValueError('丐帮原资源未完整安装')
        return self


def _complete(frame, packets):
    action = frame.action
    if frame.ticket is None and frame.before == frame.expected:
        return packets, None
    if frame.ticket is not None and frame.ticket.quote and frame.ticket.quote['killed']:
        # 取消发生于原死亡安装之后，原已发放预算仍由写前 projection 约束。
        expected = copy.deepcopy(frame.expected)
        expected['active'] = None
        expected['token']['valid'] = False
        frame.expected = expected
    result = CompletedGaibang(_SEAL, action, frame.source, frame.before,
        frame.expected, frame.memory, frame.ticket, action.owner.store.state,
        tuple(packets), _state(action))
    object.__setattr__(result, 'signature', result.digest())
    _COMPLETED[id(result)] = result
    result.validate(action)
    return packets, result


def _start(coordinator, *, received=False):
    action = active(coordinator.dungeon)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('丐帮步骤须属于当前阿筑原动作')
    action.validate()
    if not received:
        action.before.validate()
    source = coordinator.active[0].gaibang_xp
    if source is None:
        return None
    if type(source) is not GaibangXP or source.actor != action.entry.actor or source.action_read() is not action:
        raise ValueError('丐帮步骤须绑定原 GaibangXP 和付款 authority')
    before = _view(source)
    return _Frame(action, source, before, copy.deepcopy(before), _memory(action))


def _project_admission(frame, clone):
    if not frame.raw:
        return
    owner = copy.copy(frame.action.owner)
    owner.c = copy.copy(owner.c)
    skills = copy.copy(owner.c.active[0])
    skills.gaibang_xp = clone
    owner.c.active = [skills, *owner.c.active[1:]]
    owner.casts = copy.deepcopy(owner.casts)
    key = (ROOT, clone.token['flow'])
    cast = owner.casts.get(key)
    if cast is not None and not cast['hit']:
        controller = cast['gaibang_controller']
        if controller == id(frame.source):
            cast['gaibang_controller'] = id(clone)
        owner._gaibang_phase(key, cast, frame.raw[0])
        cast['gaibang_controller'] = controller
    frame.expected = _view(clone)
    frame.memory['casts'] = owner.casts


def received(coordinator, mid, inner, **cast_args):
    """原 preflight 后，在原 wudu_entry_pose 内调用并登记返回的 receipt。"""
    if mid != 0x172 or int.from_bytes(inner[32:36], 'big') != ROOT:
        raise ValueError('丐帮 received 只接原 13400001 请求')
    frame = _start(coordinator, received=True)
    if frame is None:
        raise ValueError('丐帮 root 缺少原 GaibangXP')
    _RUNNING[frame.action] = frame
    try:
        raw = coordinator.active[0].handle_request(mid, inner, **cast_args)
        packets = coordinator.accepted_combat(raw)
        if frame.ticket is None:
            return packets, None
        return _complete(frame, packets)
    finally:
        _RUNNING.pop(frame.action, None)


def poll(coordinator):
    """Skills 原 XP 槽位，一次原 poll 和最多一笔阶段 Store。"""
    frame = _start(coordinator)
    if frame is None:
        return [], None
    source, action = frame.source, frame.action
    clone = _clone(source, action.at)
    frame.raw = tuple(clone.poll())
    frame.expected = _view(clone)
    original = tuple((getattr(source, name), copy.copy(getattr(source, name))) for name in _FIELDS)
    _RUNNING[action] = frame
    try:
        raw = source.poll()
        if tuple(raw) != frame.raw or _view(source) != frame.expected:
            raise ValueError('丐帮原 poll 单阶段发放与写前提案不符')
        _project_admission(frame, clone)
        packets = coordinator.accepted_combat(raw) if raw else []
        return _complete(frame, packets)
    except (OSError, ValueError):
        if action.owner.store.state is action.before.before_store:
            for name, (value, fields) in zip(_FIELDS, original):
                if isinstance(value, dict):
                    value.clear()
                    value.update(fields)
                setattr(source, name, value)
        raise
    finally:
        _RUNNING.pop(action, None)
