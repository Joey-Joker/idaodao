"""只读原生返场积分类型10的里程碑及其客户端奖励定义。"""
from pathlib import Path
import hashlib
import json
import struct
import sys
import types

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import read_entry_buff_conditions as original
from read_fitting_lottery_shop_resources import BoundedRead, MAX_BYTES, MAX_SECONDS


def capture(read, base, proof, exe_hash, request):
    def u64(p):
        return struct.unpack('<Q', read(p, 8))[0]

    def vector(raw, offset):
        start, end, cap = struct.unpack_from('<QQQ', raw, offset)
        if end < start or cap < end or (end-start) % 4 or end-start > 4096:
            raise ValueError('奖励整数数组边界错误')
        return list(struct.unpack('<' + str((end-start)//4) + 'i', read(start, end-start))) if end > start else []

    world = u64(base + 0x6ee5058 - 0x400000)
    snapshots = []

    def rows(offset, stride, cap):
        table = u64(world + offset)
        head = read(table + 0x78, 24)
        begin, end, capacity = struct.unpack('<QQQ', head)
        if end < begin or capacity < end or (end-begin) % stride or end-begin > cap*stride:
            raise ValueError('奖励资源表边界错误')
        snapshots.append((offset, table, head))
        for start in range(begin, end, stride*64):
            batch = read(start, min(stride*64, end-start))
            for pos in range(0, len(batch), stride):
                yield batch[pos:pos+stride]

    score = [raw for raw in rows(0x1f08, 0x88, 256) if struct.unpack_from('<i', raw, 4)[0] == 10]
    if len(score) != 1:
        raise ValueError('返场积分类型必须唯一')
    raw = score[0]
    cfg = dict(id=struct.unpack_from('<i', raw)[0], score_type=10, stages=vector(raw, 8),
        counts=vector(raw, 0x20), reward_ids=vector(raw, 0x38), raw=raw.hex())
    rewards = {}
    for raw in rows(0xfd8, 0x140, 100000):
        key = struct.unpack_from('<i', raw)[0]
        if key not in cfg['reward_ids']:
            continue
        rewards[str(key)] = dict(id=key, item_ids=vector(raw, 0x10), counts=vector(raw, 0x28),
            bound=vector(raw, 0x40), other_types=vector(raw, 0x58), other_counts=vector(raw, 0x70), raw=raw.hex())
    if set(map(int, rewards)) != set(cfg['reward_ids']):
        raise ValueError('返场累计奖励定义缺失')
    for offset, table, head in snapshots:
        if u64(world+offset) != table or read(table+0x78, 24) != head:
            raise ValueError('奖励资源在读取时变化')
    return dict(conditions=dict(capture_complete=True), score=cfg, rewards=rewards)


namespace = dict(original.run.__globals__)
namespace.update(load_request=lambda: {}, capture=capture, BoundedRead=BoundedRead,
    MAX_BYTES=MAX_BYTES, MAX_SECONDS=MAX_SECONDS,
    source_hashes=lambda request: {'reader': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
result = types.FunctionType(original.run.__code__, namespace)(sys.argv[1])
result['schema'] = 'owned-fashion-encore-milestones-v1'
(HERE / 'reward_catalog.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
print('原生返场累计次数', result['score']['counts'], '奖励', len(result['rewards']))
