"""只解释保存原代码，核对835复用结构及锁定短路径，不操作游戏。"""
from pathlib import Path
import struct
import sys

STATIC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STATIC / 'mall'), str(STATIC)]
import emulate_empty_actor as emu
import current_listen_static as native


class StopAt(Exception):
    pass


def run_until(cpu, start, stop):
    original = emu.instruction
    def instruction(address):
        if address == stop:
            raise StopAt
        return original(address)
    emu.instruction = instruction
    try:
        try:
            cpu.run(start)
        except StopAt:
            return
        raise AssertionError('原短路径未到预期停止点')
    finally:
        emu.instruction = original


def state_packet(locked):
    # 三个空字符串仍各含一个原必需NUL；11是已证可解的测试union。
    body = struct.pack('>iQ', 2430014, 0x4000000000137)
    body += (struct.pack('>I', 1) + b'\0') * 3
    body += struct.pack('>iiiiBfi', 40944, 292166, 259182, 20201, 0, 0.0, 11)
    body += struct.pack('>4BiBQQQB', 0, 1, 0, locked, 2, 1,
                        0x1000000000123, 0, 0, 0)
    return struct.pack('>I', 0x835) + body


def main():
    for locked in (0, 1):
        wire = state_packet(locked)
        cpu = emu.CPU(wire)
        assert cpu.run(0x3c3c6f0) == (0, len(wire))
        assert ('0x3c32cf8', '0x3954bf0') in [tuple(x[:2]) for x in cpu.calls]
        base = emu.OUTPUT + 4
        assert cpu.read(base + 4, 8) == 0x4000000000137
        assert cpu.read(base + 0xf0, 1) == locked
        assert cpu.read(base + 0xf1, 4) == 2
        assert cpu.read(base + 0xf5, 1) == 1
        assert cpu.read(base + 0xf6, 8) == 0x1000000000123
    print('PASS 835 scene mux: original3954BF0, chLocked/F0, posType/F1, owner fields')

    for locked, previous, changes in ((1, 0, True), (0, 1, True), (1, 1, False), (0, 0, False), (2, 0, False)):
        cpu = emu.CPU(b'')
        entity, packet = emu.OUTPUT + 0x10000, emu.OUTPUT + 0x20000
        cpu.reg.update(rbx=entity, rsi=packet, r8=0)
        cpu.write(entity + 0xe80, 1, 1)
        cpu.write(entity + 0xc18, previous, 1)
        cpu.write(packet + 0xf4, locked, 1)  # 消费器包含4字节mid。
        cpu.write(packet + 0xf9, 1, 1)
        cpu.write(packet + 0xfa, 0x1000000000123, 8)
        run_until(cpu, 0x1d1a719, 0x1d1a762 if changes else 0x1d1a776)
        if changes:
            assert cpu.get('edx') == locked
            assert cpu.get('r8') == (0x1000000000123 if locked else 0)
    assert native.rd(0x1d1a76b, 11) == bytes.fromhex('b201488bcbff9050030000')
    print('PASS original835 lock transitions: both real changes subsequently invoke virtual350(dl=1)')

    cpu = emu.CPU(b'')
    entity, cfg = emu.OUTPUT + 0x10000, emu.OUTPUT + 0x20000
    cpu.reg.update(rcx=entity, rdx=1, r8=0x1000000000123)
    cpu.write(entity + 0xe68, cfg, 8)
    cpu.write(entity + 0xc14, 2430014, 4)
    cpu.write(cfg, 2430014, 4)
    cpu.write(cfg + 0x1d8, 0, 1)
    cpu.write(entity + 0xc18, 0, 1)
    cpu.write(entity + 0xc20, 0, 8)
    cpu.run(0x19e96c0)
    assert cpu.read(entity + 0xc18, 1) == 0
    assert cpu.read(entity + 0xc20, 8) == 0
    print('PASS original virtual308: CanDisappearFALSE bypasses lock/owner mutation')


if __name__ == '__main__':
    main()
