"""成员原共享阶段在同一已结清动作边界完成源收益。"""
from dataclasses import dataclass, replace
import copy
import hashlib
import pickle
from weakref import WeakValueDictionary

_SEAL = object()
_COMPLETED = WeakValueDictionary()


class AwaitSource(Exception):
    def __init__(self, action):
        self.action = action


def remember(service):
    from native_career_action_read import active
    from native_azhu_party_receiver import Receiver
    r = service.member.runtime
    if type(r.document_mechanics) is not Receiver:
        return
    action = active(r)
    if action is None:
        raise ValueError('共享阿筑成员预约须来自本人原Actions')
    service.party_boundary = action.boundary


def waiting(runtime):
    from native_azhu_party_receiver import Receiver
    member = runtime.c.shared_npc
    return (type(runtime.document_mechanics) is Receiver and member is not None
            and member.combat is not None and member.combat.blocked)


def validate_waiting(action, waiting):
    service, pending, raw = waiting
    member = service.member
    if (member.runtime is not action.owner or member.combat is not service
            or service.pending is not pending or pending['packet'] != raw
            or pending['phase'] is not action.entry.issued[raw]
            or service.party_boundary is not action.boundary):
        raise ValueError('共享阿筑阶段等待缺少原发放及预约')
    with member.manager.registry.lock:
        jobs = (*member.encounter.combat_queue, member.encounter.combat_active)
        if not any(job is not None and job['source'] == member.lease.token
                   and job['event'] == pending['event'] and job['kind'] == 'phase' for job in jobs):
            raise ValueError('共享阿筑阶段已无原Service预约')


@dataclass(frozen=True, eq=False)
class CompletedSource:
    seal: object
    action: object
    service: object
    job: object
    before_store: object
    after_store: object
    expected_state: dict
    expected_rng: object
    signature: str

    @property
    def committed(self):
        return self.before_store is not self.after_store

    def digest(self):
        return hashlib.sha256(pickle.dumps((id(self.action), id(self.service), id(self.job),
            id(self.before_store), id(self.after_store), self.expected_state, self.expected_rng), protocol=5)).hexdigest()

    def validate(self, action):
        member = self.service.member
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or action is not self.action or self.signature != self.digest()
                or action.owner is not member.runtime or member.combat is not self.service
                or action.before.before_store is not self.before_store
                or member.runtime.store.state is not self.after_store
                or self.job['kind'] != 'cast' or self.job['status'] != 'settled'
                or member.encounter.combat_history.get((member.lease.token, self.job['event'])) != 'settled'
                or action.entry.state != self.expected_state
                or member.runtime.rng.getstate() != self.expected_rng
                or self.expected_state != self.job['payload']['cast_source_after']
                or self.expected_rng != self.job['payload']['requote_rng_after']
                or self.before_store is not self.after_store):
            raise ValueError('共享阿筑已付款来源缺少原完整安装')
        return self


def run(coordinator, service):
    from native_career_action_read import active
    from native_azhu_shared_damage import validate_source
    action = active(coordinator.dungeon)
    member = service.member
    if action is None or member.team.c is not coordinator or service.party_boundary is not action.boundary:
        raise ValueError('共享阿筑来源收尾须同原动作边界')
    before = coordinator.dungeon.store.state
    from native_career_lifecycle import runtime_stamp
    cancelling = (service.pending if service.pending is not None
                  and 'phase' in service.pending and service.pending.get('cancel_reason') else None)
    cancel_before = runtime_stamp(action.entry) if cancelling is not None else None
    with member.manager.registry.lock:
        job = member.encounter.combat_active
        completing = (job is not None and job['source'] == member.lease.token
                      and job['kind'] == 'cast' and job['status'] == 'committed')
        if completing:
            validate_source(service, job)
            expected_state = copy.deepcopy(job['payload']['cast_source_after'])
            expected_rng = copy.deepcopy(job['payload']['requote_rng_after'])
    try:
        packets = service.poll()
    except OSError:
        if coordinator.dungeon.store.state is not before:
            raise
        raise AwaitSource(action)
    with member.manager.registry.lock:
        current = member.encounter.combat_active
        if (current is not None and current['source'] == member.lease.token
                and current['status'] in ('prepared', 'target_committing', 'target_committed', 'committed')):
            # 原prepare中的ActionRead身份也被报价封存。等待目标线程时保存同一对象。
            raise AwaitSource(action)
    if completing:
        receipt = CompletedSource(_SEAL, action, service, job, before, coordinator.dungeon.store.state,
                                  expected_state, expected_rng, '')
        receipt = replace(receipt, signature=receipt.digest())
        _COMPLETED[id(receipt)] = receipt
        action.record_party_source(receipt)
    if cancelling is not None:
        from native_entry_action_phase import complete_party_cancel
        complete_party_cancel(action, (service, cancelling), cancel_before)
    return packets


def poll_member(member):
    from native_azhu_party_receiver import Receiver
    from native_azhu_actions import PendingAction
    service = member.combat
    m = member.runtime.document_mechanics
    if (service.pending is not None and 'gold_command' in service.pending
            and service.pending.get('cancel_reason')):
        return service.poll()
    if type(m) is not Receiver or not m.ready:
        return service.poll()
    if not service.blocked:
        return []
    actions = member.team.c._azhu_actions
    if actions is None or actions.closed:
        raise ValueError('共享阿筑成员来源没有原动作队列')
    boundary = service.party_boundary
    if not actions.pending or actions.pending[0].callback != member.team.c._action_azhu_party_source:
        actions.pending.appendleft(PendingAction(boundary, None, member.team.c._action_azhu_party_source, (service,)))
    return actions.poll()
