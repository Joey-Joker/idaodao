"""仅分析留存的原客户端指令，定位飞行方向与时长字段。"""
from pathlib import Path
import contextlib,struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as n

for kind in range(2,61):
 index=n.rd(0x371ad44+kind-2,1)[0]
 target=n.IB+struct.unpack('<I',n.rd(0x371ad20+4*index,4))[0]
 if target in(0x371a808,0x371a820,0x371a83b,0x371a856):print('duration event',kind,hex(target))
for kind in(2,3,4,5):
 index=n.rd(0x2cc5180+kind-1,1)[0]
 target=n.IB+struct.unpack('<I',n.rd(0x2cc50f0+4*index,4))[0]
 print('consumer',kind,hex(target))
for va,size in [(0x3718c10,0x700)]:
 for i in n.MD.disasm(n.rd(va,size),va):
  if '0x74]'in i.op_str or '0xa4]'in i.op_str or '0xa8]'in i.op_str:print(hex(i.address),i.mnemonic,i.op_str)
out=Path(__file__).resolve().parents[1]/'protocol/zhenwu_projectile_destination_20261107.txt'
with out.open('w',encoding='utf8')as stream,contextlib.redirect_stdout(stream):
 print('Historical saved executable instructions; no live execution or patch.')
 for va,size in((0x2693ec0,0x2c0),(0x29fe160,0xb0),(0x29fe574,0x2a0),(0x1b29e30,0x850),(0x1b28c00,0x2c0),(0x2cc39ca,0x100),(0x371a820,0x16),(0x3719633,0x1a),(0x4a56f01,0x1c0)):
  n.dis(va,size)
print(out)
