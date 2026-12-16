from pathlib import Path
import sys,re,struct,contextlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as n
out=Path(__file__).parent/'protocol_refs.txt'
with out.open('w',encoding='utf-8') as stream,contextlib.redirect_stdout(stream):
 for mid in (0x433a,0x433b,0x433e,0x433f,0x4340,0x4341,0x4348,0x4349):
  for region in n.MAP['regions']:
   code=n.DUMP[region['off']:region['off']+region['size']]
   for match in re.finditer(re.escape(struct.pack('<I',mid)),code):
    offset=match.start();va=region['va']+offset
    print('IMMEDIATE',hex(mid),hex(va))
    n.dis(va-0x20,0x70)
print(out)
