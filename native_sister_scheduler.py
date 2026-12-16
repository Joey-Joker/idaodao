"""妹妹绑定和原socket发送在阿筑动作边界中完成。"""
from dataclasses import dataclass
from weakref import WeakValueDictionary
import copy

from native_azhu_scheduler import Step
from native_career_event_sister_source import capture, fingerprint
from native_career_sister_owner import _hash, Sent, _SEAL as OWNER_SEAL

_SEAL = object()
_COMPLETED = WeakValueDictionary()


class TransportFailure(RuntimeError):
    """原socket失败交回连接关闭流程。"""


class AwaitFollowGround(RuntimeError):
    """保留原跟随动作边界，等待已经发出的四点地形回复。"""


@dataclass(frozen=True, eq=False)
class Completed:
    seal: object
    action: object
    operation: str
    source: object
    receipt: object
    signature: str

    def digest(self):
        return _hash((id(self.action), self.operation, fingerprint(self.source),
                      id(self.receipt)))

    def validate(self, action):
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()):
            raise ValueError('妹妹原动作完成凭据已变化')
        source = self.source
        expected = copy.copy(action.before)
        expected.services = expected.services[:2] + (id(source.service),) + expected.services[3:]
        expected.sister_source = source
        expected.validate()
        if self.operation == 'bind':
            if action.before.sister_source is not None or source.ledger['entity'] or source.ledger['pending']:
                raise ValueError('妹妹初始绑定须为空态原服务')
        elif self.operation in ('follow', 'ground'):
            before = action.before.sister_source
            if (before is None or before.service is not source.service
                    or before.ledger != source.ledger or before.stamp[:19] != source.stamp[:19]):
                raise ValueError('妹妹跟随准备只能改变原地形任务和已确认发送回执')
            pending = source.ledger['pending']
            sent = {row[0]: (row[1], row[5]) for row in before.stamp[11]}
            expected_receipts = tuple((key, identity) for key, identity in before.stamp[19]
                if pending and sent.get(key) == (identity, pending['token']))
            if source.stamp[19] != expected_receipts:
                raise ValueError('妹妹跟随准备改变了未完成的生命周期发送回执')
        elif self.operation == 'send':
            receipt = self.receipt
            from native_career_sister_follow import Receipt, _SEAL as FOLLOW_SEAL
            if type(receipt) is Sent:
                valid = (receipt.seal is OWNER_SEAL and receipt.service is source.service
                         and receipt.connection is source.runtime.connection
                         and source.service.sent.get(receipt.write_id) is receipt
                         and source.runtime.receipts.get(receipt.write_id) is receipt)
            else:
                follow = source.service._follow_driver
                valid = (type(receipt) is Receipt and receipt.seal is FOLLOW_SEAL
                         and receipt.driver is follow and receipt.connection is source.runtime.connection
                         and follow.receipts.get(receipt.serial) is receipt)
            if not valid:
                raise ValueError('妹妹发送须有原sendall成功回执')
        else:
            raise ValueError('未知妹妹原动作')
        return self


def steps(coordinator):
    runtime = coordinator.sister_runtime
    if runtime is not None and runtime.enabled() and runtime.scene and runtime.service is None:
        yield Step('sister', args=('bind', runtime))
    if runtime is not None and runtime.enabled() and runtime.service is not None:
        yield Step('sister', args=('follow', runtime))
        job = runtime.service._follow_driver.job
        if job is not None and job['answer'] is None:
            yield Step('sister', args=('ground', runtime, job))


def dispatch(coordinator, operation, runtime, payload=None):
    from native_career_action_read import active
    action = active(coordinator.dungeon)
    if action is None or runtime is not coordinator.sister_runtime or runtime.connection is not coordinator.connection:
        raise ValueError('妹妹步骤须属于当前原连接动作')
    action.before.validate()
    receipt = None
    if operation == 'bind':
        if runtime.service is not None:
            return []
        service = runtime.ensure()
        from native_career_sister_follow import driver
        driver(service)
    elif operation == 'follow':
        service = runtime.service
        from native_career_sister_follow import driver
        follow = driver(service)
        pending = service.ledger()['pending']
        for key, sent in tuple(runtime.receipts.items()):
            if not pending or pending['token'] != sent.pending:
                runtime.receipts.pop(key)
        if coordinator.dungeon.store.state.powers[0][0] > 0:
            follow.prepare_source()
    elif operation == 'ground':
        service = runtime.service
        follow = service._follow_driver
        job = payload
        if follow.job is not job:
            raise ValueError('妹妹跟随地形等待须保留原任务')
        if service.owner.clock() >= job['deadline']:
            follow.job = None
        else:
            terrain = service.owner.terrain
            with terrain.lock:
                ready = job['ticket'] in terrain.results
            if not ready:
                raise AwaitFollowGround('妹妹原四点地形回复尚未到达')
            follow.prepare_source()
    elif operation == 'send':
        packet = payload
        service = runtime.service
        follow = getattr(service, '_follow_driver', None)
        follow_outbox = () if follow is None else follow.outbox()
        if packet not in (*service.pending_outbox(), *follow_outbox):
            return []
        try:
            if not runtime.send_owned_response(coordinator.connection, packet):
                raise ValueError('妹妹发送未认领原已提交outbox')
        except OSError as error:
            raise TransportFailure('妹妹原socket发送失败') from error
        if packet in follow_outbox:
            receipt = next(row for row in follow.receipts.values() if row.packet == packet)
        else:
            pending = service.ledger()['pending']
            receipt = next(row for row in runtime.receipts.values()
                           if row.packet == packet and row.pending == pending['token'])
    else:
        raise ValueError('未知妹妹调度操作')
    source = capture(action.before)
    completed = Completed(_SEAL, action, operation, source, receipt, '')
    object.__setattr__(completed, 'signature', completed.digest())
    _COMPLETED[id(completed)] = completed
    action.record_sister_step(completed)
    return []


def queue_owned_send(coordinator, connection, packet):
    runtime = coordinator.sister_runtime
    actions = coordinator._azhu_actions
    if (runtime is None or not runtime.enabled() or runtime.service is None
            or actions is None or actions.closed
            or coordinator.dungeon.document_mechanics is not actions.mechanic):
        return False
    follow = getattr(runtime.service, '_follow_driver', None)
    follow_outbox = () if follow is None else follow.outbox()
    if packet not in (*runtime.service.pending_outbox(), *follow_outbox):
        return False
    if connection is not coordinator.connection or connection is not runtime.connection:
        raise ValueError('妹妹发送须使用原连接')
    if actions.failure is not None:
        return True
    from native_azhu_actions import PendingAction
    from native_action_observation import capture as capture_observation
    from native_raid_team import MAX_OUTBOX
    args = ('send', runtime, packet)
    callback = coordinator._action_sister_step
    if any(row.callback == callback and row.args == args for row in actions.pending):
        return True
    if len(actions.pending) >= MAX_OUTBOX:
        raise ValueError('Azhu original action queue full')
    boundary = coordinator._request_source.poll()
    observation = capture_observation(coordinator.dungeon, boundary)
    actions.pending.append(PendingAction(boundary, observation, callback, args))
    return True
