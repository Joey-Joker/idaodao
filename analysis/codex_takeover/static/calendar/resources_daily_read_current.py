"""只读 owned 客户端每日奖池缓存和当前原 Growth 配置，不调用原生函数。"""
from pathlib import Path
import hashlib
import json
import struct
import sys
import types

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import read_entry_buff_conditions as original


def capture(read, base, proof, exe_hash, request):
    def u64(address):
        return struct.unpack('<Q', read(address, 8))[0]

    for va, expected in ((0x2f906f9, '0f1181e5010000'), (0x2f9128c, '0f11811d020000')):
        if read(base + va - 0x400000, 7).hex() != expected:
            raise ValueError('原每日奖池缓存写入槽指令不匹配')
    player_slot = base + 0x67efa30 - 0x400000
    player = u64(player_slot)
    exp = read(player + 0x1c5, 32)
    pools = read(player + 0x1e5, 104)
    world = u64(base + 0x6ee5058 - 0x400000)
    table = u64(world + 0x428)
    vector = read(table + 0x20, 24)
    begin, end, cap = struct.unpack('<QQQ', vector)
    if not begin <= end <= cap or (end - begin) % 208 or end - begin > 208 * 256:
        raise ValueError('UnitAttrGrowth 原数组边界不匹配')
    raw = read(begin, end - begin)
    rows = []
    for offset in range(0, len(raw), 208):
        row = raw[offset:offset + 208]
        rows.append(dict(iLevel=struct.unpack_from('<i', row)[0],
            ullLevelUpExp=u64_bytes(row, 8),
            ullKillMonsterExpPoolMax=u64_bytes(row, 0x20),
            ullKillMonsterExpPoolSupply=u64_bytes(row, 0x88),
            iPaoZaoExpPoolMax=struct.unpack_from('<i', row, 0xbc)[0],
            iPaoZaoXiuWeiPoolMax=struct.unpack_from('<i', row, 0xc0)[0],
            iPaoZaoExpDaily=struct.unpack_from('<i', row, 0xc4)[0],
            iPaoZaoXiuWeiDaily=struct.unpack_from('<i', row, 0xc8)[0], raw_hex=row.hex()))
    if u64(player_slot) != player or read(player + 0x1c5, 32) != exp or read(player + 0x1e5, 104) != pools:
        raise ValueError('每日奖池缓存在读取期间改变')
    if read(table + 0x20, 24) != vector:
        raise ValueError('Growth 原数组在读取期间改变')
    return dict(conditions=dict(capture_complete=True), player_data_pointer=hex(player),
        xp=dict(zip(('level','current_exp','next_exp','extra_exp','extra_ratio'), struct.unpack('<iQQQi', exp))),
        exp_pool=list(struct.unpack_from('<6Q', pools)),
        xiuwei_pool=list(struct.unpack_from('<6Q', pools, 0x38)),
        raw_player_pools_hex=pools.hex(), growth_table_pointer=hex(table), growth_rows=rows,
        scope='当前PlayerData和Growth原表，不读取角色存档，不声明新角初始奖池策略')


def u64_bytes(raw, offset):
    return struct.unpack_from('<Q', raw, offset)[0]


if __name__ == '__main__':
    namespace = dict(original.run.__globals__)
    namespace.update(load_request=lambda: {}, capture=capture,
        source_hashes=lambda request: {Path(__file__).name: hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    result = types.FunctionType(original.run.__code__, namespace)(sys.argv[1])
    result['schema'] = 'owned-current-player-daily-pools-v1'
    output = HERE / 'resources_daily_current.json'
    with output.open('x', encoding='utf8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(output)
