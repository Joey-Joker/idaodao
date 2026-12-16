"""用保存的原生D35解码指令核对完整字段与64位阅历，不读写游戏或存档。"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
from calendar_experience_protocol import build_sync
from emulate_empty_actor import CPU, OUTPUT

def main():
    for values in ((150, 600000, 1521000000, 0, 0),
                   (200, 2**60 + 123, 2**61 + 456, 2**62 + 789, -123)):
        packet = build_sync(*values)
        assert packet[:12].hex() == '0000002c00000d3500000d35'
        cpu = CPU(packet[12:])
        assert cpu.run(0x3a8e7d0) == (0, 32)
        decoded = [cpu.read(OUTPUT, 4), cpu.read(OUTPUT + 4, 8), cpu.read(OUTPUT + 12, 8),
                   cpu.read(OUTPUT + 20, 8), cpu.read(OUTPUT + 28, 4)]
        assert decoded == [*values[:-1], values[-1] & 0xffffffff], (decoded, values)
    print('D35原生解码核对通过：150级600000阅历、全部5字段、64位大值和有符号比例')

if __name__ == '__main__':
    main()
