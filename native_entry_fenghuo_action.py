"""原已付款风火单 job 的 Store、阶段安装与有限预算完成凭据。"""
import copy
from dataclasses import dataclass
import hashlib
import pickle
from weakref import WeakValueDictionary

from native_career_action_read import active
from native_career_lifecycle import runtime_stamp
import native_shendao_fenghuo_owner as fenghuo

_SEAL = object()
_COMPLETED = WeakValueDictionary()


def _digest(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()


def _state(action):
    from native_career_event_read import _headers
    from native_dungeon_units import rows
    owner, entry = action.owner, action.entry
    return _digest((vars(owner.store.state), entry.state, entry.scope,
        entry.generation, entry.serial, runtime_stamp(entry), _headers(owner, entry),
        owner.effect.powers, owner.cooldowns, owner.rng.getstate(), owner.next_stage,
        tuple((actor, id(node), node) for actor, node in rows(owner))))


def _budget(service):
    pending = service.pending
    return dict(source=id(service.source), generation=service.generation,
        done=tuple(sorted(service.done)), active=service.active, next=service.next,
        wire_flow=service.wire_flow,
        pending=None if pending is None else (id(pending), copy.deepcopy(pending)),
        issued=tuple((raw, id(job), copy.deepcopy(job))
                     for raw, job in service.issued.items()))


@dataclass(frozen=True, eq=False)
class Completed:
    seal: object
    action: object
    service: object
    source: object
    kind: str
    before_state: str
    before_budget: dict
    after_budget: dict
    after_store: object
    after_state: str
    proof: object
    job: object
    receipt: object
    quotes: tuple
    packets: tuple
    signature: str

    @property
    def committed(self):
        return self.kind == 'hit'

    def __deepcopy__(self, memo):
        return self

    def digest(self):
        return _digest((id(self.action), id(self.service), id(self.source),
            None if self.source is None else self.source.signature, self.kind,
            self.before_state, self.before_budget, self.after_budget,
            id(self.after_store), self.after_state, id(self.proof), id(self.job),
            self.receipt, self.quotes, self.packets))

    def validate(self, action):
        owner, entry = action.owner, action.entry
        service, source = self.service, self.source
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or getattr(entry, fenghuo.ATTR, None) is not service or service.e is not entry
                or service.source is not source or _budget(service) != self.after_budget
                or owner.store.state is not self.after_store or _state(action) != self.after_state):
            raise ValueError('风火完成凭据、原 job 或完整安装状态已变化')
        action.boundary.validate(owner.document_mechanics)
        if source is not None and (source.owner is not owner or source.entry is not entry
                or source.seal is not fenghuo._SEAL or source.signature != fenghuo._signature(source)):
            raise ValueError('风火完成凭据的原付款来源已变化')
        if self.kind == 'hit':
            from native_career_phase_bridge import Commit, _SEAL as seal
            from native_career_action_owner import _fingerprint
            p, job = self.proof, self.job
            if (type(p) is not Commit or p.seal is not seal or p.store is not self.after_store
                    or p.phase.owner is not owner or p.phase.controller is not entry
                    or p.action.action_read is not action
                    or p.action.payload_sha256 != _fingerprint(p.action)
                    or p.action.before_state != action.before.before_state
                    or vars(p.action.before_store) != vars(action.before.before_store)
                    or p.phase.facts['now'] != action.at or p.phase.scope != action.scope
                    or entry._career_action_installed.get(p.action.token) is not True
                    or self.after_store is action.before.before_store
                    or owner.casts.get((fenghuo.ROOT, source.flow)) is not source.paid
                    or source.paid.get('charged') is not True
                    or source.commit.action.token not in entry._career_action_installed
                    or service.issued.get(job['raw']) is not job
                    or job['stage'] is not source.stages[job['ordinal'] - 1]
                    or p.phase.issued != dict(root=fenghuo.ROOT, flow=source.flow,
                        generation=source.generation, ordinal=job['ordinal'],
                        skill=job['stage']['row']['id'], kind='dedicated')):
                raise ValueError('风火原单次 phase/Store 尚未完整安装')
            expected = copy.deepcopy(self.before_budget)
            done = set(expected['done'])
            if job['ordinal'] in done or job['ordinal'] != next(
                    i for i in range(1, len(source.stages) + 1) if i not in done):
                raise ValueError('风火阶段重复或超出原剩余预算')
            done.add(job['ordinal'])
            body = job['stage']['skill'] == 19130201
            expected.update(done=tuple(sorted(done)), pending=None,
                next=max(action.at, source.start + job['ordinal'] * .375)
                    if body and job['ordinal'] < 9 else action.at,
                active=expected['active'] if body else False)
            if self.after_budget != expected:
                raise ValueError('风火完成步骤消耗了其他 job 或改变原预算')
            expected_receipt = 'owned-fenghuo:' + fenghuo._sha(
                (source.scope, source.flow, source.generation, job['ordinal']))
            if (self.receipt != expected_receipt
                    or self.receipt not in owner.context['casts']
                    or entry.state != p.action.state or owner.rng.getstate() != p.action.rng_after):
                raise ValueError('风火原存档凭据、Entry 或随机源安装不完整')
            powers = copy.deepcopy(action.before.before_effect)
            powers.update(self.after_store.powers)
            powers.update(p.changes)
            if owner.effect.powers != powers:
                raise ValueError('风火原资源安装不完整')
            from native_dungeon_units import rows
            targets = dict(rows(owner))
            for quote in self.quotes:
                actor, plan = quote['target'], quote['damage_plan']
                if (targets[actor]['hp'] != tuple(plan['new_hp'])
                        or self.after_store.travel['instance']['hp'][str(actor)] != list(plan['new_hp'])):
                    raise ValueError('风火原目标 HP 安装不完整')
        elif self.kind in ('pending', 'cancel'):
            if (self.proof is not None or self.packets or self.committed
                    or self.after_store is not action.before.before_store
                    or self.before_state != self.after_state
                    or self.after_budget['done'] != self.before_budget['done']):
                raise ValueError('风火等待或取消混入伤害与预算提交')
            expected = copy.deepcopy(self.before_budget)
            if self.kind == 'cancel':
                expected.update(active=False, pending=None)
            elif expected['pending'] is None:
                from skill_protocol import build_cast_visual_probe
                from skill_behavior_protocol import with_behavior
                job = service.pending
                ordinal = next(i for i in range(1, len(source.stages) + 1)
                               if i not in expected['done'])
                stage = source.stages[ordinal - 1]
                flow = (expected['wire_flow'] + 1) & 65535
                raw = with_behavior(build_cast_visual_probe(fenghuo.ROOT, entry.actor,
                    flow, routine=0x101, caster_direction=source.direction),
                    stage.get('override') or stage['behavior'])
                fields = dict(raw=raw, ordinal=ordinal, stage=stage,
                              retry=action.at, flow=flow)
                if job != fields or service.issued.get(raw) is not job:
                    raise ValueError('风火等待必须保留本次原发放 job')
                issued = list(expected['issued'])
                issued.append((raw, id(job), copy.deepcopy(fields)))
                expected.update(wire_flow=flow, pending=(id(job), copy.deepcopy(fields)),
                                issued=tuple(issued[-32:]))
            if self.after_budget != expected:
                raise ValueError('风火等待或取消混入其他服务变化')
        else:
            raise ValueError('未知风火完成类型')
        return self


