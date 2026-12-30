"""旧 Skills 原请求和单个 DEFAULT 发放沿用原 accepted 与 Store。"""
import copy
from dataclasses import dataclass
from weakref import WeakValueDictionary

from native_career_action_read import active
from native_career_event_read import _hash, _headers, _tracking
from native_career_lifecycle import runtime_stamp
from skill_phase_policy import POSTPONE_MS

ROOTS = frozenset((*POSTPONE_MS, 18101501, 18102001))
_SEAL = object()
_COMPLETED = WeakValueDictionary()


def _window(skills):
    w = skills.zhenwu_window
    return None if w is None else (w.until, w.marker_active, w.interrupt_until,
        id(w.driver_tail), copy.deepcopy(w.driver_tail))


def _skills(skills):
    return (id(skills), id(skills.entry_skills), id(skills.movement),
        None if skills.movement is None else skills.movement.position,
        tuple((id(row), copy.deepcopy(row)) for row in skills.pending),
        tuple((key, tuple(packets)) for key, packets in skills.seen.items()),
        id(skills.zhenwu_window), _window(skills))


def _casts(owner):
    return tuple((key, id(cast), copy.deepcopy({name: cast.get(name) for name in
        ('request', 'created', 'charged', 'accepted', 'hit', 'instance', 'scene')}),
        id(cast.get('landing')), copy.deepcopy(cast.get('landing')),
        id(cast.get('driver')), copy.deepcopy(cast.get('driver')))
        for key, cast in owner.casts.items())


def _state(action):
    from native_dungeon_units import rows
    owner, entry = action.owner, action.entry
    return _hash((vars(owner.store.state), entry.state, entry.scope, entry.serial,
        entry.generation, runtime_stamp(entry), _headers(owner, entry),
        _casts(owner), _skills(owner.c.active[0]), owner.effect.powers,
        owner.effect.ready_at, owner.cooldowns, owner.active_cd_bindings,
        owner.rng.getstate(), owner.next_stage, owner.flow, _tracking(owner),
        tuple((actor, id(node), node) for actor, node in rows(owner))))


def _snapshot(skills):
    entry, movement, window = skills.entry_skills, skills.movement, skills.zhenwu_window
    return dict(pending=skills.pending, seen=skills.seen.copy(),
        position=None if movement is None else movement.position,
        window=None if window is None else (window.until, window.marker_active,
            window.interrupt_until, window.driver_tail),
        state=entry.state, state_fields=copy.deepcopy(entry.state), scope=entry.scope,
        serial=entry.serial,
        entry_pending=entry.pending, issued=tuple((row, dict(row)) for row in entry.issued.values()),
        cancellation=entry.cancellation_serial, interruption=entry.interruption_serial,
        wudu=None if skills.wudu_advanced is None else dict(skills.wudu_advanced._buffs))


def _restore(skills, saved):
    entry = skills.entry_skills
    skills.pending = saved['pending']
    skills.seen.clear()
    skills.seen.update(saved['seen'])
    if skills.movement is not None:
        skills.movement.position = saved['position']
    if skills.zhenwu_window is not None:
        (skills.zhenwu_window.until, skills.zhenwu_window.marker_active,
         skills.zhenwu_window.interrupt_until, skills.zhenwu_window.driver_tail) = saved['window']
    entry.state = saved['state']
    if entry.state is not None:
        entry.state.clear()
        entry.state.update(saved['state_fields'])
    entry.scope, entry.pending = saved['scope'], saved['entry_pending']
    # 本动作未提交、未发包的报价分配由原 boundary 重试复用。
    entry.serial = saved['serial']
    for row, fields in saved['issued']:
        row.clear()
        row.update(fields)
    entry.cancellation_serial = saved['cancellation']
    entry.interruption_serial = saved['interruption']
    if skills.wudu_advanced is not None:
        skills.wudu_advanced._buffs.clear()
        skills.wudu_advanced._buffs.update(saved['wudu'])


def begin_request(skills, inner, request):
    action = active(skills.entry_skills)
    if action is None or request['spell_id'] not in ROOTS:
        return None
    owner = action.owner
    key = request['spell_id'], request['request_flow']
    action.boundary.validate_request(owner.c, 0x172, inner)
    cast = owner.casts[key]
    if (skills is not owner.c.active[0] or cast['charged'] or cast['accepted']
            or cast['created'] != action.at or owner.store.state is not action.before.before_store):
        raise ValueError('旧 Skills 请求须来自本次未付款 preflight')
    captured = dict(action=action, skills=skills, key=key, cast=cast, inner=inner,
        request=copy.deepcopy(request), saved=_snapshot(skills), cast_before=dict(cast),
        generated=None, root=None, hits=[], store=owner.store.state)
    action._skills_pending_request = captured
    return captured


