"""只读当前owned客户端周目标/奖励配置，不调用原生函数，不读写角色存档。"""
from pathlib import Path
import hashlib
import json
import struct
import sys
import time
import types

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import read_entry_buff_conditions as original

MAX_BYTES = 128 * 1024 * 1024
MAX_SECONDS = 40

class BoundedRead:
    def __init__(self, raw_read):
        self.raw_read = raw_read
        self.started = self.last_read_at = time.monotonic()
        self.bytes_read = self.calls = 0

    def __call__(self, address, size):
        if not (0x10000 <= address < 0x800000000000 and 0 <= size <= MAX_BYTES and
                address + size < 0x800000000000 and self.bytes_read + size <= MAX_BYTES):
            raise ValueError('周目标只读地址/128MiB边界')
        result = []
        for offset in range(0, size, 4096):
            if time.monotonic() - self.started > MAX_SECONDS:
                raise ValueError('周目标只读40秒边界')
            amount = min(4096, size - offset)
            result.append(self.raw_read(address + offset, amount))
            self.bytes_read += amount
            self.calls += 1
            self.last_read_at = time.monotonic()
        return b''.join(result)

def source_hashes(request):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
            (Path(__file__), HERE / 'resources_catalog.json', Path(original.__file__))}

def capture(read, base, proof, exe_hash, request):
    def u64(address):
        return struct.unpack('<Q', read(address, 8))[0]

    def vector(raw, offset, width=4, limit=65536):
        begin, end, cap = struct.unpack_from('<QQQ', raw, offset)
        if end < begin or cap < end or (end - begin) % width or end - begin > limit:
            raise ValueError('原资源数组边界')
        return begin, end, cap

    def ints(raw, offset):
        begin, end, _ = vector(raw, offset)
        return list(struct.unpack('<' + str((end - begin)//4) + 'i', read(begin, end - begin))) if end > begin else []

    def text(raw, offset):
        raw = raw[offset:offset+16]
        size = struct.unpack_from('<I', raw, 8)[0] if raw[15] & 128 else 15 - raw[15]
        if not 0 <= size <= 65536:
            raise ValueError('原QString边界')
        return (read(struct.unpack_from('<Q', raw)[0], size) if raw[15] & 128 else raw[:size]).decode('utf8')

    def cstring(address):
        data = b''
        for offset in range(0, 256, 16):
            data += read(address + offset, 16)
            if b'\0' in data:
                return data.split(b'\0', 1)[0].decode('ascii')
        raise ValueError('原元数据字段名称边界')

    guards = ((0x1caab47, '488983a01b0000'), (0x1caabcb, '488983b81b0000'),
              (0x1caac48, '488983d01b0000'))
    for va, expected in guards:
        if read(base + va - 0x400000, 7).hex() != expected:
            raise ValueError('原Medal表槽指令已改变')
    world_slot = base + 0x6ee5058 - 0x400000
    world = u64(world_slot)
    stable = []
    layouts = {}

    def rows(slot, maximum, fields=None, stride=None):
        pointer = u64(world + slot)
        if fields is None:
            vtable = u64(pointer)
            getter = u64(vtable)
            code = read(getter, 13)
            if code[:8].hex() != '48894c2408488d05' or code[12] != 0xc3:
                raise ValueError(('原只读getMeta代码不匹配', hex(slot), code.hex()))
            meta = getter + 12 + struct.unpack_from('<i', code, 8)[0]
            raw = read(meta, 0x80)
            begin, end, _ = vector(raw, 0x58, 8, 128 * 8)
            members = []
            for field_at in range(begin, end, 8):
                field = read(u64(field_at), 0x80)
                name = cstring(struct.unpack_from('<Q', field, 0x20)[0])
                members.append((name, field))
            members = [(name, field) for name, field in members if name in ('m_Items', 'mItems', 'm_Info')]
            if len(members) != 1:
                raise ValueError(('原表数组字段必须唯一', hex(slot), [n for n, f in members]))
            _, field = members[0]
            vector_offset = struct.unpack_from('<H', field, 0x28)[0]
            row_meta = struct.unpack_from('<Q', field, 0x58)[0]
            raw = read(row_meta, 0x80)
            begin, end, _ = vector(raw, 0x50, 8, 256 * 8)
            fields = []
            for field_at in range(begin, end, 8):
                field = read(u64(field_at), 0x80)
                fields.append((cstring(struct.unpack_from('<Q', field, 0x20)[0]), *struct.unpack_from('<HH', field, 0x28)))
            stride = (max(off + size for name, off, size in fields) + 7)//8*8
            layouts[hex(slot)] = dict(vector_offset=vector_offset, stride=stride, fields=fields)
        else:
            vector_offset = 0x78
        head = read(pointer + vector_offset, 24)
        begin, end, _ = vector(head, 0, stride, maximum * stride)
        stable.append((slot, pointer, vector_offset, head))
        result = []
        for start in range(begin, end, stride * 64):
            batch = read(start, min(stride * 64, end - start))
            for offset in range(0, len(batch), stride):
                result.append(batch[offset:offset+stride])
        return result, fields

    def decode_config(slot):
        raw_rows, fields = rows(slot, 10000)
        decoded = []
        for raw in raw_rows:
            row = {'raw_hex': raw.hex()}
            for label, offset, size in fields:
                if size == 4:
                    value = struct.unpack_from('<i', raw, offset)[0]
                elif size == 1:
                    value = bool(raw[offset])
                elif size == 16:
                    value = text(raw, offset)
                elif size == 24:
                    value = ints(raw, offset)
                else:
                    raise ValueError(('原Medal字段类型尚未支持', label, size))
                row[label] = value
            decoded.append(row)
        return decoded

    config = {name: decode_config(slot) for name, slot in
              (('goals', 0x1ba0), ('level_rewards', 0x1bb8), ('base', 0x1bd0))}
    catalog = json.loads((HERE / 'resources_catalog.json').read_text(encoding='utf8'))
    wanted = {int(r['iCommonReward']) for r in catalog['weekly_goals'] if int(r.get('isCommonReward', '0'))}
    wanted.update(int(r['CommonRewardid']) for r in catalog['weekly_level_rewards'])
    vecs = {'item_ids':0x10, 'item_counts':0x28, 'item_bind':0x40, 'money_types':0x58, 'money_counts':0x70,
            'title_ids':0x90, 'achievement_ids':0xa8, 'force_ids':0xc0, 'force_points':0xd8, 'score_types':0xf0, 'score_counts':0x108}
    scalars = {'friendly_value':4, 'friendly_op_type':8, 'friendly_op_id':12, 'xiuwei':0x88, 'tongxin_exp':0x120, 'mentor_points':0x124}
    rewards = {}
    for raw in rows(0xfd8, 100000, fields=(), stride=0x140)[0]:
        key = struct.unpack_from('<i', raw)[0]
        if key in wanted:
            rewards[str(key)] = dict(id=key, **{k: ints(raw, off) for k, off in vecs.items()},
                **{k: struct.unpack_from('<i', raw, off)[0] for k, off in scalars.items()}, need_notify=raw[0x138], raw_hex=raw.hex())
    item_ids = {tid for row in rewards.values() for tid in row['item_ids']}
    policies = {}
    for slot, kind in ((0x230, 'normal'), (0x298, 'equipment')):
        for raw in rows(slot, 100000, fields=(), stride=0x6e8)[0]:
            key = struct.unpack_from('<i', raw)[0]
            if key not in item_ids:
                continue
            policy = dict(id=key, kind=kind, binding=struct.unpack_from('<i', raw, 0x98)[0])
            for label, offset in (('expire_type', 0x1bc), ('expire_duration', 0x1c0), ('expire_type2', 0x1ec), ('expire_duration2', 0x1f0), ('ext_param_type', 0xf8), ('type_param', 0xfc)):
                policy[label] = struct.unpack_from('<i', raw, offset)[0]
            for label, offset in (('expire_cron_bytes', 0x1c8), ('expire_cron2_bytes', 0x1f8)):
                begin, end, _ = vector(raw, offset, 1)
                policy[label] = end - begin
            policies[str(key)] = policy
    if u64(world_slot) != world:
        raise ValueError('原世界配置对象已改变')
    for slot, pointer, offset, head in stable:
        if u64(world + slot) != pointer or read(pointer + offset, 24) != head:
            raise ValueError('原周目标资源读取期间已改变')
    return dict(conditions=dict(capture_complete=True), layouts=layouts, config=config,
        requested_rewards=sorted(wanted), rewards=rewards, missing_rewards=sorted(wanted - set(map(int, rewards))),
        item_policies=policies, missing_items=sorted(item_ids - set(map(int, policies))))

if __name__ == '__main__':
    token = sys.argv[1]
    namespace = dict(original.run.__globals__)
    namespace.update(load_request=lambda: {}, capture=capture, source_hashes=source_hashes,
                     BoundedRead=BoundedRead, MAX_BYTES=MAX_BYTES, MAX_SECONDS=MAX_SECONDS)
    result = types.FunctionType(original.run.__code__, namespace)(token)
    result['schema'] = 'owned-calendar-weekly-config-rewards-v1'
    output = HERE / 'resources_weekly_snapshot.json'
    with output.open('x', encoding='utf8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(output)
