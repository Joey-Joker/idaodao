from pathlib import Path
import sys,re,struct
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as s
targets={int(a,0) for a in sys.argv[1:]}
for r in s.MAP['regions']:
 d=s.DUMP[r['off']:r['off']+r['size']]
 for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]|\xe8|\xe9',d):
  p=m.start();n=5 if d[p] in (0xe8,0xe9) else 7;off=1 if n==5 else 3
  if p+n>len(d):continue
  va=r['va']+p;t=va+n+struct.unpack_from('<i',d,p+off)[0]
  if t in targets:print('target',hex(t),'xref',hex(va));s.dis(va-24,85)
