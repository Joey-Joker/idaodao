"""原别业土地查询、竞拍和分线协议。"""

from dataclasses import dataclass
import struct

from build_create_role_probe import cs
from skill_protocol import request_body, response


RECOMMEND_QUERY, RECOMMEND = 0x72A4, 0x7293
BROWSE, BROWSE_REPLY, BID_NOTICE, BID, BID_REPLY = range(0x7294, 0x7299)
ATTENTION_QUERY, ATTENTION_REPLY, ATTENTION_ADD, ATTENTION_ADD_REPLY, ATTENTION_REMOVE, ATTENTION_REMOVE_REPLY = range(0x7299, 0x729F)
PLANE_QUERY, PLANE_REPLY = 0x729F, 0x72A0
DETAIL, DETAIL_REPLY = 0x72C4, 0x72C5
OWNED_QUERY, OWNED_REPLY = 0x72CE, 0x72CF
TRANSFER_STATE, TRANSFER_STATE_REPLY = 0x72B6, 0x72B7
TRANSFER_LIST, TRANSFER_LIST_REPLY = 0x72A5, 0x72A6
TRANSFER_BUY, TRANSFER_BUY_REPLY = 0x72A7, 0x72A8
TRANSFER_CANCEL, TRANSFER_CANCEL_REPLY = 0x72A9, 0x72AA
BID_CANCEL, BID_CANCEL_REPLY = 0x72FA, 0x72FB
SCENE = 0x72F6
EDIT_ACCESS = 0x7304
BUILDING_QUERY, BUILDING_SYNC, VERSION_SYNC = 0x71B5, 0x71B6, 0x7303
BUILDING_DIG_SYNC = 0x71BF
PAGE_SIZE = 13  # 391C8AC: astLand_arr 的原始上限。
ATTENTION_PAGE_SIZE = 15  # 391CF2C: 关注列表astLand_arr上限。
TRANSFER_PAGE_SIZE = 10
AUCTION_ROW = struct.Struct('>QQ7iQBQ')
OWNED_ROW = struct.Struct('>QQ7i')


@dataclass(frozen=True)
class Browse:
    filters: tuple
    union_only: int
    order: int
    page: int


def body(mid, actor, packet):
    if int.from_bytes(packet[16:24], 'big') != actor:
        raise ValueError('别业请求角色不符')
    return request_body(mid, packet)


def decode_building_query(actor, packet):
    payload = body(BUILDING_QUERY, actor, packet)
    if len(payload) != 4:
        raise ValueError('别业建造信息查询长度无效')
    return struct.unpack('>i', payload)[0]


def decode_browse(actor, packet):
    payload = body(BROWSE, actor, packet)
    if len(payload) != 36:
        raise ValueError('别业竞拍筛选长度无效')
    filters = tuple(struct.unpack_from('>Bi', payload, i*5) for i in range(6))
    union, order, page = struct.unpack_from('>BBi', payload, 30)
    if (any(enabled not in (0, 1) for enabled, _ in filters)
            or union not in (0, 1) or order not in (0, 1, 2) or page < 1):
        raise ValueError('别业竞拍筛选参数无效')
    return Browse(filters, union, order, page)


def decode_transfer_state(actor, packet):
    payload = body(TRANSFER_STATE, actor, packet)
    if len(payload) != 5:
        raise ValueError('别业转让状态请求长度无效')
    reserved, biz = struct.unpack('>iB', payload)
    if biz not in (0, 1):
        raise ValueError('别业转让查询业务类型无效')
    return reserved, biz


def decode_transfer_listing(actor, packet):
    payload = body(TRANSFER_LIST, actor, packet)
    if len(payload) < 21:
        raise ValueError('别业转让请求长度无效')
    land, = struct.unpack_from('>Q', payload)
    name_size, = struct.unpack_from('>I', payload, 8)
    if not 1 <= name_size <= 32 or len(payload) != 20 + name_size:
        raise ValueError('别业转让名称长度无效')
    name = payload[12:12+name_size]
    if name[-1] != 0 or b'\0' in name[:-1]:
        raise ValueError('别业转让目标名称无效')
    try:
        target = name[:-1].decode('utf-8')
    except UnicodeDecodeError as error:
        raise ValueError('别业转让目标名称编码无效') from error
    price, = struct.unpack_from('>Q', payload, 12+name_size)
    return land, target, price


def decode_transfer_land(mid, actor, packet):
    payload = body(mid, actor, packet)
    if len(payload) != 8:
        raise ValueError('别业转让土地请求长度无效')
    return struct.unpack('>Q', payload)[0]


