"""原自身位移地形逐阶段恢复，继续使用原接受事务。"""
from native_azhu_scheduler import Step
from native_career_action_read import active, KEY
from native_career_lifecycle import runtime_stamp
from native_entry_action_phase import _completed_step
import native_career_motion_bridge as motion


def steps(coordinator):
    entry = coordinator.active[0].entry_skills
    bridge = getattr(entry, motion.ATTR, None)
    if bridge is None:
        return True
    ready = False
    for key, row in tuple(bridge.rows.items()):
        previous = row.get('last_ready_action')
        yield Step('entry_self_motion', args=(bridge, key, row))
        ready |= row.get('last_ready_action') != previous
    return not (ready or bridge.rows)


def poll(coordinator, bridge, key, row):
    owner = coordinator.dungeon
    action = active(owner)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('自身位移恢复须使用本连接原动作边界')
    entry = action.entry
    if (type(bridge) is not motion.Bridge or bridge.owner is not owner
            or bridge.e is not entry or getattr(entry, motion.ATTR, None) is not bridge):
        raise ValueError('自身位移桥不属于当前原角色和话本')
    packets = motion.poll_one(entry, key, row, notify=False)
    if not packets:
        return []
    pending = entry.pending
    fields = None if pending is None else dict(pending)
    issued = dict(entry.issued)
    before = runtime_stamp(entry)
    result = coordinator.accepted_combat(packets)
    phase = row['pending'].phase
    if owner.store.state is action.before.before_store and phase.get('cancel_reason'):
        receipt = _completed_step(action, pending, fields, issued, before,
                                  [], phase['cancel_reason'])
        if receipt is not None:
            action.record_entry_step(receipt)
    if bridge.rows.get(key) is row:
        row['notified'] = True
    row['last_ready_action'] = action.token
    return result


def waiting_evidence(action, raw):
    bridge = getattr(action.entry, motion.ATTR, None)
    if bridge is None:
        return None
    for row in bridge.rows.values():
        if row['pending'].raw == raw and row['prepared'] is None:
            signature = row['pending'].job.signature
            validate_waiting(action, raw, row, signature)
            return raw, row, signature
    return None


def validate_waiting(action, raw, row, signature):
    from native_career_motion_owner import GroundJob, _SEAL, _job_hash
    entry = action.entry
    bridge = getattr(entry, motion.ATTR, None)
    pending = row['pending']
    job = pending.job
    phase = entry.issued.get(raw)
    if (type(bridge) is not motion.Bridge or bridge.owner is not action.owner
            or bridge.e is not entry or bridge.rows.get(pending.key) is not row
            or type(pending) is not motion.Pending or pending.seal is not motion._SEAL
            or pending.bridge is not bridge or pending.raw != raw or pending.phase is not phase
            or row['prepared'] is not None or row['notified']
            or type(job) is not GroundJob or job.seal is not _SEAL
            or signature != job.signature or signature != _job_hash(job)
            or not any(value is job for value in bridge.service.jobs.values())
            or job.authority.packet != raw or job.authority.phase is not phase
            or job.authority.owner is not action.owner or job.authority.controller is not entry
            or job.authority.original_context.get(KEY) != action.token
            or job.authority.original_context['now'] != action.at
            or job.action_boundary is not action.boundary
            or job.authority.scope != action.scope or job.authority.generation != entry.generation
            or phase['kind'] != 'default' or phase['valid'] is not True or phase.get('done')
            or job.before_state != action.before.before_state or job.state != job.before_state
            or job.before_store != action.before.before_store or job.store_base != job.before_store
            or job.terrain is not action.owner.terrain or job.ticket in bridge.service.answers
            or (*job.begin['physical_position'], job.begin['position'][3]) != action.position):
        raise ValueError('首次自身位移等待缺少同次原阶段和纯地形任务')
    query = job.terrain.waiting.get(job.ticket)
    if (query is None or query[1]['scene'] != action.scope[2]
            or query[1]['actor'] != str(entry.actor) or query[1]['map_id'] != action.scope[1]
            or query[1]['points'] != list(job.points)):
        raise ValueError('首次自身位移等待缺少原四点地形 ticket')
    return row
