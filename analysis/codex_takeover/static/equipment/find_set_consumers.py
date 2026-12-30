from pathlib import Path
import sys,re,struct,io,contextlib,json
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));import current_listen_static as s
out=[];pat=re.compile(rb'[\x48\x4c][\x8b\x8d][\x80-\xbf]\xa8\x02\x00\x00')
rip=re.compile(rb'[\x48\x4c]\x8b[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
for reg in s.MAP['regions']:
 d=s.DUMP[reg['off']:reg['off']+reg['size']]
 for m in pat.finditer(d):
  p=m.start();world=False
  for r in rip.finditer(d,max(0,p-90),p):
   at=r.start()
   if reg['va']+at+7+struct.unpack_from('<i',d,at+3)[0]==0x6ee5058:world=True
  if not world:continue
  va=reg['va']+p;o=io.StringIO()
  with contextlib.redirect_stdout(o):s.dis(va,170)
  out.append({'address':hex(va),'disassembly':o.getvalue()})
(HERE/'set_world_consumers.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print('candidates',len(out));print('\n'.join(r['address']+'\n'+'\n'.join(r['disassembly'].splitlines()[2:9]) for r in out))
