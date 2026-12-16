"""原妹妹召唤和傀儡安置请求的等待预约及单动作恢复。"""
import copy
from dataclasses import dataclass
import hashlib
import pickle
from weakref import WeakValueDictionary

from native_azhu_scheduler import Step
from native_career_action_read import active
from native_career_lifecycle import runtime_stamp

_SEAL = object()
_COMPLETED = WeakValueDictionary()
_SISTER_JOBS_INDEX = 10


def _module(kind):
    import native_career_sister_request as sister
    import native_career_puppet_request as puppet
    return {'sister': sister, 'puppet': puppet}[kind]


def _jobs(kind, row):
    return row['service'].jobs if kind == 'sister' else row['bridge']._jobs


def _row_stamp(row):
    return (id(row), id(row['owner']), id(row['cast']), copy.deepcopy(row['cast']),
            row['generation'], row['scope'], row['cancellation_serial'],
            copy.deepcopy(row['request']), row['direction'], row['target'], row['sequence'],
            id(row['job']), row['job'].signature,
            None if row['proof'] is None else (id(row['proof']), row['proof'].signature))


def _job_stamp(kind, row):
    return tuple((key, id(job), job.signature) for key, job in _jobs(kind, row).items())


def _sister_source(action, row, operation, *, new):
    from native_career_event_sister_source import capture, fingerprint, validate
    from native_career_sister_owner import NAMESPACE, POLICY, _ground_hash, _hash

    source = action.before.sister_source
    service = row['service']
    job = row['job']
    job_key = (job.scope, job.generation, job.flow)
    job_stamp = (job_key, id(job), job.signature, _ground_hash(job))
    if source is None:
        if not new or operation != 'wait' or action.before.services[2] != id(None):
            raise ValueError('妹妹首次预约须来自原未绑定空态')
        runtime = action.owner.c.sister_runtime
        runtime._thread()
        initial = service.initial
        ready_at = initial['ready_at']
        expected_initial = dict(owner=action.entry.actor, scope=action.scope, revision=1,
            entity=None, pending=None, ready_at=ready_at, once=[], hands=False,
            policy=POLICY, scene_released_source='original accepted D47')
        if (not runtime.enabled() or runtime.service is not service
                or runtime.connection is not action.owner.c.connection
                or runtime.scene != (action.entry.actor, id(action.entry), action.scope[1], action.scope[2])
                or runtime.receipts or service.serial != 0 or service.installed or service.sent
                or getattr(service, '_follow_driver', None) is not None
                or initial != expected_initial or not action.at <= ready_at <= action.entry.clock()
                or service.jobs != {job_key: job}):
            raise ValueError('妹妹首次预约包含其他生命周期、任务或发送变化')
        ledger = (action.before.before_state or {}).get(NAMESPACE)
        if ledger and (ledger['entity'] is not None or ledger['pending'] is not None):
            raise ValueError('妹妹首次预约不能认领旧实体或待发送状态')
        source = capture(action.before)
        if source is None or source.service is not service:
            raise ValueError('妹妹首次预约缺少已验证的原服务捕获')
    else:
        fingerprint(source)
        if source.window is not action.before or source.service is not service:
            raise ValueError('妹妹预约缺少原历史生命周期捕获')
        source = copy.copy(source)
        before_jobs = source.stamp[:_SISTER_JOBS_INDEX]
        jobs = source.stamp[_SISTER_JOBS_INDEX]
        after_jobs = source.stamp[_SISTER_JOBS_INDEX + 1:]
        if new:
            if any(item[0] == job_key for item in jobs):
                raise ValueError('妹妹新预约不能替换旧地形任务')
            jobs = (*jobs, job_stamp)
        else:
            if job_stamp not in jobs:
                raise ValueError('妹妹等待或取消缺少原已捕获地形任务')
            if operation == 'drop':
                jobs = tuple(item for item in jobs if item != job_stamp)
        source.stamp = before_jobs + (jobs,) + after_jobs
        source.signature = _hash((source.stamp, source.ledger))
    validate(source)
    return source


