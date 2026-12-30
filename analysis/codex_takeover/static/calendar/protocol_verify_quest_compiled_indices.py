"""解释原 NPC 目标初始化/进度消费短路径，区分原 arg 与子 counter ordinal。"""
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
        raise AssertionError('original path did not reach expected stop')
    finally:
        emu.instruction = original


def npc_counter_construction(source_arg, ordinal):
    cpu = emu.CPU(b'')
    quest_image, runtime = emu.OUTPUT + 0x10000, emu.OUTPUT + 0x20000
    cpu.reg.update(rbp=emu.STACK + 0x50000, r13=quest_image, r12=runtime, r15=ordinal, rdx=9)
    cpu.write(cpu.reg['rsp'] + 0x50, source_arg, 4)
    cpu.write(cpu.reg['rsp'] + 0x54, 9, 4)
    cpu.write(cpu.reg['rsp'] + 0x58, 31120140, 4)
    cpu.write(cpu.reg['rsp'] + 0x5c, 0, 4)
    for index, value in enumerate((7, 9, 13, 17, 101, 103, 107, 109)):
        cpu.write(quest_image + 0x12 + index * 4, value, 4)
    selector = native.rd(0x2456190 + 9 - 1, 1)[0]
    target = 0x400000 + struct.unpack('<I', native.rd(0x24560a4 + selector * 4, 4))[0]
    assert target == 0x245416f
    run_until(cpu, target, 0x2456055)
    assert cpu.get('rcx') == runtime
    assert cpu.get('edx') == ordinal
    assert cpu.get('r8d') == (7, 9)[ordinal]
    assert cpu.get('r9d') == 1


def counter_update(index):
    cpu = emu.CPU(b'')
    runtime, vector = emu.OUTPUT, emu.OUTPUT + 0x1000
    targets = (emu.OUTPUT + 0x2000, emu.OUTPUT + 0x2100)
    cpu.write(runtime + 0x40, vector, 8)
    cpu.write(runtime + 0x48, vector + 16, 8)
    for ordinal, pointer in enumerate(targets):
        cpu.write(vector + ordinal * 8, pointer, 8)
        cpu.write(pointer, 0, 4)
        cpu.write(pointer + 4, 1, 4)
        cpu.write(pointer + 0x14, 9, 4)
    cpu.reg.update(rbp=emu.STACK + 0x50000, rsi=runtime, r15=index, r12=1)
    run_until(cpu, 0x2443868, 0x24438e8)
    expected = (1, 0) if index == 0 else (0, 1) if index == 1 else (0, 0)
    assert tuple(cpu.read(pointer, 4) for pointer in targets) == expected


def main():
    for source_arg, ordinal in ((4, 0), (1, 0), (2, 1)):
        npc_counter_construction(source_arg, ordinal)
    print('PASS original NPC goal9 branch: source args4/1/2 use child counter ordinals0/0/1')
    for index in (0, 1, 4):
        counter_update(index)
    print('PASS original 24437A0 short path: index0/1 update local target; index4 does not update two-target child')
    assert native.rd(0x85291c, 6) == bytes.fromhex('8b4924894824')
    print('PASS original chain copy8528B0: load source+24/store destination+24 unchanged')


if __name__ == '__main__':
    main()
