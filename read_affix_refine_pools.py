"""只读原AffixTable的附加属性候选及洗练权重，不修改或调用游戏。"""
from pathlib import Path
import argparse, hashlib, json, struct, types
import read_entry_buff_conditions as original

HERE = Path(__file__).resolve().parent


def capture(read, base, proof, exe_hash, request):
    def u64(address):
        return struct.unpack('<Q', read(address, 8))[0]
    slot = base + 0x6ee5058 - 0x400000
    world = u64(slot)
    table = u64(world+0x900)
    header = read(table+0x78, 24)
    begin, end, capacity = struct.unpack('<QQQ', header)
    if not 0x10000 <= begin <= end <= capacity or (end-begin) % 0x108 or end-begin > 1100000:
        raise ValueError('Original AffixTable vector bounds')
    raw = read(begin, end-begin)
    rows = []
    for offset in range(0, len(raw), 0x108):
        row = raw[offset:offset+0x108]
        fields = {}
        for name, at, kind in (('iEquipAdditionIDArray', 0xb0, 'i'), ('fEquipAdditionWeightArray', 0xc8, 'f'),
                                ('nResetWeightArray', 0xe0, 'i')):
            a, b, c = struct.unpack_from('<QQQ', row, at)
            if not 0 <= a <= b <= c or (b-a) % 4 or b-a > 4096 or (b>a and a<0x10000):
                raise ValueError('Original affix candidate vector bounds')
            value = read(a, b-a) if b>a else b''
            if b>a and read(a, b-a) != value:
                raise ValueError('Original affix candidate vector changed')
            fields[name] = list(struct.unpack('<'+kind*((b-a)//4), value))
        rows.append(dict(raw_hex=row.hex(), id=struct.unpack_from('<i', row)[0],
                         affix_id=struct.unpack_from('<i', row, 4)[0], level=struct.unpack_from('<i', row, 8)[0], **fields))
    if u64(slot) != world or u64(world+0x900) != table or read(table+0x78, 24) != header or read(begin, end-begin) != raw:
        raise ValueError('Original AffixTable changed')
    return dict(conditions=dict(capture_complete=True), stable=True, rows=rows,
                raw_sha256=hashlib.sha256(raw).hexdigest(),
                boundary='Original candidate configuration. Its relation to new ordinary affix cards must be verified by exact attribute IDs, not affix names or guessed group IDs.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    args = parser.parse_args()
    out = HERE/'static/affix'/(args.session+'_refine_pools.json')
    if out.exists():
        raise FileExistsError('Retained affix candidate capture already exists')
    paths = [Path(__file__), Path(original.__file__), HERE/'static/affix/random_refine_affixgen_registration_native_20261112.txt',
             HERE/'static/affix/affix_table_load_paths_native_1111.txt', HERE/'static/affix/affix_final_strides_native_1111.txt']
    namespace = dict(original.run.__globals__)
    namespace.update(load_request=lambda: dict(table='AffixTable', vector_offsets=[0xb0, 0xc8, 0xe0]),
                     capture=capture, source_hashes=lambda request: {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    result = types.FunctionType(original.run.__code__, namespace)(args.session)
    result['schema'] = 'owned-affix-candidate-pools-v1'
    with out.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
    print('read_only', result['read_only'], 'rows', len(result['rows']), 'bytes', result['bytes_read'])