@dataclass(frozen=True, eq=False)
class CompletedSummon:
    seal: object
    action: object
    kind: str
    key: tuple
    row: dict
    operation: str
    row_stamp: tuple
    headers: tuple
    services: tuple
    puppet_source: object
    sister_source: object
    jobs: tuple
    rng: object
    signature: str

    def digest(self):
        return hashlib.sha256(pickle.dumps((id(self.action), self.kind, self.key,
            self.operation, self.row_stamp, self.headers, self.services,
            None if self.puppet_source is None else self.puppet_source.signature,
            None if self.sister_source is None else self.sister_source.signature,
            self.jobs, self.rng), protocol=5)).hexdigest()

    def validate(self, action):
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or self.row_stamp != _row_stamp(self.row)
                or self.jobs != _job_stamp(self.kind, self.row)):
            raise ValueError('召唤等待凭据的原请求、预约或地形任务已变化')
        action.boundary.validate(action.owner.document_mechanics)
        rows = _module(self.kind)._rows(action.entry)
        if self.operation == 'wait':
            if rows.get(self.key) is not self.row:
                raise ValueError('召唤等待必须保留原请求行')
        elif self.operation == 'drop':
            if rows.get(self.key) is self.row:
                raise ValueError('召唤取消仍保留原请求行')
        else:
            raise ValueError('未知召唤等待步骤')
        expected = copy.copy(action.before)
        expected.headers = self.headers
        expected.services = self.services
        expected.puppet_source = self.puppet_source
        expected.sister_source = self.sister_source
        expected.validate()
        if (tuple(action.owner.casts) != tuple(self.headers[0])
                or runtime_stamp(action.entry) != action.before.lifecycle_stamp
                or action.owner.rng.getstate() != self.rng):
            raise ValueError('召唤等待包含其他施法或生命周期变化')
        from native_dungeon_units import rows as target_rows
        targets = dict(target_rows(action.owner))
        if (targets.keys() != action.before.targets.keys()
                or any(targets[actor] is not node or node != before
                       for actor, (node, before) in action.before.targets.items())):
            raise ValueError('召唤等待包含目标变化')
        return self