def capture_request(captured, packets, delay_ms):
    if captured is None:
        return
    action, skills = captured['action'], captured['skills']
    action.validate()
    captured['generated'] = tuple(packets)
    captured['delay_ms'] = delay_ms
    if delay_ms:
        row, = skills.pending
        if row[0] != action.at + delay_ms / 1000 or row[2:4] != captured['key']:
            raise ValueError('旧 Skills 延迟发放不属于原请求时刻')
        captured['source'] = row
    else:
        captured['source'] = skills.zhenwu_window.driver_tail
        if captured['source'][0] != action.at + .6:
            raise ValueError('真武尾包未保留原600ms期限')
    captured['source_fields'] = copy.deepcopy(captured['source'])


def capture_root(owner, key, cast, packet, proposed, ordinary_transition):
    action = active(owner)
    captured = None if action is None else getattr(action, '_skills_pending_request', None)
    if captured is None or captured['key'] != key:
        return
    if captured['root'] is not None or captured['cast'] is not cast or packet not in captured['generated']:
        raise ValueError('旧 Skills root 完成点不属于原请求')
    captured['root'] = (packet, copy.deepcopy(proposed), copy.deepcopy(ordinary_transition),
        copy.deepcopy(action.entry.state), runtime_stamp(action.entry))


def capture_hit(owner, key, cast, packet, plan, transition):
    action = active(owner)
    captured = None if action is None else getattr(action, '_skills_pending_poll', None)
    if captured is None:
        return
    if (captured['key'] != key or captured['cast'] is not cast
            or packet not in captured['generated'] or captured['hits']):
        raise ValueError('一次旧 Skills 动作只能完成一个原 pending 命中')
    captured['hits'].append((packet, copy.deepcopy(plan), transition))


@dataclass(frozen=True, eq=False)
class CompletedPending:
    seal: object
    action: object
    kind: str
    skills: object
    key: tuple
    cast: object
    source: object
    source_fields: object
    request: object
    generated: tuple
    root: object
    hits: tuple
    after_store: object
    state: str
    packets: tuple
    signature: str

    @property
    def committed(self):
        return self.after_store is not self.action.before.before_store

    def digest(self):
        return _hash((id(self.action), id(self.skills), self.kind, self.key, id(self.cast),
            id(self.source), self.source_fields, self.request, self.generated, self.root,
            tuple((raw, plan, id(transition)) for raw, plan, transition in self.hits),
            id(self.after_store), self.state, self.packets))

    def validate(self, action):
        owner = action.owner
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or owner.c.active[0] is not self.skills or self.skills.entry_skills is not action.entry
                or owner.casts.get(self.key) is not self.cast
                or owner.store.state is not self.after_store or _state(action) != self.state):
            raise ValueError('旧 Skills 原待发源、Store 或完成安装状态已变化')
        action.boundary.validate(owner.document_mechanics)
        if not self.cast['accepted'] or not self.cast['charged']:
            raise ValueError('旧 Skills 完成须有原 accepted 付款')
        from native_career_mechanic_state import profile_fingerprint
        if profile_fingerprint(action.entry.profile) != action.before.profile:
            raise ValueError('旧 Skills 完成改变了原职业配置')
        if self.kind == 'request':
            action.boundary.validate_request(owner.c, 0x172, self.request)
            if self.root is None or self.hits:
                raise ValueError('旧 Skills 首次请求须完成原 root 并保留延迟命中')
            raw, proposed, ordinary, entry_state, lifecycle = self.root
            if (raw not in self.generated or action.entry.state != entry_state
                    or runtime_stamp(action.entry) != lifecycle):
                raise ValueError('旧 Skills 原付款后的 Entry 安装不符')
            if self.source != self.source_fields:
                raise ValueError('旧 Skills 原请求生成的待发源已变化')
            if (not any(row is self.source for row in self.skills.pending)
                    and (self.skills.zhenwu_window is None
                         or self.skills.zhenwu_window.driver_tail is not self.source)):
                raise ValueError('旧 Skills 原请求尚未安装其待发源')
            from native_dungeon_damage import skill_metadata
            meta = skill_metadata(self.key[0], owner.c.profile)
            if owner.cooldowns[owner._cd_key(self.key[0])] != action.at + meta['cooldown_ms'] / 1000:
                raise ValueError('旧 Skills 冷却未使用原动作时刻')
            if ({k: v for k, v in vars(self.after_store).items() if k != 'achievements'}
                    != {k: v for k, v in vars(proposed).items() if k != 'achievements'}):
                raise ValueError('旧 Skills 原付款 Store 不符')
        else:
            if self.source != self.source_fields or action.at < self.source_fields[0]:
                raise ValueError('旧 Skills 到期动作缺少原待发源或逻辑期限')
            if self.kind == 'pending' and any(row is self.source for row in self.skills.pending):
                raise ValueError('旧 Skills 原 pending 尚未退休')
            if self.kind == 'driver_tail' and self.skills.zhenwu_window.driver_tail is not None:
                raise ValueError('真武原 driver_tail 尚未退休')
            if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
                raise ValueError('旧 Skills 延迟 DEFAULT 改变了其他 Entry 阶段')
            if self.committed:
                if len(self.hits) != 1:
                    raise ValueError('旧 Skills Store 缺少原单次命中证据')
                from native_dungeon_azhu_combat import Transition, validate
                raw, plan, transition = self.hits[0]
                if type(transition) is not Transition:
                    raise ValueError('旧 Skills 命中须来自阿筑原输出事务')
                validate(transition, self.after_store, after_store=True)
                node, before = action.before.targets[plan['target']]
                if (transition.store_before is not action.before.before_store
                        or transition.target is not node or raw not in self.generated
                        or tuple(plan['expected_hp']) != tuple(before['hp'])
                        or tuple(plan['new_hp']) != tuple(node['hp'])
                        or not self.cast['hit'] or transition.payload['impacts'][0]['plans'] != [plan]
                        or owner.document_mechanics.finished_serial != transition.payload['state']['serial']):
                    raise ValueError('旧 Skills 原目标、伤害或输出事务未完整安装')
            else:
                action.before.validate()
                if self.hits:
                    raise ValueError('旧 Skills 无 Store 步骤不得签已完成伤害')
        if self.kind == 'request' or not self.committed:
            from native_dungeon_units import rows
            nodes = dict(rows(owner))
            if (nodes.keys() != action.before.targets.keys()
                    or any(nodes[actor] is not node or node != state
                           for actor, (node, state) in action.before.targets.items())):
                raise ValueError('旧 Skills 无命中步骤夹带了目标变化')
        return self


