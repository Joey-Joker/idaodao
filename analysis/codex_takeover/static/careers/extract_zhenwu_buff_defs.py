"""Bounded extraction of five original Buff XML records; no live process work."""
import mmap,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
rows=[]
with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
 for bid in (180108,180101,180106,180107,181403):
  term=('dwBuffID="'+str(bid)+'"').encode();pos=0;count=0
  while (hit:=data.find(term,pos))>=0:
   pos=hit+len(term);count+=1
   start=data.rfind(b'<m_vecBuff ',max(0,hit-200),hit)
   end=data.find(b'</m_vecBuff>',hit,min(len(data),hit+1000000))
   print(bid,hit,start,end,repr(data[max(0,hit-25):hit+150]))
   if start>=0 and end>=0:
    path=HERE/f'OriginalBuff_{bid}_{count}.xml';path.write_bytes(data[start:end+12])
    rows.append(dict(buff=bid,source=str(SOURCE),offset=start,size=end+12-start,file=str(path)))
  print('hits',bid,count)
(HERE/'zhenwu_buff_sources.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