def _receipt(action, kind, key, row, operation, *, rng, new=False):
    headers = copy.deepcopy(action.before.headers)
    services = action.before.services
    source = action.before.puppet_source
    sister_source = action.before.sister_source
    job = row['job']
    if operation == 'wait':
        cast = row['cast']
        if (row['owner'] is not action.owner or action.owner.casts.get(key) is not cast
                or cast['charged'] or cast['accepted'] or cast['request'] != row['request']
                or row['generation'] != action.entry.generation or row['scope'] != action.scope
                or row['cancellation_serial'] != action.entry.cancellation_serial
                or row['proof'] is not None or not any(value is job for value in _jobs(kind, row).values())):
            raise ValueError('召唤等待缺少同场未扣费原预约')
        if new:
            from skill_protocol import decode_cast_request
            action.boundary.validate_request(action.owner.c, 0x172, action.boundary.inner)
            request = decode_cast_request(action.boundary.inner)
            expected_cast = dict(request=request, charged=False, hit=False, accepted=False,
                                 created=action.at, instance=action.owner.instance, scene=action.owner.scene)
            if key != (request['spell_id'], request['request_flow']) or cast != expected_cast:
                raise ValueError('召唤等待预约必须精确对应原 received 请求')
            headers[0].pop(key, None)
            headers[0][key] = (id(cast), dict(created=action.at, charged=False,
                entry_controller=None, entry_generation=None, entry_scope=None,
                request=copy.deepcopy(request), wuhen_interruption=None))
            while len(headers[0]) > 256:
                del headers[0][next(iter(headers[0]))]
        if kind == 'sister':
            from native_career_sister_owner import Ground, _SEAL as seal, _ground_hash
            service = row['service']
            if (type(job) is not Ground or job.seal is not seal or job.service is not service
                    or job.signature != _ground_hash(job) or job.cast_identity != id(cast)
                    or action.owner.c.sister_runtime.service is not service):
                raise ValueError('妹妹等待缺少原地形任务封存')
            if new and services[2] == id(None):
                services = services[:2] + (id(service),) + services[3:]
        else:
            from native_career_puppet_bridge import GroundJob, _SEAL as seal, _ground_signature
            if (type(job) is not GroundJob or job.seal is not seal or job.bridge is not row['bridge']
                    or job.signature != _ground_signature(job)):
                raise ValueError('傀儡等待缺少原地形任务封存')
        if (job.scope != action.scope or job.generation != row['generation']
                or (job.root, job.flow) != key):
            raise ValueError('召唤地形任务不属于原请求')
        terrain = action.owner.terrain
        pending = terrain.waiting.get(job.ticket)
        if (pending is None or pending[1]['scene'] != action.scope[2]
                or pending[1]['actor'] != str(action.entry.actor)
                or pending[1]['map_id'] != action.scope[1]
                or pending[1]['points'] != list(job.points)):
            raise ValueError('召唤等待缺少原 terrain ticket')
    elif headers[0].get(key, (None,))[0] == id(row['cast']):
        headers[0].pop(key)
    if kind == 'puppet':
        from native_career_event_puppet_source import _digest
        if source is None or source.bridge is not row['bridge']:
            raise ValueError('傀儡预约缺少原历史生命周期捕获')
        source = copy.copy(source)
        jobs = source.bridge_stamp[-1]
        if new:
            job_key = (job.scope, job.generation, job.flow, job.destination)
            jobs = (*jobs, (job_key, id(job), job.signature))
        elif operation == 'drop':
            jobs = tuple(item for item in jobs if item[1] != id(job))
        source.bridge_stamp = source.bridge_stamp[:-1] + (jobs,)
        source.signature = _digest(source)
    else:
        sister_source = _sister_source(action, row, operation, new=new)
    receipt = CompletedSummon(_SEAL, action, kind, key, row, operation, _row_stamp(row),
        headers, services, source, sister_source, _job_stamp(kind, row), rng, '')
    object.__setattr__(receipt, 'signature', receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    action.record_entry_summon(receipt)


def waiting(entry, kind, key, row, *, new, rng):
    action = active(entry)
    if action is not None:
        _receipt(action, kind, key, row, 'wait', new=new, rng=rng)


def discard(entry, kind, key, row, *, installed=False):
    rows = _module(kind)._rows(entry)
    if rows.get(key) is not row:
        return
    rows.pop(key)
    owner = row['owner']
    cast = row['cast']
    if not installed and owner.casts.get(key) is cast and not cast['charged'] and not cast['accepted']:
        owner.casts.pop(key)
    jobs = _jobs(kind, row)
    for job_key, job in tuple(jobs.items()):
        if job is row['job']:
            jobs.pop(job_key)
    if not installed and active(entry) is not None:
        owner.terrain.cancel_height(row['job'].ticket)


def resume(entry, kind, key, row):
    rows = _module(kind)._rows(entry)
    if rows.get(key) is not row:
        return [], False
    owner = row['owner']
    action = active(entry)
    rng = owner.rng.getstate()
    if (row['generation'] != entry.generation
            or action is not None and row['scope'] != action.scope
            or row['cancellation_serial'] != entry.cancellation_serial
            or owner.casts.get(key) is not row['cast']
            or owner.c.active[0].entry_skills is not entry):
        discard(entry, kind, key, row)
        if action is not None:
            _receipt(action, kind, key, row, 'drop', rng=rng)
        return [], False
    store = owner.store.state
    cast_order = tuple(owner.casts)
    try:
        packets = entry.handle_entry(*key, row['direction'], row['target'], sequence_id=row['sequence'])
    except OSError:
        if owner.store.state is store and key not in owner.casts:
            owner.casts[key] = row['cast']
            ordered = {item: owner.casts[item] for item in cast_order}
            ordered.update(owner.casts)
            owner.casts.clear()
            owner.casts.update(ordered)
        raise
    if not entry.last_result.get('pending_ground'):
        if entry.last_result.get('accepted'):
            rows.pop(key, None)
        else:
            discard(entry, kind, key, row)
            if action is not None:
                _receipt(action, kind, key, row, 'drop', rng=rng)
    row['last_attempt'] = object()
    return packets, True


def steps(coordinator):
    entry = coordinator.active[0].entry_skills
    for kind in ('sister', 'puppet'):
        for key, row in tuple(_module(kind)._rows(entry).items()):
            previous = row.get('last_attempt')
            yield Step('entry_summon', args=(kind, key, row))
            if row.get('last_attempt') is not previous:
                return False
        if _module(kind)._rows(entry):
            return False
    return True


def poll(coordinator, kind, key, row):
    action = active(coordinator.dungeon)
    if action is None or action.owner.c is not coordinator or row['owner'] is not action.owner:
        raise ValueError('召唤恢复须属于当前阿筑原动作')
    packets, waiting = resume(action.entry, kind, key, row)
    return coordinator.accepted_combat(packets) if packets else []