def _complete(captured, kind, packets, *, source=None):
    action = captured['action']
    result = CompletedPending(_SEAL, action, kind, captured['skills'], captured['key'],
        captured['cast'], source, captured['source_fields'], captured.get('inner'),
        captured['generated'], captured.get('root'), tuple(captured['hits']),
        action.owner.store.state, _state(action), tuple(packets), '')
    object.__setattr__(result, 'signature', result.digest())
    _COMPLETED[id(result)] = result
    result.validate(action)
    return result


def dispatch_request(coordinator, inner, dispatch):
    action = active(coordinator.dungeon)
    if action is None:
        return dispatch()
    try:
        packets = dispatch()
    except OSError:
        captured = getattr(action, '_skills_pending_request', None)
        if captured is not None and action.owner.store.state is captured['store']:
            _restore(captured['skills'], captured['saved'])
            captured['cast'].clear()
            captured['cast'].update(captured['cast_before'])
        raise
    captured = getattr(action, '_skills_pending_request', None)
    if captured is not None and captured['generated'] is not None:
        receipt = _complete(captured, 'request', packets, source=captured['source'])
        action.record_skills_pending(receipt)
    return packets


def steps(coordinator):
    from native_azhu_scheduler import Step
    skills = coordinator.active[0]
    for row in tuple(skills.pending):
        yield Step('skills_pending', args=('pending', row))
    if skills.zhenwu_window is not None and skills.zhenwu_window.driver_tail is not None:
        yield Step('skills_pending', args=('driver_tail', skills.zhenwu_window.driver_tail))


def poll(coordinator, kind, source):
    action = active(coordinator.dungeon)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('旧 Skills 待发动作须来自当前原边界')
    action.before.validate()
    owner, skills = action.owner, coordinator.active[0]
    if kind == 'pending':
        if not any(row is source for row in skills.pending):
            return [], None
        key = source[2], source[3]
    elif kind == 'driver_tail':
        if skills.zhenwu_window.driver_tail is not source:
            return [], None
        from native_zhenwu_dungeon import signature
        flows = {signature(raw)[2] for raw in source[1] if signature(raw) is not None}
        candidates = [key for key in owner.casts if key[0] in (18101501, 18102001) and key[1] in flows]
        if len(candidates) != 1:
            raise ValueError('真武原尾包缺少唯一收到的 root')
        key, = candidates
    else:
        raise ValueError('未知旧 Skills 待发步骤')
    if action.at < source[0]:
        return [], None
    cast = owner.casts[key]
    if not cast['accepted'] or not cast['charged']:
        raise ValueError('旧 Skills 待发源尚未由原 accepted 付款')
    saved = _snapshot(skills)
    captured = dict(action=action, skills=skills, key=key, cast=cast, hits=[],
        source_fields=copy.deepcopy(source))
    action._skills_pending_poll = captured
    try:
        raw = (skills.poll_pending(at=action.at, source=source) if kind == 'pending'
               else skills.zhenwu_window.poll(at=action.at))
        captured['generated'] = tuple(raw)
        packets = coordinator.accepted_combat(raw)
    except OSError:
        if owner.store.state is action.before.before_store:
            _restore(skills, saved)
        raise
    return packets, _complete(captured, kind, packets, source=source)
