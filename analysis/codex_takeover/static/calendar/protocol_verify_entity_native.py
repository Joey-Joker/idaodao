"""仅解释保存的原 x64 codec；不加载游戏，不读取进程或角色存档。"""
from pathlib import Path
import struct
import sys

STATIC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STATIC / 'mall'), str(STATIC)]
from emulate_empty_actor import CPU, OUTPUT


def text(value):
    value = value.encode('ascii') + b'\0'
    return struct.pack('>I', len(value)) + value


def check_enter(data_type, union):
    rid = 0x0004000000000137  # 测试哨兵；不声称原实体 RID 分类为 4。
    owners = (0x0001000000000123, 0x0001000000000456)
    body = struct.pack('>iQ', 2430014, rid)
    body += text('clue') + text('title') + text('resource')
    body += struct.pack('>iiiiBfi', 40944, 292166, 259182, 20201, 3, 4.5, data_type)
    body += union + struct.pack('>4BiB', 0, 1, 0, 1, 2, len(owners))
    body += struct.pack('>2Q', *owners) + struct.pack('>QQB', 0x1234, 0x5678, 1)
    for full_mux in (False, True):
        wire = (struct.pack('>I', 0x821) if full_mux else b'') + body
        cpu = CPU(wire)
        assert cpu.run(0x3c3c6f0 if full_mux else 0x3954bf0) == (0, len(wire))
        base = OUTPUT + (4 if full_mux else 0)
        assert cpu.read(base, 4) == 2430014
        assert cpu.read(base + 4, 8) == rid
        assert cpu.bytes(base + 0xc, 5) == b'clue\0'
        assert cpu.bytes(base + 0x2c, 6) == b'title\0'
        assert cpu.bytes(base + 0x4c, 9) == b'resource\0'
        assert cpu.read(base + 0x5c, 4) == 40944
        assert cpu.bytes(base + 0x60, 13) == struct.pack('<iiiB', 292166, 259182, 20201, 3)
        assert cpu.bytes(base + 0x6d, 4) == struct.pack('<f', 4.5)
        assert cpu.read(base + 0x71, 4) == data_type
        assert cpu.bytes(base + 0xed, 4) == bytes((0, 1, 0, 1))
        assert cpu.read(base + 0xf1, 4) == 2
        assert cpu.read(base + 0xf5, 1) == 2
        assert cpu.read(base + 0xf6, 8) == owners[0]
        assert cpu.read(base + 0xfe, 8) == owners[1]
        assert cpu.read(base + 0x236, 8) == 0x1234
        assert cpu.read(base + 0x23e, 8) == 0x5678
        assert cpu.read(base + 0x246, 1) == 1
        if data_type == 5:
            assert cpu.read(base + 0x75, 4) == 991
            assert cpu.bytes(base + 0x79, 8) == b'trigger\0'
    print(f'PASS ENTER subtype {data_type}: direct + scene mux, all fields, bytes={len(body)}')


def main():
    check_enter(11, b'')
    check_enter(5, struct.pack('>i', 991) + text('trigger'))
    rid = 0x0004000000000137
    cpu = CPU(struct.pack('>IQ', 0x82b, rid))
    assert cpu.run(0x3c3c6f0) == (0, 12)
    assert cpu.read(OUTPUT + 4, 8) == rid
    assert any(call[0] == '0x3c32e85' and call[1] == '0x38e8430' for call in cpu.calls)
    print('PASS LEAVE 82B: scene mux, one u64 RID')


if __name__ == '__main__':
    main()
