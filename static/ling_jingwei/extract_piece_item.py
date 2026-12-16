from pathlib import Path
import mmap,json,re
p=Path('analysis/server_build/out/tablebin_decomp.bin');out=[]
with p.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
 start=0
 while (at:=data.find(b'="45000101"',start))>=0:
  start=at+1
  a=data.rfind(b'<',max(0,at-1000),at);b=data.find(b'>',at,at+15000)
  out.append({'offset':at,'text':data[a:b+1].decode('utf8','replace')})
Path('analysis/codex_takeover/static/ling_jingwei/piece_item_source_hits.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
for row in out:print(row['offset'],row['text'][:5000])
