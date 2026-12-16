"""验证默认押镖统计的原表达式、独立哈希 getter 和 1D6C decoder。"""
from pathlib import Path
import json
import struct
import sys

STATIC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STATIC.parent), str(STATIC / 'mall'), str(STATIC)]
import current_listen_static as native
from emulate_empty_actor import CPU, OUTPUT
from calendar_statistic_protocol import build_statistic_counter


def original_counter(identity):
    cpu = CPU(b'')
    manager, buckets = OUTPUT, OUTPUT + 0x1000
    first, second, sentinel = OUTPUT + 0x2000, OUTPUT + 0x2100, OUTPUT + 0x2200
    cpu.write(manager + 0x78, buckets, 8)
    cpu.write(manager + 0x80, 1, 4)
    cpu.write(buckets, first, 8)
    cpu.write(buckets + 8, sentinel, 8)
    for node, key, value, next_node in ((first, 4177, 7, second), (second, 4276, 21, 0)):
        cpu.write(node, key, 4)
        cpu.write(node + 8, value, 8)
        cpu.write(node + 0x10, next_node, 8)
    cpu.reg['rcx'], cpu.reg['rdx'] = manager, identity
    try:
        cpu.run(0x1f0ad90)
    except ValueError as error:
        # 通用 decoder 解释器没有 div；仅补此原 getter 的一条无符号除法。
        assert error.args[0] == ('unknown', '0x1f0adcf', 'div', 'r9', 0), error.args
        quotient, remainder = divmod((cpu.get('rdx') << 64) | cpu.get('rax'), cpu.get('r9'))
        cpu.put('rax', quotient)
        cpu.put('rdx', remainder)
        result, consumed = cpu.run(0x1f0add2)
    else:
        raise AssertionError('expected original hash division was not reached')
    assert consumed == 0
    return result


def main():
    rows = json.loads((STATIC / 'calendar/protocol_statistic_snapshot2.json').read_text(encoding='utf8'))['rows']
    for new, existing, parameter in ((4176, 4275, 0), (4177, 4276, 1), (4178, 4277, 2)):
        row = rows[str(new)]
        assert row['words'] == [new, 0, 0, 116, parameter, 0, 0, 0]
        assert bytes.fromhex(row['raw_hex'])[4:] == bytes.fromhex(rows[str(existing)]['raw_hex'])[4:]
    selector = native.rd(0x1f0e814 + 116, 1)[0]
    assert selector == 2
    assert 0x400000 + struct.unpack('<I', native.rd(0x1f0e65c + selector * 4, 4))[0] == 0x1f0d75b
    print('PASS three original expression aliases and type116 dispatch')
    assert {identity: original_counter(identity) for identity in (4176, 4177, 4178, 4276)} == {
        4176: 0, 4177: 7, 4178: 0, 4276: 21}
    print('PASS original 1F0AD90: 4177=7 and 4276=21 remain separate; missing4176/4178=0')
    for identity, value in ((4176, 0), (4177, 7), (4178, 0), (4276, 21)):
        packet = build_statistic_counter(identity, value)
        cpu = CPU(packet[12:])
        assert cpu.run(0x3bf5860) == (0, 12)
        assert [cpu.read(OUTPUT + index * 4, 4) for index in range(3)] == [identity, 0, value]
    print('PASS original 3BF5860: independent 1D6C IDs/absolute values for four counters')


if __name__ == '__main__':
    main()
