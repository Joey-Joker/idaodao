"""Saved-native only: enumerate exact container request send sites and callers."""
from pathlib import Path
import sys,re,bisect,struct,json,io,contextlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as s
s.PE.parse_data_directories([3]);es=s.PE.DIRECTORY_ENTRY_EXCEPTION
starts=[s.IB+e.struct.BeginAddress for e in es];rows={}
for region in s.MAP['regions']:
 d=s.DUMP[region['off']:region['off']+region['size']]
 for m in re.finditer(b'\xba\x80\x3e\x00\x00',d):
  p=m.start();va=region['va']+p;i=bisect.bisect_right(starts,va)-1
  if i<0:continue
  begin=starts[i];end=s.IB+es[i].struct.EndAddress
  raw=s.rd(va,min(100,end-va));calls=[]
  for n,b in enumerate(raw[:-4]):
   if b==0xe8:
    target=va+n+5+struct.unpack_from('<i',raw,n+1)[0]
    if target==0x1d4f150:calls.append(hex(va+n))
  if not calls:continue
  stream=io.StringIO()
  with contextlib.redirect_stdout(stream):s.dis(begin,min(end-begin,20000))
  rows.setdefault(begin,dict(begin=hex(begin),end=hex(end),sites=[] ,disassembly=stream.getvalue()))['sites'].append(dict(mid_at=hex(va),send_at=calls))
out=Path(__file__).parent/'action5_sender_candidates_1101.json'
out.write_text(json.dumps(list(rows.values()),indent=2),encoding='utf-8')
print('container-send functions',len(rows));print('\n'.join(r['begin']+'..'+r['end']+' '+str(r['sites']) for r in rows.values()))
