"""原阶段发放、取消与接受共用动作边界及精确完成凭据。"""
import copy
from dataclasses import dataclass, replace
import hashlib
import pickle
from weakref import WeakValueDictionary

from native_career_action_read import active
from native_career_lifecycle import runtime_stamp

_SEAL = object()
_COMPLETED = WeakValueDictionary()


def _expanded_stamp(stamp):
    """清 pending 会移动共享对象的首次出现位置，比较时展开 ref 并保留身份。"""
    objects = {}

    def collect(value):
        if isinstance(value, dict):
            for child in value.values():
                collect(child)
        elif isinstance(value, tuple):
            if value and value[0] == 'object':
                objects[value[-1]] = value
            elif value and value[0] in ('dict', 'list', 'tuple', 'set', 'frozenset',
                                        'Coefficient', 'Paid', 'Window', '_Source', 'Cast'):
                objects[value[1]] = value
            for child in value:
                collect(child)

    def expand(value, path=frozenset()):
        if isinstance(value, dict):
            return {key: expand(child, path) for key, child in value.items()}
        if not isinstance(value, tuple):
            return value
        if len(value) == 2 and value[0] == 'ref':
            if value[1] in path:
                return value
            return expand(objects[value[1]], path | {value[1]})
        return tuple(expand(child, path) for child in value)

    collect(stamp)
    return expand(stamp)


def _updated_stamp(stamp, **fields):
    """只修改 runtime_stamp 中原字典的指定标量，保留容器和子对象身份。"""
    values = dict(stamp[2])
    for key, value in fields.items():
        values[('str', key)] = (type(value).__name__, value)
    return stamp[:2] + (tuple(values.items()),)


@dataclass(frozen=True, eq=False)
class CompletedStep:
    seal: object
    producer: object
    action: object
    kind: str
    before: dict
    after: dict
    state: object
    serial: int
    headers: tuple
    prediction: object
    signature: str
    waiting: object = None
    sister_waiting: object = None
    target_waiting: object = None
    self_motion_waiting: object = None
    party_waiting: object = None

    def digest(self):
        prediction = None if self.prediction is None else (id(self.prediction[0]), self.prediction[1])
        waiting = None if self.waiting is None else tuple(
            id(value) if index in (0, 2) else value for index, value in enumerate(self.waiting))
        sister_waiting = None if self.sister_waiting is None else (
            self.sister_waiting[0], id(self.sister_waiting[1]), self.sister_waiting[2])
        target_waiting = None if self.target_waiting is None else (
            id(self.target_waiting), id(self.target_waiting.job), self.target_waiting.job.signature)
        self_motion_waiting = None if self.self_motion_waiting is None else (
            self.self_motion_waiting[0], id(self.self_motion_waiting[1]), self.self_motion_waiting[2])
        return hashlib.sha256(pickle.dumps((id(self.producer), id(self.action),
            self.kind, self.before, self.after, self.state, self.serial, self.headers, prediction, waiting,
            sister_waiting, target_waiting, self_motion_waiting,
            None if self.party_waiting is None else tuple(id(v)for v in self.party_waiting)), protocol=5)).hexdigest()

    def validate(self, action):
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.producer is not action.entry
                or self.signature != self.digest()
                or self.before != action.before.lifecycle_stamp
                or self.after != runtime_stamp(action.entry)
                or action.owner.store.state is not action.before.before_store):
            raise ValueError('普通阶段完成凭据的原动作或生命周期已变化')
        action.boundary.validate(action.owner.document_mechanics)
        # 仅放行本步骤已核对的 Entry 状态和发放头。资源、目标、队伍、
        # 神兵、冷却和其他原窗口字段仍使用动作前的完整校验。
        expected = copy.copy(action.before)
        expected.before_state = self.state
        expected.lifetime = expected.lifetime[:2] + (self.serial,)
        expected.headers = self.headers
        expected.validate()
        from native_dungeon_units import rows
        targets = dict(rows(action.owner))
        if (targets.keys() != action.before.targets.keys()
                or any(targets[actor] is not node or node != before
                       for actor, (node, before) in action.before.targets.items())):
            raise ValueError('普通阶段完成凭据的原目标已变化')
        if self.prediction is not None:
            movement, position = self.prediction
            if action.owner.c.movement is not movement or movement.position != position:
                raise ValueError('普通 CHANT 的原移动预测未完成')
        if self.waiting is not None:
            from native_career_umbrella_source import Service, ATTR, SPIN, FIRST, _job_signature
            service, raw, job, signature = self.waiting
            phase = action.entry.issued.get(raw)
            if (type(service) is not Service or getattr(action.entry, ATTR, None) is not service
                    or service.e is not action.entry or service.pending.get(raw) is not job
                    or job['owner'] is not action.owner or job['phase'] is not phase
                    or job['raw'] != raw or job['signature'] != signature or signature != _job_signature(job)
                    or job['scope'] != action.scope or job['generation'] != action.entry.generation
                    or job['origin'] != action.position or job['started'] != action.at
                    or not action.at < job['deadline'] or job['anchor'] is not None
                    or raw in service.notified or phase['root'] != SPIN or phase['skill'] != FIRST
                    or phase['kind'] != 'default' or phase.get('done') or phase['valid'] is not True):
                raise ValueError('原首段发放缺少同次未完成伞地形请求')
        if self.sister_waiting is not None:
            from native_xueyi_sister_command import validate_waiting
            raw, job, signature = self.sister_waiting
            if job['signature'] != signature:
                raise ValueError('逆骨尘首次地形等待凭据已变化')
            validate_waiting(action, raw, job)
        if self.target_waiting is not None:
            from native_entry_target_action import validate_waiting
            validate_waiting(action, self.target_waiting)
        if self.party_waiting is not None:
            from native_azhu_party_service import validate_waiting
            validate_waiting(action,self.party_waiting)
        if self.self_motion_waiting is not None:
            from native_entry_self_motion_action import validate_waiting
            validate_waiting(action, *self.self_motion_waiting)
        return self


