"""阿筑中唐门原生命周期、发送、阶段和镜像确认的逐项调度。"""
from native_azhu_scheduler import Step
from native_career_action_read import active
from native_career_puppet_owner import NAMESPACE, _sha
import native_career_tangmen_owned_channel as channel
import native_tangmen_owned_image as image


class TransportFailure(RuntimeError):
    """真实socket发送失败须交回原连接异常处理，不能作为Store重试。"""


def steps(coordinator):
    """在原puppet_runtime.poll位置恢复，每次yield只执行一个原操作。"""
    runtime = coordinator.puppet_runtime
    if (runtime is None or not runtime.enabled() or not coordinator.scene_ready
            or runtime._motion_pending()):
        return
    yield Step('tangmen', args=('puppet-bind', runtime))
    bridge = runtime.bridge
    if bridge is None:
        return
    yield Step('tangmen', args=('puppet-reset', runtime))
    branch = (bridge.controller.state or {}).get(NAMESPACE, {}).get('4', {})
    pending = branch.get('pending')
    now = bridge.owner.clock()
    if (pending and now >= pending['expires'] or any(
            row['state'] == 'awaiting_original_owner' and now >= row['expires']
            for row in branch.get('requests', ()))):
        yield Step('tangmen', args=('puppet-expiry', runtime))
    for write_id in tuple(runtime.receipts):
        yield Step('tangmen', args=('puppet-ack', runtime, write_id))
    yield Step('tangmen', args=('puppet-ground', runtime))
    pending = (bridge.controller.state or {}).get(NAMESPACE, {}).get('4', {}).get('pending')
    if pending is None:
        return
    if bridge.owner.clock() >= pending['expires']:
        yield Step('tangmen', args=('puppet-expiry', runtime))
        return
    for packet in bridge.pending_outbox():
        yield Step('tangmen', args=('puppet-send', runtime, bridge, pending['token'], packet))
    # sendall在上一动作完成后才有回执，ACK必须取得新的原时间边界。
    for write_id in tuple(runtime.receipts):
        yield Step('tangmen', args=('puppet-ack', runtime, write_id))


def owned_steps(coordinator):
    """在Entry原owned-channel位置恢复，先逐个镜像ACK再逐服务阶段。"""
    entry = coordinator.active[0].entry_skills
    if not channel.enabled(entry):
        return
    from native_action_observation import capture
    request = image.capture_next(entry)
    while request is not None:
        yield Step('tangmen', args=('image-ack', request), boundary=request.boundary,
                   observation=capture(coordinator.dungeon, request.boundary))
        request = image.capture_next(entry)
    for service in tuple(channel._services(entry)):
        if service.source is None:
            continue
        yield Step('tangmen', args=('channel-issue', service))
        job = service.pending
        if job is not None and entry.clock() >= job['retry_at']:
            yield Step('tangmen', args=('channel-hit', service, job))


