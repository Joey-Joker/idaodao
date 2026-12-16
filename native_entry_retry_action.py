"""原阶段 retry 队列逐项接入阿筑动作，保留原接受与取消凭据。"""
from native_azhu_scheduler import Step
from native_career_action_read import active
from native_career_lifecycle import runtime_stamp
from native_career_phase_guard import poll_one
from native_entry_action_phase import _completed_step


def steps(coordinator):
    entry = coordinator.active[0].entry_skills
    rows = tuple(getattr(entry, '_career_phase_retries', {}).items())
    ready = False
    for raw, row in rows:
        previous = row.get('last_ready_action')
        yield Step('entry_retry', args=(raw, row))
        ready |= row.get('last_ready_action') != previous
    # 原 poll 只在本轮曾有 ready 阶段或仍有等待行时挡住后续 Entry。
    return not (ready or getattr(entry, '_career_phase_retries', {}))


def poll(coordinator, raw, row):
    owner = coordinator.dungeon
    action = active(owner)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('原阶段 retry 缺少本连接的动作边界')
    entry = action.entry
    queue = getattr(entry, '_career_phase_retries', {})
    if queue.get(raw) is not row:
        return []
    if row['owner'] is not owner:
        queue.pop(raw)
        return []
    packets = poll_one(entry, raw, row)
    if not packets:
        return []
    pending = entry.pending
    fields = None if pending is None else dict(pending)
    issued = dict(entry.issued)
    before = runtime_stamp(entry)
    if before != action.before.lifecycle_stamp:
        raise ValueError('原阶段 retry 接受前生命周期已变化')
    result = coordinator.accepted_combat(packets)
    phase = row['phase']
    if (not phase['valid']
            and phase.get('cancel_reason') == 'description_phase_rejected'):
        receipt = _completed_step(action, pending, fields, issued, before, [],
                                  'description_phase_rejected')
        if receipt is not None:
            action.record_entry_step(receipt)
    # 仅供 steps 判断本轮是否占用，Store 失败时保留原行全部字段。
    row['last_ready_action'] = action.token
    return result
