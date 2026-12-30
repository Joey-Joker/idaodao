"""原魅力外观快照键、显示开关及查询。保存前核对本地照片。"""
from copy import deepcopy
import struct

from charm_state import ensure
from native_purchase_store import transaction_lock
from skill_protocol import request_body, response

SAVE, SWITCH, QUERY, SYNC = 0x7E66, 0x7E68, 0x7E6A, 0x7E6C
REQUESTS = {SAVE, SWITCH, QUERY}
REJECTED = -120008


def string(value):
    encoded = value.encode('utf8') + b'\0'
    return struct.pack('>I', len(encoded)) + encoded


def records(state):
    rows = state.charm.get('snapshots', {})
    return b''.join(struct.pack('>i', int(key)) + string(row['key']) + bytes([row['shown']])
                    for key, row in sorted(rows.items(), key=lambda pair: int(pair[0])))


def initial(state):
    return response(SYNC, struct.pack('>ii', 0, len(state.charm.get('snapshots', {}))) + records(state))


def validate(rows):
    if type(rows) is not dict or len(rows) > 800:
        raise ValueError('魅力快照数量错误')
    for key, row in rows.items():
        if (type(key) is not str or not key.isascii() or not key.isdecimal() or not 0 < int(key) < 2**31
                or str(int(key)) != key or type(row) is not dict or row.keys() != {'key', 'shown'}
                or type(row['key']) is not str or '\0' in row['key'] or len(row['key'].encode('utf8')) > 255
                or type(row['shown']) is not int or row['shown'] not in (0, 1)):
            raise ValueError('魅力快照记录错误')


def handle(service, mid, inner):
    mall = service.c.active[2]
    store = mall.store
    try:
        body = request_body(mid, inner)
        if int.from_bytes(inner[16:24], 'big') != mall.actor:
            raise ValueError('魅力快照角色不匹配')
        if mid == QUERY:
            if len(body) != 8:
                raise ValueError('魅力快照查询长度错误')
            actor, = struct.unpack('>Q', body)
            own = actor == mall.actor
            # 查询回包是收藏室卡片视图，记录比7E6C额外包含iCard_id。
            # 当前本地角色没有收藏室卡片来源，独立快照通过7E6C恢复。
            return [response(QUERY + 1, struct.pack('>iQi', 0 if own else REJECTED, actor, 0))]
        if len(body) < 5:
            raise ValueError('魅力快照请求缺失')
        fid, = struct.unpack_from('>i', body)
        if fid <= 0:
            raise ValueError('魅力快照外观编号错误')
        if mid == SWITCH:
            if len(body) != 5 or body[4] not in (0, 1):
                raise ValueError('魅力快照开关错误')
            value = body[4]
        else:
            if len(body) < 9:
                raise ValueError('魅力快照图片键缺失')
            length, = struct.unpack_from('>I', body, 4)
            if not 1 <= length <= 256 or len(body) != 8 + length or body[-1] or b'\0' in body[8:-1]:
                raise ValueError('魅力快照图片键长度错误')
            value = body[8:-1].decode('utf8')
    except ValueError as error:
        service.emit('charm_snapshot_rejected', actor=mall.actor, reason=str(error))
        return []
    try:
        with transaction_lock(store):
            store.assert_current_save()
            if mid == SAVE:
                import charm_images
                if charm_images.server is None:
                    raise ValueError('魅力照片服务未启动')
                charm_images.server.require_saved(mall.actor, fid, value)
            draft = deepcopy(store.state)
            snapshots = ensure(draft).setdefault('snapshots', {})
            key = str(fid)
            row = dict(snapshots.get(key, dict(key='', shown=0)))
            row['shown' if mid == SWITCH else 'key'] = value
            if key not in snapshots or snapshots[key] != row:
                snapshots[key] = row
                validate(snapshots)
                store._commit(draft)
        reply = (response(SAVE + 1, struct.pack('>ii', 0, fid) + string(value)) if mid == SAVE else
                 response(SWITCH + 1, struct.pack('>iiB', 0, fid, value)))
        return [reply, initial(store.state)]
    except (ValueError, OSError) as error:
        service.emit('charm_snapshot_rejected', actor=mall.actor, reason=str(error))
        return [response(SAVE + 1, struct.pack('>ii', REJECTED, fid) + string('')) if mid == SAVE else
                response(SWITCH + 1, struct.pack('>iiB', REJECTED, fid, value))]
