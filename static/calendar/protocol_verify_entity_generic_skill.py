"""原通用技能codec和玩家施法条短路径；不声称900202服务端流程已恢复。"""
from pathlib import Path
import struct
import sys

STATIC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STATIC / 'mall'), str(STATIC)]
import emulate_empty_actor as emu
import current_listen_static as native
from protocol_verify_entity_state835 import run_until


def mux(mid, wire):
    cpu = emu.CPU(wire)
    cpu.reg.update(rdx=mid, r8=emu.STREAM)
    assert cpu.run(0x3bf2080) == (0, len(wire))
    return cpu


def main():
    actor, entity, flow = 0x1000000000123, 0x4000000000137, 77
    # 纯wire哨兵：此处900202并不意味着该技能原资源已找到。
    wire = struct.pack('>IQQBQHHB', 900202, actor, 0, 1, entity, flow, 2, 1)
    wire += bytes([2]) + struct.pack('>iII', 3000, 0, 0)
    cpu = mux(0x15f, wire)
    assert cpu.read(emu.OUTPUT, 4) == 900202
    assert cpu.read(emu.OUTPUT + 4, 8) == actor
    assert cpu.read(emu.OUTPUT + 0x14, 1) == 1
    assert cpu.read(emu.OUTPUT + 0x15, 8) == entity
    assert cpu.read(emu.OUTPUT + 0x215, 2) == flow
    assert cpu.read(emu.OUTPUT + 0x217, 2) == 2
    assert cpu.read(emu.OUTPUT + 0x219, 1) == 1
    assert cpu.read(emu.OUTPUT + 0x21a, 1) == 2
    assert cpu.read(emu.OUTPUT + 0x21b, 4) == 3000
    index = native.rd(0x371ad44, 1)[0]  # event2 -> discriminator table index0
    assert 0x400000 + int.from_bytes(native.rd(0x371ad20 + index * 4, 4), 'little') == 0x371a808
    print('PASS original15F mux/decoder: player caster, Entity RID target, CHANT2, event2 duration3000')

    context, all_targets, targets = (emu.OUTPUT + 0x40000, emu.OUTPUT + 0x41000,
                                     emu.OUTPUT + 0x42000)
    for offset, buffer in ((0, all_targets), (0x28, targets)):
        cpu.write(context + offset, buffer, 8)
        cpu.write(context + offset + 8, buffer, 8)
        cpu.write(context + offset + 16, buffer + 64, 8)
    cpu.reg.update(rcx=emu.OUTPUT, rdx=context + 0x28, r8=context,
                   rsp=emu.STACK + 0x80000)
    cpu.write(cpu.reg['rsp'], 0, 8)
    cpu.run(0x3718a10)
    assert cpu.read(targets, 8) == entity
    assert cpu.read(context + 0x30, 8) == targets + 8
    assert cpu.read(all_targets, 8) == entity
    print('PASS original3718A10: Entity RID retained in descriptor target vector without actor filtering')

    cpu = mux(0x17c, b'\0')
    assert cpu.read(emu.OUTPUT, 1) == 0
    wire = struct.pack('>IQBIH', 900202, actor, 5, 1234, flow)
    cpu = mux(0x17e, wire)
    assert cpu.read(emu.OUTPUT, 4) == 900202
    assert cpu.read(emu.OUTPUT + 4, 8) == actor
    assert cpu.read(emu.OUTPUT + 0xc, 1) == 5
    assert cpu.read(emu.OUTPUT + 0xd, 4) == 1234
    assert cpu.read(emu.OUTPUT + 0x11, 2) == flow
    print('PASS original17C one-byte cancel +17E skill/caster/type/CD/flow fields')

    # 原ManPlayer吟唱UI写入短路径：给已建立context，核时长和身份绑定。
    cpu = emu.CPU(b'')
    context, ui = emu.OUTPUT + 0x10000, emu.OUTPUT + 0x20000
    cpu.reg.update(r15=context, r14=ui, rbx=emu.OUTPUT + 0x30000)
    cpu.write(context + 0x88, 900202, 4)
    cpu.write(context + 0x90, flow, 2)
    cpu.write(context + 0xa4, int.from_bytes(struct.pack('<f', 3.0), 'little'), 4)
    run_until(cpu, 0x1a7c11e, 0x1a7c178)
    assert cpu.read(ui + 0x128, 4) == 900202
    assert cpu.read(ui + 0x130, 8) == flow
    assert cpu.bytes(ui + 0x110, 4) == struct.pack('<f', 3.0)
    assert cpu.read(ui + 0x124, 4) == 1
    assert int.from_bytes(native.rd(0x54af540 + 0x38, 8), 'little') == 0x1a7bec0
    assert int.from_bytes(native.rd(0x54af540 + 0x80, 8), 'little') == 0x1a7d780
    print('PASS originalManPlayer chant UI: duration3.0, skill900202, flow77 binding')

    for bit, phase, thunk, slot, callback in (
            (1, 2, 0xf66598, 0x38, 0x1a7bec0),
            (9, 0x80, 0x2cd5910, 0x60, 0x1a7c390),
            (10, 0x100, 0x2cd5900, 0x68, 0x1a7c530)):
        destination = 0x400000 + int.from_bytes(native.rd(0x371acf4 + bit * 4, 4), 'little')
        cpu = emu.CPU(b'')
        context, actor, vector, node = [emu.OUTPUT + value for value in (0x10000, 0x20000, 0x30000, 0x40000)]
        cpu.reg.update(rdi=context)
        run_until(cpu, destination, 0x371a787)
        assert cpu.read(context + 0x78, 4) == phase
        cpu.write(actor, 0x54af540, 8)
        cpu.write(vector, actor, 8)
        cpu.write(node + 8, thunk, 8)
        cpu.reg.update(rbp=emu.STACK + 0x50000, rbx=node, rsi=vector,
                       rsp=emu.STACK + 0x80000)
        cpu.write(cpu.reg['rsp'], 0, 8)
        cpu.write(cpu.reg['rbp'] + 0x6f, context, 8)
        run_until(cpu, 0x2cc80ce, callback)
        assert cpu.get('rcx') == actor and cpu.get('rdx') == context
        assert int.from_bytes(native.rd(0x54af540 + slot, 8), 'little') == callback
    print('PASS original15F phase masks and dispatch thunks: CHANT/INTERRUPT/FINISH reach ManPlayer callbacks')


if __name__ == '__main__':
    main()
