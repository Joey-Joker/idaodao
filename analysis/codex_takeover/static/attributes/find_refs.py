from pathlib import Path
import sys,re,struct,contextlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
targets={int(x,0) for x in sys.argv[1:]}
with Path(__file__).with_name('reflection_refs.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
 for r in m.MAP['regions']:
  raw=m.DUMP[r['off']:r['off']+r['size']]
  for match in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',raw):
   p=match.start()
   if p+7>len(raw):continue
   va=r['va']+p;target=va+7+struct.unpack_from('<i',raw,p+3)[0]
   if target in targets:m.dis(va-32,112)
