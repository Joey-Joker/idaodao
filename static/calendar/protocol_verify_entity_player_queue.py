"""原正常玩家F队列与BD7收尾短路径；不使用PetNPC时序代替玩家。"""
from pathlib import Path
import struct
import sys

STATIC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STATIC / 'mall'), str(STATIC)]
import emulate_empty_actor as emu
import current_listen_static as native
from protocol_verify_entity_state835 import run_until


class WorldCPU(emu.CPU):
    # 唯一原全局指针以测试world代替，其余原代码/常量保持保存内容。
    def read(self, address, size):
        if address == 0x6ee5058 and size == 8:
            return emu.OUTPUT + 0x50000
        return super().read(address, size)


def main():
    actor, entity, packet = [emu.OUTPUT + n for n in (0x10000, 0x20000, 0x30000)]
    cpu = emu.CPU(b'')
    cpu.reg.update(rsi=actor + 0x20)
    cpu.write(actor + 0x3b0c, 1, 1)
    run_until(cpu, 0x1a6e806, 0x1a73300)
    assert cpu.get('rcx') == actor
    assert native.rd(0x1a71e03, 9) == bytes.fromhex('66c7830c3b00000100')
    assert native.rd(0x582e698, 4) == struct.pack('<f', 0.5)
    cpu = emu.CPU(b'')
    cpu.reg.update(rbp=emu.STACK + 0x50000)
    run_until(cpu, 0x1a7386a, 0x1a73881)
    assert cpu.get('edx') == 0xbce and cpu.get('r9d') == 0xac
    assert cpu.get('r8') == cpu.get('rsp') + 0x40
    cpu = emu.CPU(b'')
    cpu.reg.update(rsi=actor, rdi=entity, rbp=cpu.get('rsp') + 0x100)
    cpu.write(actor + 0x20, 0x54af540, 8)
    cpu.write(actor + 0x508, 0x1000000000123, 8)
    cpu.write(entity + 0x20, 0x55b1560, 8)
    cpu.write(entity + 0x508, 0x4000000000137, 8)
    run_until(cpu, 0x1a7371c, 0x1a73749)
    body = cpu.get('rsp') + 0x40
    assert cpu.read(body, 4) == 1
    assert cpu.read(body + 4, 8) == 0x4000000000137
    assert cpu.read(body + 0xa4, 8) == 0x1000000000123
    print('PASS normalManPlayer F flag -> tick flush1A73300 -> originalBCE sender; throttle constant0.5s')
    print('PASS originalBCE body assembly: count1, actualEntityRID, tail ownManPlayerRID (not zero)')

    for code, destination in ((0, 0x1d1a8a7), (-55017, 0x1d1abc9), (-1, 0x1d1abc9), (17, 0x1d1abc9)):
        cpu = emu.CPU(b'')
        cpu.reg.update(r15=packet, rsi=0)
        cpu.write(packet + 0x14, code, 4)
        run_until(cpu, 0x1d1a89d, destination)
    for code, panel_type, destination in ((-55017, 0, 0x1d1abe6),
                                          (-55017, 3, 0x1d1abeb),
                                          (-1, 0, 0x1d1abeb),
                                          (17, 0, 0x1d1abeb)):
        cpu = emu.CPU(b'')
        cfg = emu.OUTPUT + 0x40000
        cpu.reg.update(rcx=entity, r15=packet, rsi=0)
        cpu.write(entity + 0xc14, 2430014, 4)
        cpu.write(entity + 0xe68, cfg, 8)
        cpu.write(cfg, 2430014, 4)
        cpu.write(cfg + 0x204, panel_type, 4)
        cpu.write(packet + 0x14, code, 4)
        run_until(cpu, 0x1d1abc9, destination)
        if destination == 0x1d1abe6:
            assert cpu.get('ecx') == (-55017 & 0xffffffff)
    print('PASS BD7 nonzero branch: only-55017 and OpenPanelType!=3 calls error UI; other sentinels prove branching only')

    for code, packet_actor, pending, cleared in (
            (0, 123, 456, True), (-55017, 123, 456, True),
            (-1, 123, 456, True), (0, 124, 456, False),
            (-55017, 123, 789, False)):
        cpu = WorldCPU(b'')
        world = emu.OUTPUT + 0x50000
        cpu.reg.update(rax=actor, r15=packet, rsi=0)
        cpu.write(world + 0x130, actor, 8)
        cpu.write(actor + 0x20, 0x54af540, 8)
        cpu.write(actor + 0x508, 123, 8)
        cpu.write(actor + 0xe48, 0, 8)
        cpu.write(actor + 0x3af0, pending, 8)
        cpu.write(packet + 4, 456, 8)
        cpu.write(packet + 0xc, packet_actor, 8)
        cpu.write(packet + 0x14, code, 4)
        run_until(cpu, 0x1d1abfc, 0x1d1ad40)
        assert cpu.read(actor + 0x3af0, 8) == (0xffffffffffffffff if cleared else pending)
    print('PASS originalBD7 common tail: matched local actor+pending Entity clears3AF0 for zero/nonzero, mismatch preserves')


if __name__ == '__main__':
    main()
