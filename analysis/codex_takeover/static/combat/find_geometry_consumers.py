from pathlib import Path
import sys,re,bisect,struct,io,contextlib,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as s
s.PE.parse_data_directories([3])
entries=s.PE.DIRECTORY_ENTRY_EXCEPTION;starts=[s.IB+e.struct.BeginAddress for e in entries]
found={}
for r in s.MAP['regions']:
 d=s.DUMP[r['off']:r['off']+r['size']]
 for m in re.finditer(rb'\xf3\x0f[\x10\x58\x59\x5c\x5e][\x80-\xbf]\xdc\x00\x00\x00',d):
  p=m.start();va=r['va']+p;i=bisect.bisect_right(starts,va)-1
  if i<0:continue
  start=starts[i];end=s.IB+entries[i].struct.EndAddress
  if end-start>30000:continue
  raw=s.rd(start,end-start)
  if b'\xd0\x00\x00\x00' not in raw:continue
  o=io.StringIO()
  with contextlib.redirect_stdout(o):s.dis(start,min(end-start,5000))
  found[start]={'start':hex(start),'end':hex(end),'disassembly':o.getvalue()}
(Path(__file__).parent/'geometry_consumers.json').write_text(json.dumps(list(found.values()),indent=2),encoding='utf-8')
print('functions',len(found));print('\n'.join(v['start']+'..'+v['end'] for v in found.values()))