def _completed_step(action, pending, fields, issued, before, packets, cancel_reason, *, waiting=None, sister_waiting=None, target_waiting=None, self_motion_waiting=None, party_waiting=None, completed_raw=None):
    from native_taibai_current_source import INPUT_ACTOR_ROOTS
    entry = action.entry
    after = runtime_stamp(entry)
    if before == after:
        return None
    expected = _expanded_stamp(before)
    old_entry = expected['entry']
    old_issued = old_entry[4]
    expected_issued = dict(old_issued[2])
    state = copy.deepcopy(action.before.before_state)
    serial = action.before.lifetime[2]
    if cancel_reason is not None and not packets:
        kind = 'cancel'
    elif cancel_reason is None and pending is not None and entry.pending is None:
        if packets or fields['index'] < len(fields['plan']['stages']):
            raise ValueError('普通阶段尚未耗尽，不能认证清除 pending')
        expected['entry'] = old_entry[:3] + (('NoneType', None), old_issued)
        kind = 'exhausted'
    elif pending is not None and (len(packets) == 1 or party_waiting is not None
            or packets and fields['plan']['spell'] in INPUT_ACTOR_ROOTS):
        raw = packets[0]
        phase = entry.issued[raw]
        rejected = cancel_reason == 'description_phase_rejected'
        if (phase['kind'] != 'open' and waiting is None and sister_waiting is None
                and target_waiting is None and self_motion_waiting is None and party_waiting is None and not rejected):
            return None  # DEFAULT 由原 Store/record_phase 认证。
        plan = fields['plan']
        stage = plan['stages'][fields['index']]
        tianfeng = plan['spell'] == 16101001 and plan.get('original_manual_chain')
        phase_time = fields['next_at'] if tianfeng or plan.get('_current_taibai_feiyan_timing') else action.at
        opening = phase['kind'] == 'open'
        if (entry.pending is not (None if rejected else pending) or issued.get(raw) is phase
                or rejected and opening
                or opening and (fields['mode'] != 'open'
                    or not (stage['delay'] or stage.get('split_open')) or raw != stage['open'])
                or not opening and (phase['kind'] != 'default' or raw != stage['default']
                    or fields['mode'] == 'open' and (stage['delay'] or stage.get('split_open')))):
            raise ValueError('阶段必须来自原待发阶段的一次新发放')
        from native_shenbing_active import phase_annotation as shenbing_annotation
        from native_zhenpai_recast import main as town_main
        from native_career_sequence import phase_annotation
        core = dict(kind=phase['kind'], skill=stage['skill'], root=plan['spell'], flow=plan['flow'],
            generation=entry.generation, binding=fields['binding'], valid=True,
            ordinal=fields['index'] + 1, expires=action.at + max(5, stage['hold'] + 2),
            last=fields['index'] + 1 == len(plan['stages']),
            behavior=stage.get('override') or stage['behavior'], strike_type=stage.get('strike_type', 0),
            literal_book_anchor=plan.get('literal_book_anchor'),
            mount_replacement_serial=plan.get('mount_replacement_serial'),
            literal_stop_source=plan.get('literal_stop_source'),
            common_motion_operations=entry.phase_motion(plan, stage['skill'], fields['index'] + 1),
            event_modifiers=stage.get('event_modifiers'),
            town_recast_source=plan.get('_town_recast_source') if town_main(entry, plan['spell']) else None,
            shenbing_active=shenbing_annotation(stage),
            career_sequence=phase_annotation(plan, fields['index'] + 1))
        if rejected:
            core.update(valid=False, cancel_reason=cancel_reason)
        if phase != core:
            raise ValueError('普通阶段发放字段与原阶段不符')
        if plan['spell'] in INPUT_ACTOR_ROOTS or (party_waiting is not None and tianfeng and not opening):
            # 开招或等待队长授权时，从动作前的状态核对本段施法者状态包。
            from native_taibai_current_source import input_actor_packets
            caster = copy.copy(entry)
            caster.state, caster.serial = state, serial
            if packets[1:] != input_actor_packets(caster, phase, stage, action.at):
                raise ValueError('太白施法者状态包与原子段不符')
            state, serial = caster.state, caster.serial
        elif len(packets) != 1:
            raise ValueError('共享阿筑预约包含额外阶段包')
        if opening:
            expected_pending = _updated_stamp(old_entry[3], mode='default',
                end=phase_time + stage['hold'], next_at=phase_time + stage['delay'] / 1000)
        elif fields['mode'] == 'open':
            expected_pending = _updated_stamp(old_entry[3], index=fields['index'] + 1,
                end=phase_time + stage['hold'], next_at=phase_time + stage['hold'])
        else:
            from native_career_sequence import minimum_gap
            from native_entry_skills import FALLBACK_HOLD
            expected_pending = _updated_stamp(old_entry[3], mode='open', index=fields['index'] + 1,
                next_at=max(fields['end'], action.at + minimum_gap(stage, FALLBACK_HOLD)))
        key = ('bytes', raw.hex())
        expected_issued[key] = dict(_expanded_stamp(after)['entry'][4][2])[key]
        expected['entry'] = old_entry[:3] + (expected_pending,
            old_issued[:2] + (tuple(expected_issued.items()),))
        kind = 'open' if opening else 'ground-wait'
    else:
        return None
    if cancel_reason is not None:
        if entry.pending is not None:
            raise ValueError('原阶段取消仍保留待发阶段')
        for key, row in expected_issued.items():
            if dict(row[2])[('str', 'valid')][1]:
                row = _updated_stamp(row, cancel_reason=cancel_reason)
            expected_issued[key] = _updated_stamp(row, valid=False)
        if completed_raw is not None:
            key = ('bytes', completed_raw.hex())
            expected_issued[key] = _updated_stamp(expected_issued[key], done=True)
        expected['entry'] = (old_entry[0], old_entry[1] + 1, old_entry[2] + 1,
            ('NoneType', None), old_issued[:2] + (tuple(expected_issued.items()),))
        from native_basic_attacks import interrupt
        interrupt(state)
        kind = 'cancel'
    if _expanded_stamp(after) != expected or entry.state != state:
        raise ValueError('普通阶段完成包含非本步骤的职业变化')
    from native_career_event_read import _headers
    headers = _headers(action.owner, entry)
    headers = (action.before.headers[0], headers[1], headers[2])
    receipt = CompletedStep(_SEAL, entry, action, kind, before, after, state, serial, headers, None, '', waiting, sister_waiting, target_waiting, self_motion_waiting, party_waiting)
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return receipt