def _complete(action, service, kind, before, budget, *, proof=None,
              job=None, receipt=None, quotes=(), packets=()):
    record = Completed(_SEAL, action, service, service.source, kind, before, budget,
        _budget(service), action.owner.store.state, _state(action), proof, job,
        receipt, tuple(copy.deepcopy(quotes)), tuple(packets), '')
    object.__setattr__(record, 'signature', record.digest())
    _COMPLETED[id(record)] = record
    record.validate(action)
    return record


def complete_hit(completion, service, job, commit, receipt, quotes, packets):
    """只由原 accept 的 Store 与全部安装尾部签发。"""
    action, before, budget = completion
    return _complete(action, service, 'hit', before, budget, proof=commit,
                     job=job, receipt=receipt, quotes=quotes, packets=packets)


def poll(coordinator):
    """返回原反馈包及 Completed，供 Coordinator 注册本次单动作结果。"""
    action = active(coordinator.dungeon)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('风火步骤须属于当前阿筑原动作')
    action.before.validate()
    if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
        raise ValueError('风火步骤之前已有其他生命周期变化')
    service = getattr(action.entry, fenghuo.ATTR, None)
    if service is None:
        return [], None
    if service.source is not None and service.source.owner is not action.owner:
        raise ValueError('风火付款来源属于其他 owner')
    service.last_completion = None
    before, budget = _state(action), _budget(service)
    issued = service.poll()
    if not issued:
        if _budget(service) == budget:
            return [], None
        receipt = _complete(action, service, 'cancel', before, budget)
        return [], receipt
    raw, = issued
    packets = fenghuo.accept(action.owner, raw,
        completion=(action, before, _budget(service)))
    receipt = service.last_completion
    if receipt is None:
        receipt = _complete(action, service, 'pending', before, budget)
    return packets, receipt
