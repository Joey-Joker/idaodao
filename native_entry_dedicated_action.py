"""阿筑原动作中的 Skills 专用窗口清理。"""
import copy
from dataclasses import dataclass
import hashlib
import pickle
from weakref import WeakValueDictionary

from native_career_action_read import active
from native_career_dedicated_bridge import _wudu_view, reconcile_wudu_marker
from native_career_lifecycle import runtime_stamp
from native_wudu_advanced import WuduAdvanced
from native_zhenwu_window import ZhenwuWindow

_SEAL = object()
_COMPLETED = WeakValueDictionary()


def _source(skills, kind):
    if kind == 'zhenwu_window':
        source, expected = skills.zhenwu_window, ZhenwuWindow
    elif kind in ('wudu_advanced', 'wudu_marker'):
        source, expected = skills.wudu_advanced, WuduAdvanced
    else:
        raise ValueError('未知 Skills 专用清理步骤')
    if source is not None and type(source) is not expected:
        raise ValueError('Skills 专用清理须使用原 owner')
    return source


def _view(source):
    if type(source) is WuduAdvanced:
        return _wudu_view(source)
    return copy.deepcopy(dict(until=source.until, marker_active=source.marker_active,
                              interrupt_until=source.interrupt_until, driver_tail=source.driver_tail))


def _bindings(source):
    values = (source.actor, id(source.clock))
    if type(source) is WuduAdvanced:
        values += (id(source.power_effect), id(source.feique_planner))
    return values


def _project(source, before, action, kind):
    clone = copy.copy(source)
    if type(source) is WuduAdvanced:
        clone._buffs = copy.deepcopy(before['buffs'])
    else:
        if before['driver_tail'] and action.at >= before['driver_tail'][0]:
            raise ValueError('真武 driver_tail 须由原专用伤害动作提交')
        for key, value in before.items():
            setattr(clone, key, copy.deepcopy(value))
    packets = (reconcile_wudu_marker(action.entry, clone, at=action.at)
               if kind == 'wudu_marker' else clone.poll(at=action.at))
    return _view(clone), tuple(packets)


@dataclass(frozen=True, eq=False)
class CompletedDedicated:
    seal: object
    action: object
    kind: str
    source: object
    at: float
    before: dict
    after: dict
    packets: tuple
    bindings: tuple
    skills: object
    pending: object
    pending_state: list
    seen: object
    seen_state: object
    rng: object
    next_stage: float
    signature: str

    @property
    def committed(self):
        return False

    def digest(self):
        a = self.action
        return hashlib.sha256(pickle.dumps((id(a), id(a.before), id(a.boundary),
            a.boundary.receive_sequence, self.at, self.kind, id(self.source),
            self.before, self.after, self.packets, self.bindings, id(self.skills),
            id(self.pending), self.pending_state, id(self.seen), self.seen_state,
            a.before.store_sha, a.before.before_state, a.before.lifecycle_stamp,
            a.before.headers, a.before.before_cooldowns, a.before.profile,
            self.rng, a.before_flow, self.next_stage), protocol=5)).hexdigest()

    def validate(self, action):
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or self.at != action.at or self.at != action.boundary.received_ns / 1_000_000_000):
            raise ValueError('Skills 专用完成凭据的动作或封存提案已变化')
        action.boundary.validate(action.owner.document_mechanics)
        action.before.validate()
        skills, source, owner = self.skills, self.source, action.owner
        if (owner.c.active[0] is not skills or skills.entry_skills is not action.entry
                or _source(skills, self.kind) is not source or _bindings(source) != self.bindings
                or source.actor != action.entry.actor or _view(source) != self.after
                or skills.pending is not self.pending or skills.pending != self.pending_state
                or skills.seen is not self.seen or skills.seen != self.seen_state
                or runtime_stamp(action.entry) != action.before.lifecycle_stamp
                or owner.rng.getstate() != self.rng or owner.flow != action.before_flow
                or owner.next_stage != self.next_stage):
            raise ValueError('Skills 专用完成凭据包含原清理以外的变化')
        after, packets = _project(source, self.before, action, self.kind)
        if self.after != after or self.packets != packets:
            raise ValueError('Skills 专用完成凭据与原 owner 清理不符')
        from native_dungeon_units import rows
        targets = dict(rows(owner))
        if (targets.keys() != action.before.targets.keys()
                or any(targets[actor] is not node or node != before
                       for actor, (node, before) in action.before.targets.items())):
            raise ValueError('Skills 专用清理改变了原目标')
        return self


def poll(coordinator, kind):
    """返回 (packets, CompletedDedicated 或 None)，每次处理一个专用 owner。"""
    action = active(coordinator.dungeon)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('Skills 专用清理须属于当前阿筑原动作')
    action.before.validate()
    if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
        raise ValueError('Skills 专用清理之前已有其他生命周期变化')
    skills = coordinator.active[0]
    source = _source(skills, kind)
    if source is None:
        return [], None
    if source.actor != action.entry.actor:
        raise ValueError('Skills 专用清理的原角色已变化')
    before = _view(source)
    after, packets = _project(source, before, action, kind)
    if before == after and not packets:
        return [], None
    receipt = CompletedDedicated(_SEAL, action, kind, source, action.at, before, after,
        packets, _bindings(source), skills, skills.pending, copy.deepcopy(skills.pending),
        skills.seen, copy.deepcopy(skills.seen), action.owner.rng.getstate(),
        action.owner.next_stage, '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    actual = (reconcile_wudu_marker(action.entry, source, at=action.at)
              if kind == 'wudu_marker' else source.poll(at=action.at))
    if tuple(actual) != packets:
        raise ValueError('Skills 原清理反馈与写前提案不符')
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return actual, receipt