def dispatch(coordinator, operation, *args):
    """仅由Coordinator._action_tangmen_step在真实ActionRead中调用。"""
    owner = coordinator.dungeon
    action = active(owner)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('唐门调度必须处于本连接原动作中')
    receipt = None
    packets = []
    if operation.startswith('puppet-'):
        runtime = args[0]
        if runtime is not coordinator.puppet_runtime or runtime.c is not coordinator:
            raise ValueError('唐门调度的伙伴连接已更换')
        kind = operation.removeprefix('puppet-')
        if kind == 'send':
            _, bridge, token, packet = args
            if bridge is not runtime.bridge:
                raise ValueError('伙伴发送的原场景绑定已更换')
            pending = (action.entry.state or {}).get(NAMESPACE, {}).get('4', {}).get('pending')
            if pending is None or pending['token'] != token:
                return []
            if runtime.c.dungeon.clock() >= pending['expires']:
                packets, receipt = runtime.poll_step('expiry', action=action)
                if receipt is not None:
                    action.record_tangmen_step(receipt)
                return packets
            if runtime.connection is not coordinator.connection:
                raise ValueError('伙伴发送必须使用原Coordinator socket')
            try:
                claimed, receipt = runtime.send_one(coordinator.connection, packet, action=action)
            except OSError as error:
                raise TransportFailure('唐门伙伴原socket发送失败') from error
            if not claimed:
                raise ValueError('伙伴调度未认领原已提交outbox')
        elif kind == 'ack':
            _, write_id = args
            if write_id not in runtime.receipts:
                return []
            pending = action.entry.state[NAMESPACE]['4']['pending']
            if runtime.c.dungeon.clock() >= pending['expires']:
                # 真实发送租约已过期时，只能在达到期限的新边界提交expiry。
                # 早边界的失败ACK退队，后续generator取得新边界后清理。
                packets, receipt = runtime.poll_step('expiry', action=action)
            else:
                packets, receipt = runtime.poll_step(kind, action=action, write_id=write_id)
        elif kind in ('bind', 'reset', 'expiry', 'ground'):
            packets, receipt = runtime.poll_step(kind, action=action)
            # 原伙伴outbox保留待发送字节，后续send步骤负责唯一socket写入。
            packets = []
        else:
            raise ValueError('未知伙伴调度操作')
    elif operation in ('channel-issue', 'channel-hit'):
        service = args[0]
        if (not any(service is row for row in channel._services(action.entry))
                or service.e is not action.entry
                or service.source is not None and service.source.owner is not owner):
            raise ValueError('暗器阶段须属于当前原控制器和话本')
        if operation == 'channel-issue':
            _, receipt = service.poll_one(action=action)
        else:
            _, job = args
            if service.pending is not job or service.issued.get(job['raw']) is not job:
                return []
            packets, receipt = channel.accept_one(owner, job['raw'], action=action)
    elif operation == 'image-ack':
        request, = args
        packets, receipt = image.poll_one(action.entry, request.key, action=action, captured=request)
        from native_career_image_transfer import accepted_feedback
        accepted = []
        for packet in packets:
            result = accepted_feedback(owner, packet)
            accepted.extend([packet] if result is None else result)
        packets = accepted
    else:
        raise ValueError('未知唐门自主调度操作')
    if receipt is not None:
        action.record_tangmen_step(receipt)
    return packets


def queue_owned_send(coordinator, connection, packet):
    """原外层sender以此替代阿筑伙伴立即send/ACK，认领后入同一Actions队列。"""
    runtime = coordinator.puppet_runtime
    actions = coordinator._azhu_actions
    if (runtime is None or not runtime.enabled() or runtime.bridge is None
            or actions is None
            or coordinator.dungeon.document_mechanics is not actions.mechanic):
        return False
    if (type(packet) is not bytes or len(packet) < 23
            or int.from_bytes(packet[4:8], 'big') != 0xda3 or packet[22] != 9
            or int.from_bytes(packet[12:20], 'big') != coordinator.role['actor_id']):
        return False
    if connection is not coordinator.connection or connection is not runtime.connection:
        raise ValueError('伙伴发送队列必须使用原连接')
    bridge = runtime.bridge
    pending = (bridge.controller.state or {}).get(NAMESPACE, {}).get('4', {}).get('pending')
    if pending is None or _sha(packet) != pending['packet_sha256']:
        return False
    if actions.closed or actions.failure is not None:
        return True
    if bridge.owner.clock() < pending['expires'] and not bridge.owns_packet(packet):
        return False
    from native_azhu_actions import PendingAction
    from native_action_observation import capture
    from native_raid_team import MAX_OUTBOX
    args = ('puppet-send', runtime, bridge, pending['token'], packet)
    callback = coordinator._action_tangmen_step
    if any(row.callback == callback and row.args == args for row in actions.pending):
        return True
    if len(actions.pending) >= MAX_OUTBOX:
        raise ValueError('Azhu original action queue full')
    boundary = coordinator._request_source.poll()
    observation = capture(coordinator.dungeon, boundary)
    actions.pending.append(PendingAction(boundary, observation, callback, args))
    return True
