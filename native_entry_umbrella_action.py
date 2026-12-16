"""天香伞四点地形等待与原阶段接受共用动作边界。"""
from native_azhu_scheduler import Step
from native_career_action_read import active
from native_career_lifecycle import runtime_stamp
from native_entry_action_phase import _completed_step
import native_career_umbrella_source as umbrella


def steps(coordinator):
    entry = coordinator.active[0].entry_skills
    service = getattr(entry, umbrella.ATTR, None)
    if not umbrella.enabled(entry) or service is None:
        return False
    yield Step('entry_umbrella', args=(None, None))
    ready = False
    for raw, job in tuple(service.pending.items()):
        previous = job.get('last_ready_action')
        yield Step('entry_umbrella', args=(raw, job))
        ready |= job.get('last_ready_action') != previous
    return ready


def poll(coordinator, raw, job):
    owner = coordinator.dungeon
    action = active(owner)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('伞地形恢复须使用本连接原动作边界')
    entry = action.entry
    service = getattr(entry, umbrella.ATTR, None)
    if not umbrella.enabled(entry) or service is None:
        return []
    if raw is None:
        umbrella._trim(service)
        return []
    if service.pending.get(raw) is not job:
        return []
    if job['owner'] is not owner:
        raise ValueError('伞地形请求已脱离原话本 owner')
    pending = entry.pending
    fields = None if pending is None else dict(pending)
    issued = dict(entry.issued)
    before = runtime_stamp(entry)
    packets = umbrella.poll_one(entry, raw, job, notify=False)
    result = coordinator.accepted_combat(packets)
    reason = None
    if before != runtime_stamp(entry) and owner.store.state is action.before.before_store:
        reason = job['phase'].get('cancel_reason')
    if reason is not None:
        receipt = _completed_step(action, pending, fields, issued, before, [], reason)
        if receipt is not None:
            action.record_entry_step(receipt)
    if packets:
        if service.pending.get(raw) is job:
            service.notified.add(raw)
        job['last_ready_action'] = action.token
    return result
