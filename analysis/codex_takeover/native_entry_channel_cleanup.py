"""原血衣过期与天香已提交打断的 Entry 引导清理。"""
from native_career_action_read import active
from native_career_lifecycle import runtime_stamp
from native_entry_action_phase import _completed_step
from native_tianxiang_current_source import cancel_interrupted
from native_xueyi_guard_channel import cancel_expired


def poll(coordinator):
    action = active(coordinator.dungeon)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('Entry 引导清理须属于当前阿筑原动作')
    action.before.validate()
    entry = action.entry
    before = runtime_stamp(entry)
    if before != action.before.lifecycle_stamp:
        raise ValueError('Entry 引导清理之前已有其他生命周期变化')
    pending = entry.pending
    if pending is None:
        return []
    fields = dict(pending)
    issued = dict(entry.issued)
    cancel_reason = None
    cancel_expired(entry)
    if entry.pending is None:
        cancel_reason = 'actual_guard_channel_ended'
    else:
        cancel_interrupted(entry)
        if entry.pending is None:
            cancel_reason = 'current_tianxiang_channel_interrupted_after_store'
    step = _completed_step(action, pending, fields, issued, before, [], cancel_reason)
    if step is not None:
        action.record_entry_step(step)
    return []
