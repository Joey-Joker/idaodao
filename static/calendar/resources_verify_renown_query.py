"""原Renown mux的48AA请求确实只消费一个字节，不是49B余额查询。"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'mall'))
from emulate_empty_actor import CPU, OUTPUT, STREAM

for value in (0, 1, 2, 255):
    cpu = CPU(bytes([value]))
    cpu.reg['rdx'] = 0x48aa
    cpu.reg['r8'] = STREAM
    assert cpu.run(0x3c47cc0) == (0, 1)
    assert cpu.read(OUTPUT, 1) == value
print('48AA原mux decoder：4例均恰好消费1B。原sender实际发送02。')
