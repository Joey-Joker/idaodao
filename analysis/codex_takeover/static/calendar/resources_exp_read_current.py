"""只读当前owned客户端D35阅历缓存；不调用函数、不读写存档。"""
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
    if read(base + 0x2f902ac - 0x400000, 7).hex() != '0f1181c5010000':
        raise ValueError('原角色阅历缓存写入槽指令不匹配')
    slot = base + 0x67efa30 - 0x400000
    pointer = struct.unpack('<Q', read(slot, 8))[0]
    raw = read(pointer + 0x1c5, 32)
    level, current, following, extra, ratio = struct.unpack('<iQQQi', raw)
    if struct.unpack('<Q', read(slot, 8))[0] != pointer or read(pointer + 0x1c5, 32) != raw:
        raise ValueError('角色阅历缓存在读取期间改变')
    return dict(conditions=dict(capture_complete=True), player_data_pointer=hex(pointer), raw_hex=raw.hex(),
                experience=dict(level=level, current_exp=current, next_exp=following, extra_exp=extra, extra_ratio=ratio),
                scope='当前玩家PlayerData阅历缓存，不据此断言持久化角色编号')

if __name__ == '__main__':
    namespace = dict(original.run.__globals__)
    namespace.update(load_request=lambda: {}, capture=capture,
        source_hashes=lambda request: {Path(__file__).name: hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    result = types.FunctionType(original.run.__code__, namespace)(sys.argv[1])
    result['schema'] = 'owned-current-player-experience-cache-v1'
    output = HERE / 'resources_exp_current.json'
    with output.open('x', encoding='utf8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(output)
