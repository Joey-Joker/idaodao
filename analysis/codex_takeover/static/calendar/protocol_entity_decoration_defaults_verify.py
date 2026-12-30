"""用保存原代码解释默认字符串与装饰不可采集短路径，不访问游戏。"""
from pathlib import Path
import sys

STATIC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STATIC / 'mall'), str(STATIC), str(Path(__file__).resolve().parent)]
import emulate_empty_actor as emu
from protocol_quest_event_verify import run_until


def setup(collectable):
    cpu = emu.CPU(b'')
    entity, cfg = emu.OUTPUT + 0x10000, emu.OUTPUT + 0x20000
    cpu.write(entity, 0x55b11f0, 8)
    cpu.write(entity + 0xe68, cfg, 8)
    cpu.write(entity + 0xc14, 30502139, 4)
    cpu.write(entity + 0xe3c, 11, 4)
    cpu.write(cfg, 30502139, 4)
    cpu.write(cfg + 0x9c, collectable, 1)
    cpu.write(cfg + 0x1bf, 0x0f, 1)
    return cpu, entity, cfg


def main():
    for offset in (0x140, 0x1b0):
        cpu = emu.CPU(b'')
        metadata, row = emu.OUTPUT + 0x10000, emu.OUTPUT + 0x20000
        cpu.reg['rbx'] = metadata
        run_until(cpu, 0x70d195, 0x70d1cb)
        assert cpu.read(metadata + 0x78, 8) == 0
        assert cpu.read(metadata + 0x80, 8) == 0x0f00000000000000
        cpu.write(metadata, 0x535e268, 8)
        cpu.write(metadata + 0x28, offset, 2)
        cpu.write(row + offset, int.from_bytes(b'old\0', 'little'), 4)
        cpu.write(row + offset + 0xf, 12, 1)
        cpu.reg.update(rcx=metadata, rdx=row)
        cpu.run(0x70ea00)
        assert cpu.read(row + offset, 1) == 0
        assert cpu.read(row + offset + 0xf, 1) == 15
    print('PASS original string metadata ctor/default copy: +140/+1B0 defaults empty')

    for collectable in (0, 1):
        cpu, entity, cfg = setup(collectable)
        cpu.write(entity + 0xe38, 1 - collectable, 1)
        cpu.reg['rcx'] = entity
        cpu.run(0x19e9170)
        assert cpu.read(entity + 0xe38, 1) == collectable
        assert cpu.get('eax') == collectable
        assert not any(call[1] == '0x2666f70' for call in cpu.calls)
    print('PASS original collectability: empty visible-condition skips Lua, returns actual +9C flag')

    cpu, entity, cfg = setup(0)
    cpu.reg['rcx'] = entity
    run_until(cpu, 0x22e2400, 0x22e2be5)
    print('PASS original interaction entry: CollectableFALSE exits before collection condition/action')

    cpu = emu.CPU(b'')
    cpu.write(cpu.reg['rsp'] + 0x5f, 15, 1)
    cpu.reg['rsi'] = 15  # 原22E249B已经写入的小字符串容量常量。
    run_until(cpu, 0x22e24c7, 0x22e250e)
    assert cpu.get('r8d') == 0
    # 外部memcmp实现不在解释器支持范围；零字节比较的结果明确为0。
    cpu.reg['rax'] = 0
    run_until(cpu, 0x22e2513, 0x22e26c6)
    print('PASS empty collection-condition: original zero-length compare arguments and skip branch')

    cpu, entity, cfg = setup(0)
    cpu.reg.update(rax=cfg, rbx=entity + 0x20)
    run_until(cpu, 0x19e8f64, 0x19e8f9b)
    print('PASS original visible-condition restore: empty joins same branch as Lua true')

    for display in (0, 1, 2):
        cpu = emu.CPU(b'')
        cfg = emu.OUTPUT + 0x20000
        cpu.reg['rax'] = cfg
        cpu.write(cfg + 0x1c, display, 4)
        run_until(cpu, 0x1d0d7a4, 0x1d0d9c7 if display == 2 else 0x1d0d7ae)
    print('PASS original name display gate: ALWAYS_HIDE2 bypasses name-panel creation')


if __name__ == '__main__':
    main()