def complete_party_cancel(action, original, before):
    """原Service取消已授予阶段，认证原cancel及该raw唯一done标记。"""
    service, pending = original
    member = service.member
    raw = pending['packet']
    if (member.runtime is not action.owner or member.combat is not service
            or service.party_boundary is not action.boundary or service.pending is not None
            or pending['phase'] is not action.entry.issued[raw] or not pending['cancel_reason']):
        raise ValueError('共享阿筑阶段取消缺少原Service发放')
    receipt = _completed_step(action, None, None, None, before, (), pending['cancel_reason'], completed_raw=raw)
    if receipt is not None:action.record_entry_step(receipt)


def _open_completion(receipt, raw):
    """两个原普攻 CHANT 在接受时消费 open，并安装原移动预测。"""
    from native_basic_attack_motion import CHANT_KNOWN, live_chant_distance, prepare
    action = receipt.action
    entry = action.entry
    phase = entry.issued[raw]
    key = (entry.profile['id'], phase['root'], phase['skill'])
    if key not in CHANT_KNOWN and live_chant_distance(key, raw) is None:
        return receipt
    from native_entry_runtime import _snapshot
    cast = action.owner.casts[(phase['root'], phase['flow'])]
    context = _snapshot(action.owner, dict(spell=phase['root'], flow=phase['flow'],
                                          target=cast['entry_scope']['boss'] or 0))
    job = prepare(action.owner, raw, phase, context)
    if job is None:
        return receipt
    after = copy.deepcopy(receipt.after)
    issued = after['entry'][4]
    fields = dict(issued[2])
    key = ('bytes', raw.hex())
    fields[key] = _updated_stamp(fields[key], done=True)
    after['entry'] = after['entry'][:4] + (issued[:2] + (tuple(fields.items()),),)
    headers = copy.deepcopy(receipt.headers)
    headers[1][raw][1]['done'] = True
    movement = job['movement']
    prediction = None if movement is None else (movement,
        job['end'] if movement.actor == entry.actor else job['previous_prediction'])
    receipt = replace(receipt, after=after, headers=headers, prediction=prediction, signature='')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    return receipt


