"""Extract only exact original music Buff records from retained table stream."""
import hashlib,json,mmap
from pathlib import Path
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
def main():
 rows=[]
 with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
  for bid in range(340001,340016):
   term=f'dwBuffID="{bid}"'.encode();pos=0;found=[]
   while (hit:=data.find(term,pos))>=0:
    pos=hit+len(term)
    start=data.rfind(b'<m_vecBuff ',max(0,hit-200),hit)
    end=data.find(b'</m_vecBuff>',hit,min(len(data),hit+1000000))
    if start>=0 and end>=0:found.append((start,end+12))
   for index,(start,end) in enumerate(found):
    raw=data[start:end];name=f'music_buff_{bid}_{index}.xml'
    (HERE/name).write_bytes(raw)
    rows.append(dict(buff_id=bid,source=str(SOURCE),offset=start,size=len(raw),file=name,sha256=hashlib.sha256(raw).hexdigest()))
   print(bid,len(found))
 (HERE/'music_buff_sources.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':main()
