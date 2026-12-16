"""原银两拍卖4990..49a9；字段由3c43b60/3c445d0和原字段打印器核对。"""
import struct

from build_create_role_probe import Reader
from native_items import item_wire
from skill_protocol import request_body, response

QUERY, SELL, BUY, CANCEL, OWN, HISTORY = range(0x4990, 0x4996)
QUERY_RSP, SELL_RSP, BUY_RSP, CANCEL_RSP, OWN_RSP, HISTORY_RSP = range(0x4996, 0x499c)
MULTI_HISTORY, MULTI_HISTORY_RSP = 0x49a2, 0x49a3
SELL_TIMES, SELL_TIMES_RSP = 0x49a4, 0x49a5
PRICE_LIMIT, PRICE_LIMIT_RSP = 0x49a6, 0x49a7
LOWEST, LOWEST_RSP = 0x49a8, 0x49a9
REQUESTS = {QUERY, SELL, BUY, CANCEL, OWN, HISTORY, MULTI_HISTORY, SELL_TIMES, PRICE_LIMIT, LOWEST}
REJECT = -1


class FamilyBusiness(ValueError):
    pass


def entry(reader):
    kind = reader.number('B')
    if kind == 0:
        reader.number('Q')


def query(reader):
    if reader.number('B') != 0:
        raise ValueError('此入口只接受物品查询')
    size = reader.number('I')
    if not 1 <= size <= 48:
        raise ValueError('拍卖搜索词过长')
    name = reader.take(size)
    if name[-1:] != b'\0' or b'\0' in name[:-1]:
        raise ValueError('拍卖搜索词无效')
    mask, ext, low, high, gender, identity, count = struct.unpack('>QQiiBIB', reader.take(30))
    if count > 3:
        raise ValueError('拍卖词缀数量无效')
    affixes = tuple(reader.number('I') for _ in range(count))
    business = reader.number('B')
    if business == 1:
        raise FamilyBusiness('帮派拍卖查询')
    if business != 0:
        raise ValueError('普通拍卖业务类型无效')
    actor = reader.number('Q')
    order, ascending, start, count, custom = struct.unpack('>BBiii', reader.take(14))
    if start < 0 or not 1 <= count <= 50 or order not in (0, 1, 2) or ascending not in (0, 1):
        raise ValueError('拍卖分页或排序无效')
    return dict(name=name[:-1].decode('utf8'), mask=mask, ext=ext, low=low, high=high, gender=gender,
                identity=identity, affixes=affixes, actor=actor, order=order, ascending=ascending,
                start=start, count=count, custom=custom)


def decode(mid, packet, actor):
    reader = Reader(request_body(mid, packet))
    if struct.unpack_from('>Q', packet, 16)[0] != actor:
        raise ValueError('拍卖请求角色不匹配')
    if mid == QUERY:
        result = query(reader)
        entry(reader)
    elif mid == SELL:
        if reader.number('B') != 0:
            raise ValueError('此入口只接受物品上架')
        result = dict(slot=reader.number('H'), count=reader.number('i'), price=reader.number('q'),
                      duration=reader.number('B'), anonymous=reader.number('B'))
        entry(reader)
    elif mid == BUY:
        result = dict(record=reader.number('Q'), count=reader.number('i'))
        entry(reader)
    elif mid == CANCEL:
        result = dict(record=reader.number('Q'))
        entry(reader)
    elif mid == OWN:
        reader.number('B')
        entry(reader)
        result = {}
    elif mid in (SELL_TIMES, PRICE_LIMIT, LOWEST):
        result = dict(value=reader.number('I' if mid == LOWEST else 'i'))
    elif mid in (HISTORY, MULTI_HISTORY):
        count = 1 if mid == HISTORY else reader.number('i')
        if not 0 <= count <= 100:
            raise ValueError('历史价格查询数量无效')
        result = dict(history=[])
        for _ in range(count):
            kind = reader.number('B')
            if kind != 0:
                raise ValueError('此入口只接受物品历史查询')
            tid, data, affixes = reader.number('I'), reader.number('I'), reader.number('B')
            if affixes > 3:
                raise ValueError('历史查询词缀数量无效')
            tags = reader.take(affixes*4)
            extra = reader.number('I')
            history_query = struct.pack('>BIIB', kind, tid, data, affixes) + tags + struct.pack('>I',extra)
            result['history'].append((tid, history_query, bool(data or affixes or extra)))
        if mid == HISTORY:
            entry(reader)
    else:
        raise ValueError('未知拍卖协议')
    reader.end()
    return result


def listing(lot, item):
    name = ('' if lot['anonymous'] else lot['name']).encode('utf8') + b'\0'
    return (b'\0' + item_wire(item) + struct.pack('>qiI', lot['price'], lot['count'], len(name))
            + name + struct.pack('>BQi', lot['anonymous'], lot['id'], 0))


def listing_packet(mid, rows=(), *, error=0, total=None, start=0):
    header = struct.pack('>iiii', error, len(rows) if total is None else total, start, len(rows)) if mid == QUERY_RSP else struct.pack('>ii', error, len(rows))
    return response(mid, header + b''.join(rows))


def result(mid, request, error=0):
    if mid == BUY:
        return response(BUY_RSP, struct.pack('>Qiii', request['record'], request['count'], error, 0))
    return response({SELL: SELL_RSP, CANCEL: CANCEL_RSP}[mid], struct.pack('>i', error))
