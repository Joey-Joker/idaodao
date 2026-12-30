"""隔离QA：将当前原dispatcher的实测动作转换为既有别业请求。"""
import struct

from housing_placement_protocol import (
    VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE, EntityCreate, MOVE_ROW, MERGE_ROW, pack_create_entity,
)


def request_body(proof, land, version):
    kind = proof['action_kind']
    primary = [row for row in proof['actions'] if row['kind'] == kind]
    if not primary or any(row['kind'] not in (kind, 4) for row in proof['actions']):
        raise ValueError('原动作含非预期类型或没有主动作')
    body = struct.pack('>ii', 100+proof['step'], len(primary))
    for row in primary:
        raw = bytes.fromhex(row['bytes'])
        rid, = struct.unpack_from('<Q', raw)
        if rid != int(row['rid']) or struct.unpack_from('<i', raw, 0x78)[0] != kind:
            raise ValueError('原动作原始字节与摘要不一致')
        if kind == 2:
            body += struct.pack('>Q', rid)
            continue
        entity = EntityCreate(rid, struct.unpack_from('<i', raw, 0x10)[0],
            struct.unpack_from('<Q', raw, 0x28)[0], struct.unpack_from('<3f', raw, 0x34),
            struct.unpack_from('<4f', raw, 0x44), raw[0x68] | raw[0x69] << 1, 10, 0, 0, 0, bytes(4))
        if kind == 0:
            body += pack_create_entity(entity)
        else:
            body += MOVE_ROW.pack(rid, *entity.position, *entity.rotation, entity.parent,
                entity.mask, entity.scale, entity.attach_index, entity.mirror, entity.color)
    if kind == 0:
        body += b''.join(struct.pack('>BHBH', 2, row['template'], 0, 1) for row in primary)
    changed = [row for row in proof['actions'] if row['changed'] and row['kind'] != 2]
    body += struct.pack('>i', len(changed))
    for row in changed:
        body += MERGE_ROW.pack(int(row['rid']), row['merged'], *row['relative_quaternion'])
    if kind == 0:
        body += bytes(2)
    body += struct.pack('>BQi', 1, land, version)
    return {0: VILLA_CREATE, 1: VILLA_MOVE, 2: VILLA_RECYCLE}[kind], body