def poll(coordinator):
    from native_taibai_current_source import INPUT_ACTOR_ROOTS
    owner=coordinator.dungeon
    action=active(owner)
    if action is None:raise ValueError('原阶段轮询缺少阿筑动作边界')
    entry=action.entry
    from native_career_tangmen_owned_channel import replaces_pending
    if replaces_pending(entry):return []
    before_store=owner.store.state
    before_state, before_serial = entry.state, entry.serial
    pending=entry.pending
    pending_fields=None if pending is None else dict(pending)
    issued=dict(entry.issued)
    before=runtime_stamp(entry)
    if before!=action.before.lifecycle_stamp:
        raise ValueError('普通阶段发放前生命周期已变化')
    cancel_reason=None
    if pending is not None:
        from fashion_fan_skills import ROOT,STAGES,lock_active
        plan=pending['plan'];index=pending['index']
        if 0<index<len(STAGES) and plan['spell']==ROOT and not lock_active(entry):
            cancel_reason='fan_dance_lock_ended'
        elif(action.at+1e-6>=pending['next_at'] and index and pending['mode']=='open'
             and entry.data['entries'].get(plan['spell'],{}).get('basic_attack')):
            skill=plan['stages'][index-1]['skill']
            phases=[p for p in issued.values() if p.get('generation')==entry.generation
                and p.get('root')==plan['spell'] and p.get('flow')==plan['flow']
                and p.get('skill')==skill and p.get('kind')=='default' and p.get('ordinal')==index]
            if len(phases)==1 and(phases[0].get('valid')is not True or action.at>phases[0].get('expires',float('inf'))):
                cancel_reason='basic_unconsumed_phase_expired'
    try:
        packets=entry._next_entry_phase()
        step=_completed_step(action,pending,pending_fields,issued,before,packets,cancel_reason)
        if step is not None and step.kind=='open':
            step=_open_completion(step,packets[0])
        result=coordinator.accepted_combat(packets)
        if step is None and owner.store.state is before_store and len(packets)==1:
            phase=entry.issued[packets[0]]
            if not phase['valid'] and phase.get('cancel_reason')=='description_phase_rejected':
                step=_completed_step(action,pending,pending_fields,issued,before,packets,
                    'description_phase_rejected')
        if step is None and owner.store.state is before_store and len(packets)==1 and not result:
            from native_career_umbrella_source import ATTR
            service=getattr(entry,ATTR,None)
            job=None if service is None else service.pending.get(packets[0])
            if job is not None and job['anchor'] is None:
                step=_completed_step(action,pending,pending_fields,issued,before,packets,None,
                    waiting=(service,packets[0],job,job['signature']))
            if step is None:
                job=getattr(entry,'_xueyi_sister_command_jobs',{}).get(packets[0])
                if job is not None and job['ready'] is None:
                    step=_completed_step(action,pending,pending_fields,issued,before,packets,None,
                        sister_waiting=(packets[0],job,job['signature']))
            if step is None:
                from native_career_target_motion_bridge import ATTR as target_attr
                bridge=getattr(entry,target_attr,{}).get(id(owner))
                rows=() if bridge is None else bridge.rows.values()
                waiting=next((row['pending']for row in rows if row['pending'].raw==packets[0]),None)
                if waiting is not None:
                    step=_completed_step(action,pending,pending_fields,issued,before,packets,None,
                        target_waiting=waiting)
            if step is None:
                from native_entry_self_motion_action import waiting_evidence
                waiting=waiting_evidence(action,packets[0])
                if waiting is not None:
                    step=_completed_step(action,pending,pending_fields,issued,before,packets,None,
                        self_motion_waiting=waiting)
        if step is None and owner.store.state is before_store and packets and result==packets[1:]:
            from native_azhu_party_receiver import Receiver
            if type(owner.document_mechanics)is Receiver:
                service=owner.shared_npc.combat
                if service is not None and service.pending is not None and service.pending.get('packet')==packets[0]:
                    step=_completed_step(action,pending,pending_fields,issued,before,packets,None,
                        party_waiting=(service,service.pending,packets[0]))
        if step is not None:
            step.validate(action)
            action.record_entry_step(step)
        return result
    except OSError:
        if owner.store.state is before_store:
            if pending is not None:
                if plan['spell'] in INPUT_ACTOR_ROOTS or plan['spell']==16101001 and plan.get('original_manual_chain'):
                    entry.state, entry.serial = before_state, before_serial
                pending.clear()
                pending.update(pending_fields)
            entry.pending=pending
            entry.issued.clear()
            entry.issued.update(issued)
        raise
