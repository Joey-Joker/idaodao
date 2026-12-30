"""只读owned客户端原统计表达式映射；不调用函数或修改进程/存档。"""
from pathlib import Path
import hashlib
import json
import struct
import sys
import types

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import read_entry_buff_conditions as original
from resources_read_weekly_rewards import BoundedRead, MAX_BYTES, MAX_SECONDS


def source_hashes(request):
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in
            (Path(__file__), Path(original.__file__), HERE / 'resources_catalog.json')}


def capture(read, base, proof, exe_hash, request):
    def u64(address):
        return struct.unpack('<Q', read(address, 8))[0]
    guards = ((0x1fa8a40, '48895c2408488974241889542410574883ec20'),
              (0x3010850, '488b1d51f27d03'),
              (0x3010879, '418b1407'))
    for va, expected in guards:
        if read(base + va - 0x400000, len(expected)//2).hex() != expected:
            raise ValueError('原统计表达式读取指令不匹配')
    slot = base + 0x6ee5058 - 0x400000
    world = u64(slot)
    table = u64(world + 0x7b8)
    sentinel = table + 0xb8
    root = u64(sentinel + 0x10)
    catalog = json.loads((HERE / 'resources_catalog.json').read_text(encoding='utf8'))
    wanted = {int(value) for row in catalog['weekly_goals'] for value in row['iRelatedStt'].split(';')}
    wanted.update((4281, 4282, 4278, 7093, 7500))
    rows = {}
    stable = []
    for key in sorted(wanted):
        node = root
        seen = set()
        while node:
            if node in seen or len(seen) >= 64:
                raise ValueError('原统计表达式树边界')
            seen.add(node)
            raw = read(node, 0x30)
            node_key = struct.unpack_from('<i', raw, 0x20)[0]
            if key == node_key:
                pointer = struct.unpack_from('<Q', raw, 0x28)[0]
                value = read(pointer, 0x20)
                rows[str(key)] = dict(node=hex(node), pointer=hex(pointer), raw_hex=value.hex(),
                                      words=list(struct.unpack('<8i', value)),
                                      type=struct.unpack_from('<i', value, 0xc)[0],
                                      parameters=list(struct.unpack_from('<4i', value, 0x10)))
                stable.append((node, raw, pointer, value))
                break
            # 原7f5260比较node_key<wanted；1fa8a83真分支读node+0。
            node = struct.unpack_from('<Q', raw, 0 if key > node_key else 8)[0]
    if u64(slot) != world or u64(world + 0x7b8) != table or u64(sentinel + 0x10) != root:
        raise ValueError('原统计表达式表读取期间改变')
    for node, raw, pointer, value in stable:
        if read(node, 0x30) != raw or read(pointer, 0x20) != value:
            raise ValueError('原统计表达式行读取期间改变')
    return dict(conditions=dict(capture_complete=True), source_table=hex(table), tree_root=hex(root),
                requested=sorted(wanted), rows=rows, missing=sorted(wanted-set(map(int, rows))))


if __name__ == '__main__':
    namespace = dict(original.run.__globals__)
    namespace.update(load_request=lambda: {}, capture=capture, source_hashes=source_hashes,
                     BoundedRead=BoundedRead, MAX_BYTES=MAX_BYTES, MAX_SECONDS=MAX_SECONDS)
    result = types.FunctionType(original.run.__code__, namespace)(sys.argv[1])
    result['schema'] = 'owned-calendar-original-statistic-expressions-v1'
    output = HERE / 'protocol_statistic_snapshot2.json'
    with output.open('x', encoding='utf8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(output)
