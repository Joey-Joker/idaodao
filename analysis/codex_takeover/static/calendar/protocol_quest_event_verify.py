"""解释保存原代码的短路径；不执行客户端、不读取游戏或角色。"""
from pathlib import Path
import sys

STATIC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STATIC / 'mall'), str(STATIC)]
import emulate_empty_actor as emu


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
        raise AssertionError('保存原代码未到预期停止点')
    finally:
        emu.instruction = original


class AllocatorCPU(emu.CPU):
    def read(self, address, size):
        if address == 0x67ed1b0 and size == 8:
            return emu.OUTPUT + 0x50000
        return super().read(address, size)


def main():
    for ret in (0, -1, -105):
        cpu = emu.CPU(b'')
        packet = emu.OUTPUT + 0x10000
        cpu.reg.update(rdi=packet)
        cpu.write(packet + 4, ret & 0xffffffff, 4)
        run_until(cpu, 0x1d6ca7f, 0x1d6ca89 if ret == 0 else 0x1d6cf62)
    print('PASS original1B6D: ret0 selects accept success, nonzero bypasses it')

    for ret in (0, -1):
        cpu = emu.CPU(b'')
        packet, runtime = emu.OUTPUT + 0x10000, emu.OUTPUT + 0x20000
        cpu.reg.update(r14=packet, r13=runtime)
        cpu.write(packet + 8, ret & 0xffffffff, 4)
        cpu.write(runtime + 0x24, 4, 4)
        run_until(cpu, 0x1d6ad68, 0x1d6ad73 if ret == 0 else 0x1d6b15b)
        if ret:
            run_until(cpu, 0x1d6b15b, 0x1d6b25b)
        assert cpu.read(runtime + 0x24, 4) == 4
    print('PASS original1B81: committed runtime still enters ret0 success; nonzero state4 returns')

    cpu = AllocatorCPU(b'')
    manager, allocator, vtable = (emu.OUTPUT + n for n in (0x10000, 0x50000, 0x51000))
    cpu.write(allocator, vtable, 8)
    # 模拟已释放节点的allocator入口，只用保存原ret，不模拟任何业务逻辑。
    cpu.write(vtable + 0x18, 0x71f2f4, 8)
    cpu.reg.update(rsi=manager)
    for index, offset in enumerate((0x20f0, 0x2108)):
        root = manager + offset
        node = emu.OUTPUT + 0x30000 + index * 0x40
        cpu.write(root, node, 8)
        cpu.write(root + 8, node, 8)
        cpu.write(root + 0x10, 1, 4)
        cpu.write(node, root, 8)
        cpu.write(node + 8, root, 8)
    run_until(cpu, 0x2448375, 0x244838d)
    for offset in (0x20f0, 0x2108):
        root = manager + offset
        assert cpu.read(root, 8) == root
        assert cpu.read(root + 8, 8) == root
        assert cpu.read(root + 0x10, 4) == 0
    print('PASS original6C3 cleanup: both pendingcommit and pendingaccept lists cleared')


if __name__ == '__main__':
    main()
