"""伙伴原生消息；字段与容量证据见 static/companions/partner_wire_*。"""
import math
import struct

from build_create_role_probe import Reader
from skill_protocol import request_body, response

LIST_REQ, LIST_RSP = 0x7f27, 0x7f28
UNLOCK_REQ, UNLOCK_RSP = 0x7f29, 0x7f2a
TRAINING_REQ, TRAINING_RSP = 0x7f2b, 0x7f2c
BREAK_REQ, BREAK_RSP = 0x7f2d, 0x7f2e
WEAR_REQ, WEAR_RSP = 0x7f2f, 0x7f30
FORGE_REQ, FORGE_RSP = 0x7f31, 0x7f32
RESOLVE_EQUIP_REQ, RESOLVE_EQUIP_RSP = 0x7f33, 0x7f34
EQUIP_LIST_REQ, EQUIP_LIST_RSP = 0x7f35, 0x7f36
DISPATCH_INFO_REQ, DISPATCH_INFO_RSP = 0x7f37, 0x7f38
DISPATCH_REQ, DISPATCH_RSP = 0x7f39, 0x7f3a
DISPATCH_REWARD_REQ, DISPATCH_REWARD_RSP = 0x7f3b, 0x7f3c
GIFT_REQ, GIFT_RSP = 0x7f3d, 0x7f3e
RESOLVE_FRAG_REQ, RESOLVE_FRAG_RSP = 0x7f40, 0x7f41
EXTRACT_REQ, EXTRACT_RSP = 0x7f4a, 0x7f4b
ADVANCED_REQ, ADVANCED_RSP = 0x7f48, 0x7f49
FORMATION_REQ, FORMATION_RSP = 0x7f43, 0x7f44
INFIGHT_REQ, INFIGHT_RSP = 0x7f46, 0x7f47


def _count(rows, maximum, label):
    if len(rows) > maximum:
        raise ValueError('伙伴' + label + '超过原生容量')
    return struct.pack('>i', len(rows))


def _attributes(rows, maximum):
    body = bytearray(_count(rows, maximum, '属性列表'))
    for kind, value, rating_value in rows:
        if not math.isfinite(value) or not math.isfinite(rating_value):
            raise ValueError('伙伴属性必须为有限数值')
        body.extend(struct.pack('>iff', kind, value, rating_value))
    return bytes(body)


def partner_record(record):
    # 3ab5e70：首五个 i32、两个 byte；两组变长属性后固定四个装备 ID。
    body = struct.pack('>iiiiiBBi', record['id'], record['level'], record['exp'],
                       record['meridian_level'], record['acupoint_idx'],
                       record['unlocked'], record['attrib_updated'], record['zhanli'])
    body += _attributes(record['prime_attrs'], 8)
    body += _attributes(record['second_attrs'], 169)
    if len(record['equip']) != 4:
        raise ValueError('伙伴必须包含四个装备位置')
    body += struct.pack('>4iiiQ Bii', *record['equip'], record['friendly'],
                        record['last_dispatch'], record['npc_rid'], record['advanced'],
                        record['advanced_quality'], record['expedition_zhanli'])
    return body


def equipment_record(record):
    # 3ab70d0：旧式属性走3ab6bb0，新式词缀走3928150/3927c70。
    kind = int('accessories' in record)
    body = struct.pack('>iiiB', record['tid'], record['id'], record['partner_id'], kind)
    if kind:
        body += _count(record['accessories'], 8, '词缀列表')
        for row in record['accessories']:
            primes, common = row['prime_values'], row['common_attrs']
            if len(primes) > 8 or len(common) > 10:
                raise ValueError('伙伴词缀属性超过原生容量')
            if not all(math.isfinite(value) for value in [*primes, *(v for _, v in common)]):
                raise ValueError('伙伴词缀属性必须为有限数值')
            body += struct.pack('>ih', row['tid'], len(primes))
            body += struct.pack('>' + 'f' * len(primes), *primes)
            body += struct.pack('>h', len(common))
            body += b''.join(struct.pack('>hf', attr, value) for attr, value in common)
            body += struct.pack('>B', row['play_type'])
    else:
        body += _attributes(record['prime_attrs'], 10)
        body += _attributes(record['second_attrs'], 10)
    return body + struct.pack('>Bhi', record['bound'], record['sell_times'], record['trade_limit'])


