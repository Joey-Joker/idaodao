"""以原生分发表和保存的解码器逐字段核对 D36/D3A，不读写运行进程。"""
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent), str(HERE.parent / 'mall')]
from calendar_daily_pool_protocol import build_exp_pool_sync, build_xiuwei_pool_sync
from emulate_empty_actor import CPU, OUTPUT
import current_listen_static as native


def main():
    for mid, builder in ((0xD36, build_exp_pool_sync), (0xD3A, build_xiuwei_pool_sync)):
        index = native.rd(0x3C35530 + mid - 0xC8C, 1)[0]
        case = 0x400000 + struct.unpack('<I', native.rd(0x3C353F8 + index * 4, 4))[0]
        call = next(i for i in native.MD.disasm(native.rd(case, 0x22), case) if i.mnemonic == 'call')
        assert call.operands[0].imm == 0x3A8EAD0
        for values in ((0, 0, 0, 0, 0, 0), (800000, 1, 2**32 + 3, 2**60 + 4, 2**64 - 1, 400000)):
            packet = builder(values)
            assert packet[:12] == struct.pack('>III', 60, mid, mid)
            cpu = CPU(packet[12:])
            assert cpu.run(0x3A8EAD0) == (0, 48)
            assert tuple(cpu.read(OUTPUT + 8 * i, 8) for i in range(6)) == values
    print('D36/D3A 原分发表、全部六字段和64位边界核对通过')


if __name__ == '__main__':
    main()
