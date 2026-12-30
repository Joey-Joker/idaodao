"""雪衣妹妹在原事件窗口中的已提交状态、发送回执及死亡退场。"""
from dataclasses import dataclass
import copy

from native_career_sister_owner import SisterOwner, NAMESPACE, _hash, _ground_hash
from native_career_sister_runtime import SisterRuntime

_SEAL = object()


def _stamp(service, runtime):
    follow = getattr(service, '_follow_driver', None)
    following = None if follow is None else (
        id(follow), id(follow.service), copy.deepcopy(follow.job), follow.serial,
        tuple((key, id(receipt), id(receipt.seal), id(receipt.driver),
               id(receipt.connection), receipt.token, receipt.packet.hex(), receipt.at,
               receipt.serial) for key, receipt in follow.receipts.items()))
    return (id(service.owner), id(service.e), id(service.connection), id(service._connection),
        service.scope, service.nonce, service.initial_profile, copy.deepcopy(service.initial),
        service.serial, tuple(service.installed.items()),
        tuple((key, id(job), job.signature, _ground_hash(job)) for key, job in service.jobs.items()),
        tuple((key, id(receipt), id(receipt.connection), receipt.scope, receipt.packet.hex(),
               receipt.pending, receipt.write_id, receipt.at) for key, receipt in service.sent.items()),
        id(runtime), id(runtime.c), id(runtime.connection), id(runtime.service),
        runtime.thread, runtime.scene, runtime.closed,
        tuple((key, id(receipt)) for key, receipt in runtime.receipts.items()), following)


@dataclass
class Capture:
    seal: object
    window: object
    service: object
    runtime: object
    stamp: tuple
    ledger: dict
    signature: str
    installed_store: object = None
    installed_stamp: object = None
    installed_ledger: object = None

    def __deepcopy__(self, memo):
        return self


def capture(window):
    service = getattr(window.owner.c, 'sister_owner', None)
    if service is None:
        return None
    runtime = window.owner.c.sister_runtime
    if (type(service) is not SisterOwner or type(runtime) is not SisterRuntime
            or service.owner is not window.owner or service.e is not window.entry
            or service.scope != window.scope or runtime.service is not service
            or runtime.c is not window.owner.c or runtime.connection is not service.connection):
        raise ValueError('历史妹妹须绑定当前原SisterOwner和SisterRuntime')
    service._live(allow_dead=True)
    stamp = _stamp(service, runtime)
    ledger = service.ledger(window.before_state)
    return Capture(_SEAL, window, service, runtime, stamp, ledger, _hash((stamp, ledger)))


def validate(source):
    if source is None:
        return True
    window = source.window
    if (type(source) is not Capture or source.seal is not _SEAL
            or _hash((source.stamp, source.ledger)) != source.signature
            or window.owner.c.sister_owner is not source.service
            or window.owner.c.sister_runtime is not source.runtime
            or _stamp(source.service, source.runtime) != source.stamp
            or source.service.ledger(window.before_state) != source.ledger):
        raise ValueError('历史妹妹原生命周期、地形任务或发送回执已变化')
    return True


def augment(source, view, context):
    validate(source)
    if source is None or view.window is not source.window:
        raise ValueError('历史妹妹事实须来自当前原捕获窗口')
    row = source.service.ledger(view.state)
    if row != source.ledger:
        raise ValueError('环境受击不能改写未结算的妹妹生命周期')
    entity = row['entity']
    if entity is not None and entity.get('follow_motion'):
        from native_career_sister_follow import _lerp, POLICY
        motion = entity['follow_motion']
        physical, wire, _ = _lerp(motion['physical'], motion['wire'],
                                  motion['speed'] * max(0, view.at - motion['at']))
        entity.update(position=physical, wire=wire, position_origin=POLICY)
    return source.service._facts(context, row, view.at)


def prepare_terminal(source, state, store, event_id, at):
    if source is None:
        return None
    validate(source)
    return source.service.prepare_remove(event_id, 'owner_dead', state=state,
                                         store_draft=store, at=at)


def fingerprint(source):
    if source is None:
        return None
    if _hash((source.stamp, source.ledger)) != source.signature:
        raise ValueError('历史妹妹捕获被修改')
    return source.signature


def install(source, removal, draft):
    if source is None:
        return ()
    validate(source)
    window = source.window
    if (source.installed_store is not None or window.owner.store.state is not draft
            or draft is window.before_store
            or window.final.token not in getattr(window.entry, '_career_action_installed', {})):
        raise ValueError('历史妹妹须在同一Store和完整ActionOwner安装后完成一次')
    packets = ()
    if removal is not None:
        result = source.runtime.installed(removal, committed_store=draft, action=window.final)
        packets = result['packets']
    source.installed_store = draft
    source.installed_stamp = _stamp(source.service, source.runtime)
    source.installed_ledger = source.service.ledger()
    return packets


def continue_from(source, previous):
    if source is None and previous is None:
        return
    if (source is None or previous is None or source.service is not previous.service
            or source.runtime is not previous.runtime
            or previous.installed_store is not source.window.before_store
            or source.stamp != previous.installed_stamp or source.ledger != previous.installed_ledger):
        raise ValueError('历史妹妹续窗须继承原已提交状态及发送回执')