def forge_guarantees(rows):
    return _count(rows, 5, '装备保底列表') + b''.join(struct.pack('>iii', *row) for row in rows)


def formation_record(formation):
    # 3ab7d20：iFight 与固定六项 assist，不是变长八阵位列表。
    if len(formation) != 7:
        raise ValueError('伙伴阵容必须包含出战位和六个助战位')
    return struct.pack('>7i', *formation)


def list_info(info):
    body = bytearray(_count(info['partners'], 64, '列表'))
    for record in info['partners']:
        body.extend(partner_record(record))
    body.extend(_count(info['equipment'], 100, '装备列表'))
    for record in info['equipment']:
        body.extend(equipment_record(record))
    body.extend(struct.pack('>i', info['equipment_cur_id']))
    body.extend(formation_record(info['formation']))
    body.extend(struct.pack('>i', info['infight']))
    body.extend(_count(info['dispatches'], 50, '派遣列表'))
    body.extend(_count(info['dispatch_complete'], 7, '派遣模块'))
    for row in info['dispatches']:
        if len(row['boss_reward']) != 6:
            raise ValueError('伙伴派遣必须包含六项首领奖励状态')
        body.extend(struct.pack('>10i', row['id'], row['partner_id'], row['end_time'],
                                row['count'], *row['boss_reward']))
    for count in info['dispatch_complete']:
        body.extend(struct.pack('>i', count))
    body.extend(struct.pack('>ii', info['dispatch_refresh_time'], info['sea_war_score']))
    body.extend(forge_guarantees(info['forge_guarantees']))
    return bytes(body)


def build_list(info):
    return response(LIST_RSP, list_info(info))


def build_unlock(result, record):
    return response(UNLOCK_RSP, struct.pack('>i', result) + partner_record(record))


def build_training(result, record):
    return response(TRAINING_RSP, struct.pack('>i', result) + partner_record(record))


def build_formation(result, formation, infight):
    return response(FORMATION_RSP, struct.pack('>i', result) + formation_record(formation)
                    + struct.pack('>i', infight))


def build_infight(result, infight):
    return response(INFIGHT_RSP, struct.pack('>ii', result, infight))


def build_break(result, records=()):
    return response(BREAK_RSP, struct.pack('>i', result) + _count(records, 64, '突破')
                    + b''.join(partner_record(row) for row in records))


def build_gift(result, record):
    return response(GIFT_RSP, struct.pack('>iii', result, record['id'], record['friendly'])
                    + partner_record(record))


def build_wear(result, record, sub_id=0):
    return response(WEAR_RSP, struct.pack('>i', result) + partner_record(record) + struct.pack('>i', sub_id))


def build_forge(result, records=(), guarantees=()):
    return response(FORGE_RSP, struct.pack('>i', result) + _count(records, 20, '锻造')
                    + b''.join(equipment_record(row) for row in records) + forge_guarantees(guarantees))


def build_equipment(result, records, current_id=0):
    return response(EQUIP_LIST_RSP, struct.pack('>i', result) + _count(records, 100, '装备')
                    + b''.join(equipment_record(row) for row in records) + struct.pack('>i', current_id))


def build_resolve_equipment(result, ids=()):
    return response(RESOLVE_EQUIP_RSP, struct.pack('>i', result) + _count(ids, 100, '分解')
                    + b''.join(struct.pack('>i', value) for value in ids))


def build_dispatch_info(rows, remaining):
    return response(DISPATCH_INFO_RSP, _count(rows, 50, '派遣')
                    + b''.join(struct.pack('>4i', *row) for row in rows)
                    + _count(remaining, 7, '派遣模块')
                    + b''.join(struct.pack('>i', value) for value in remaining))


