"""只读有归属游戏的原词缀洗练表，不调用游戏或修改角色。"""
from pathlib import Path
import argparse, hashlib, json, struct, types
import read_entry_buff_conditions as original

HERE = Path(__file__).resolve().parent
TABLES = {'ResetAffixItemTable': (0x9b0, 0x30, (8,)),
          'ResetAffixLevelTable': (0x9a8, 0x80, (8, 0x20, 0x38, 0x58))}


def capture(read, base, proof, exe_hash, request):
    def u64(address):
        return struct.unpack('<Q', read(address, 8))[0]
    world_slot = base + 0x6ee5058 - 0x400000
    world = u64(world_slot)
    tables = {}
    for name, (offset, stride, vectors) in TABLES.items():
        table = u64(world + offset)
        header = read(table + 0x20, 24)
        begin, end, capacity = struct.unpack('<QQQ', header)
        if not 0x10000 <= begin <= end <= capacity or (end-begin) % stride or end-begin > 100000:
            raise ValueError('Original refine table vector bounds: ' + name)
        raw = read(begin, end-begin)
        rows = []
        for index in range((end-begin)//stride):
            row = raw[index*stride:(index+1)*stride]
            nested = {}
            for field in vectors:
                a, b, c = struct.unpack_from('<QQQ', row, field)
                if not 0 <= a <= b <= c or (b-a) % 4 or b-a > 4096 or (b>a and a<0x10000):
                    raise ValueError('Original refine nested integer vector bounds')
                value = read(a, b-a) if b>a else b''
                if b>a and read(a, b-a) != value:
                    raise ValueError('Original refine integer vector changed')
                nested[hex(field)] = list(struct.unpack('<'+'i'*((b-a)//4), value))
            rows.append(dict(raw_hex=row.hex(), integer_vectors=nested))
        if u64(world+offset) != table or read(table+0x20, 24) != header or read(begin, end-begin) != raw:
            raise ValueError('Original refine table changed: ' + name)
        tables[name] = dict(world_offset=hex(offset), vector_offset='0x20', stride=stride,
                            count=len(rows), raw_sha256=hashlib.sha256(raw).hexdigest(), rows=rows)
    if u64(world_slot) != world:
        raise ValueError('Original table world changed')
    return dict(conditions=dict(capture_complete=True), stable=True, tables=tables,
                boundary='Original static configuration only. Historical native layout; server draw and client response behavior require separate verification.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    args = parser.parse_args()
    out = HERE/'static/affix'/(args.session+'_refine_tables.json')
    if out.exists():
        raise FileExistsError('Retained refine capture already exists')
    paths = [Path(__file__), Path(original.__file__), HERE/'static/affix/random_refine_table_layout_native_20261112.txt',
             HERE/'static/affix/random_refine_registration_native_20261112.txt']
    namespace = dict(original.run.__globals__)
    namespace.update(load_request=lambda: dict(tables=list(TABLES)), capture=capture,
                     source_hashes=lambda request: {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    result = types.FunctionType(original.run.__code__, namespace)(args.session)
    result['schema'] = 'owned-affix-refine-tables-v1'
    with out.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print('read_only', result['read_only'], 'rows', {k: v['count'] for k, v in result['tables'].items()}, 'bytes', result['bytes_read'])