def auction_row(*, rid, owner, grand, sub, server, land, status, begin, end, price, bidder,
                transfer='', name='', description='', fengshui=0, weekly=0, self_highest=False, level=1, attention=False):
    payload = AUCTION_ROW.pack(rid, owner, grand, sub, server, land, status, begin, end, price, attention, bidder)
    return (payload + cs(transfer.encode()) + cs(name.encode()) + cs(description.encode())
            + struct.pack('>iiBi', fengshui, weekly, self_highest, level))


def browse_reply(total, page, rows):
    if len(rows) > PAGE_SIZE:
        raise ValueError('别业竞拍页超出原协议容量')
    return response(BROWSE_REPLY, struct.pack('>3i', total, page, len(rows)) + b''.join(rows))


def recommend(rows):
    if len(rows) > 10:
        raise ValueError('别业推荐超出原协议容量')
    return response(RECOMMEND, struct.pack('>i', len(rows)) + b''.join(rows))


def attention_reply(total, page, rows):
    if len(rows) > ATTENTION_PAGE_SIZE:
        raise ValueError('别业关注页超出原协议容量')
    return response(ATTENTION_REPLY, struct.pack('>3i', total, page, len(rows)) + b''.join(rows))


def plane_reply(purpose, rows, *, error=0, weekly=0, last_weekly=0):
    if len(rows) > 100:
        raise ValueError('别业分线土地超出原协议容量')
    return response(PLANE_REPLY, struct.pack('>iBi', error, purpose, len(rows))
                    + b''.join(rows) + struct.pack('>ii', weekly, last_weekly))


def bid_reply(rid, actor, error, row):
    return response(BID_REPLY, struct.pack('>QiQ', rid, error, actor) + row)


def detail_reply(purpose, error, row):
    return response(DETAIL_REPLY, struct.pack('>iB', error, purpose) + row)


def transfer_state_reply(biz, rows):
    if len(rows) > TRANSFER_PAGE_SIZE:
        raise ValueError('别业转让状态超出原协议容量')
    return response(TRANSFER_STATE_REPLY, struct.pack('>Bi', biz, len(rows)) + b''.join(rows))


def transfer_result(mid, land, error):
    return response(mid, struct.pack('>Qi', land, error))


def owned_row(*, rid, owner, level, fengshui, supplies, grand, sub, server, land, name, description, owned_at, weekly=0):
    return (OWNED_ROW.pack(rid, owner, level, fengshui, supplies, grand, sub, server, land)
            + cs(name.encode()) + cs(description.encode()) + struct.pack('>3i', owned_at, weekly, 0))


def owned_reply(actor, rows, *, error=0, collection_fengshui=0, collection_count=0):
    return response(OWNED_REPLY, struct.pack('>iQiii', error, actor, collection_fengshui, collection_count, len(rows))
                    + b''.join(rows))


def scene(server, grand, sub, rows):
    return response(SCENE, struct.pack('>4i', server, grand, sub, len(rows))
                    + b''.join(struct.pack('>QiQf', *row) for row in rows))


def edit_access(rows=()):
    if len(rows) > 11:
        raise ValueError('别业可编辑土地超过原协议11条容量')
    return response(EDIT_ACCESS, struct.pack('>i', len(rows))
                    + b''.join(struct.pack('>QQ6i', *row) for row in rows))


def building(land, owner, version, slot, surface_z, *, water=None):
    from housing_villa_water import FULL_BORDER, snapshot

    bitmap, pools, borders = snapshot(water)
    return response(BUILDING_SYNC, struct.pack('>QQiiii', land, owner, version, 260007, slot, 0)
                    + struct.pack('>i', len(bitmap))+bitmap+struct.pack('>H', len(pools))
                    + b''.join(struct.pack('>4H', *row) for row in pools)
                    + struct.pack('>fi', surface_z, len(borders))
                    + b''.join(FULL_BORDER.pack(*row) for row in borders))


def version_sync(land, version):
    return response(VERSION_SYNC, struct.pack('>iQi', 1, land, version))


def building_dig_sync(land, *, water=None):
    from housing_villa_water import FULL_BORDER, snapshot

    bitmap, pools, borders = snapshot(water)
    # 原iDirty非零会让客户端再发零土地/零版本的独立修复请求。
    return response(BUILDING_DIG_SYNC, struct.pack('>Qiii', land, 0, 0, len(bitmap))
                    +bitmap+struct.pack('>H', len(pools))
                    +b''.join(struct.pack('>4H', *row) for row in pools)
                    +struct.pack('>i', len(borders))+b''.join(FULL_BORDER.pack(*row) for row in borders))