def build_dispatch(result, partner_id, dispatch_id, end_time=0, dispatch_time=0):
    return response(DISPATCH_RSP, struct.pack('>5i', result, partner_id, dispatch_id, end_time, dispatch_time))


def build_dispatch_reward(result, partner_id):
    return response(DISPATCH_REWARD_RSP, struct.pack('>ii', result, partner_id))


def build_advanced(result, partner_id):
    return response(ADVANCED_RSP, struct.pack('>ii', partner_id, result))


def build_resolve_fragments(result, count=0, ids=()):
    return response(RESOLVE_FRAG_RSP, struct.pack('>ii', result, count)
                    + _count(ids, 64, '碎片分解') + b''.join(struct.pack('>i', tid) for tid in ids))


def build_extract(result, ids=()):
    return response(EXTRACT_RSP, struct.pack('>i', result) + _count(ids, 10, '装备提取')
                    + b''.join(struct.pack('>i', eid) for eid in ids))


def decode_request(mid, inner, actor):
    body = request_body(mid, inner)
    if struct.unpack_from('>Q', inner, 16)[0] != actor:
        raise ValueError('伙伴请求角色不符')
    reader = Reader(body)
    if mid == LIST_REQ:
        command = dict(reserved=reader.number('B'))
    elif mid in (UNLOCK_REQ, INFIGHT_REQ, ADVANCED_REQ):
        command = dict(partner_id=reader.number('i'))
    elif mid in (EQUIP_LIST_REQ, DISPATCH_INFO_REQ):
        command = dict(reserved=reader.number('i'))
    elif mid == BREAK_REQ:
        command = dict(partner_id=reader.number('i'), common=reader.number('B'))
    elif mid == WEAR_REQ:
        command = dict(partner_id=reader.number('i'), slot=reader.number('i'), equipment_id=reader.number('i'))
    elif mid == FORGE_REQ:
        command = dict(kind=reader.number('B'), recipe=reader.number('i'), times=reader.number('i'), unbound=reader.number('B'))
    elif mid == RESOLVE_FRAG_REQ:
        count = reader.number('i')
        if not 1 <= count <= 64:
            raise ValueError('伙伴碎片分解种类无效')
        ids = [reader.number('i') for _ in range(count)]
        command = dict(fragments=list(zip(ids, [reader.number('i') for _ in range(count)])))
    elif mid in (RESOLVE_EQUIP_REQ, EXTRACT_REQ):
        count = reader.number('i')
        if not 1 <= count <= (10 if mid == EXTRACT_REQ else 100):
            raise ValueError('伙伴分解数量无效')
        command = dict(ids=[reader.number('i') for _ in range(count)])
    elif mid == DISPATCH_REQ:
        command = dict(partner_id=reader.number('i'), dispatch_id=reader.number('i'), points=reader.number('B'))
    elif mid == DISPATCH_REWARD_REQ:
        command = dict(partner_id=reader.number('i'), dispatch_id=reader.number('i'))
    elif mid == GIFT_REQ:
        partner_id, count = reader.number('i'), reader.number('i')
        if not 1 <= count <= 100:
            raise ValueError('伙伴礼物数量无效')
        command = dict(partner_id=partner_id, gifts=[(reader.number('i'), reader.number('i')) for _ in range(count)])
    elif mid == TRAINING_REQ:
        partner_id, level_increment, count = (reader.number('i') for _ in range(3))
        if not 0 <= count <= 5:
            raise ValueError('伙伴训练材料数量超出原生容量')
        chips = [(reader.number('i'), reader.number('i')) for _ in range(count)]
        command = dict(partner_id=partner_id, level_increment=level_increment, chips=chips)
    elif mid == FORMATION_REQ:
        command = dict(formation=[reader.number('i') for _ in range(7)])
    else:
        raise ValueError('未知伙伴请求')
    reader.end()
    return command
