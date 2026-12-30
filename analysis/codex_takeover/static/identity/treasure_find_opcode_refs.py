from pathlib import Path
import sys,struct,re,contextlib
H=Path(__file__).resolve().parent;sys.path.insert(0,str(H.parent));import current_listen_static as s
with (H/'treasure_opcode_refs_native.txt').open('w',encoding='utf8')as o,contextlib.redirect_stdout(o):
 for mid in [0x47e1,0x47e2,0x47e3,0x47e4,0x47e5,0x47e6,0x47e7,0x47fc,0x4807,0x4808]:
  for reg in s.MAP['regions']:
   b=s.DUMP[reg['off']:reg['off']+reg['size']]
   for m in re.finditer(re.escape(struct.pack('<I',mid)),b):
    a=reg['va']+m.start();print('MID',hex(mid),hex(a));s.dis(a-0x18,0x65)
print(H/'treasure_opcode_refs_native.txt')
