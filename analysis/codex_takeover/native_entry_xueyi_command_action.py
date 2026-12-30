"""逐个原逆骨尘地形任务恢复，同动作接受与 Store 认证。"""
from native_azhu_scheduler import Step
from native_career_action_read import active
from native_career_lifecycle import runtime_stamp
from native_entry_action_phase import _completed_step
import native_xueyi_sister_command as command


def steps(coordinator):
    entry = coordinator.active[0].entry_skills
    ready = False
    for raw, job in tuple(getattr(entry, '_xueyi_sister_command_jobs', {}).items()):
        previous = job.get('last_ready_action')
        yield Step('entry_xueyi_command', args=(raw, job))
        ready |= job.get('last_ready_action') != previous
    return ready or bool(getattr(entry, '_xueyi_sister_command_jobs', {}))


def poll(coordinator, raw, job):
    owner = coordinator.dungeon
    action = active(owner)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('逆骨尘地形恢复须使用本连接原动作边界')
    entry = action.entry
    if getattr(entry, '_xueyi_sister_command_jobs', {}).get(raw) is not job:
        return []
    if job['owner'] is not owner or job['raw'] != raw:
        raise ValueError('逆骨尘任务已脱离原话本 owner 或阶段')
    pending = entry.pending
    fields = None if pending is None else dict(pending)
    issued = dict(entry.issued)
    before = runtime_stamp(entry)
    packets = command.poll_one(entry, raw, job, notify=False)
    result = coordinator.accepted_combat(packets)
    if before != runtime_stamp(entry) and owner.store.state is action.before.before_store:
        reason = job['phase'].get('cancel_reason')
        if reason is not None:
            receipt = _completed_step(action, pending, fields, issued, before, [], reason)
            if receipt is not None:
                action.record_entry_step(receipt)
    if packets:
        job['notified'] = True
        job['last_ready_action'] = action.token
    return result
