"""原目标地形逐阶段恢复，地形缓存不能替代重新计算的伤害提案。"""
from native_azhu_scheduler import Step
from native_career_action_read import active
from native_career_lifecycle import runtime_stamp
from native_entry_action_phase import _completed_step
import native_career_target_motion_bridge as motion


def validate_waiting(action, pending):
    from native_career_phase_bridge import Commit, _SEAL as phase_seal
    from native_career_action_owner import _fingerprint
    from native_career_target_motion import GroundJob, _SEAL as ground_seal, _job_hash
    bridge = pending.bridge
    row = bridge.rows.get(pending.key)
    phase = pending.phase
    source = pending.source
    job = pending.job
    if (type(pending) is not motion.Pending or pending.seal is not motion._SEAL
            or type(bridge) is not motion.Bridge or bridge.owner is not action.owner
            or bridge.e is not action.entry
            or getattr(action.entry, motion.ATTR, {}).get(id(action.owner)) is not bridge
            or row is None or row['pending'] is not pending or row['prepared'] is not None
            or row['notified'] or action.entry.issued.get(pending.raw) is not phase
            or phase['kind'] != 'default' or phase.get('done') or not phase['valid']
            or type(source) is not Commit or source.seal is not phase_seal
            or source.phase.owner is not action.owner or source.phase.controller is not action.entry
            or source.phase.issued is not phase or source.phase.facts['now'] != action.at
            or source.action.action_read is not action
            or source.action.payload_sha256 != _fingerprint(source.action)
            or type(job) is not GroundJob or job.seal is not ground_seal
            or job.signature != _job_hash(job) or job.authority.source is not source.action
            or job.epoch != bridge.service.epoch or job.token in bridge.service.revoked
            or not any(value is job for value in bridge.service.jobs.values())):
        raise ValueError('首次目标地形等待须绑定本动作原 DEFAULT 和未安装报价')
    return pending


def steps(coordinator):
    entry = coordinator.active[0].entry_skills
    ready = False
    for bridge in tuple(getattr(entry, motion.ATTR, {}).values()):
        for key, row in tuple(bridge.rows.items()):
            pending = row['pending']
            if pending.raw is None:
                continue
            prior = getattr(bridge, '_last_ready_action', None)
            yield Step('entry_target_ground', args=(bridge, key, pending.raw, pending.phase))
            ready |= getattr(bridge, '_last_ready_action', None) != prior
    from native_career_target_runtime import phase_waiting
    return not (ready or phase_waiting(entry))


def poll(coordinator, bridge, key, raw, phase):
    owner = coordinator.dungeon
    action = active(owner)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('目标地形恢复须使用本连接原动作边界')
    entry = action.entry
    if (type(bridge) is not motion.Bridge or bridge.owner is not owner or bridge.e is not entry
            or getattr(entry, motion.ATTR, {}).get(id(owner)) is not bridge):
        raise ValueError('目标地形桥不属于当前原角色和话本')
    row = bridge.rows.get(key)
    if row is None:
        return []
    original = row['pending']
    if original.raw != raw or original.phase is not phase:
        raise ValueError('目标地形恢复原阶段已被替换')
    # Store 失败后的重新报价可能已有 Prepared。其旧 ActionOwner 不可复用，
    # 仍将原 raw 交给 accepted_combat 重新准备整笔事务。
    packets = ([raw] if row['prepared'] is not None and not row['notified']
               else bridge.poll_ready_one(key, notify=False))
    if not packets:
        return []
    pending = entry.pending
    fields = None if pending is None else dict(pending)
    issued = dict(entry.issued)
    before = runtime_stamp(entry)
    result = coordinator.accepted_combat(packets)
    if owner.store.state is action.before.before_store and phase.get('cancel_reason'):
        receipt = _completed_step(action, pending, fields, issued, before, [], phase['cancel_reason'])
        if receipt is not None:
            action.record_entry_step(receipt)
    current = bridge.rows.get(key)
    if current is not None:
        current['notified'] = True
    bridge._last_ready_action = action.token
    return result
