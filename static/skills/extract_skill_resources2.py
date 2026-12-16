from pathlib import Path
import mmap,json
out=Path('analysis/codex_takeover/static/skills');report=[]
with Path('analysis/server_build/out/tablebin_decomp.bin').open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
 for name in ['Data.Table.SkillLearn.MenPai.SkillLearnBD','Data.Table.SkillLearnTable']:
  pos=0
  while (hit:=mm.find(name.encode(),pos))>=0:
   pos=hit+len(name);print(hit,repr(mm[hit-28:hit+len(name)+10]))
   starts=[mm.rfind(x,max(0,hit-1000000),hit+1) for x in [b'<NewObj',b'<[NewObj]']];start=max(starts)
   if start<0:continue
   endtoken=b'</[NewObj]>' if mm[start:start+2]==b'<[' else b'</NewObj>';end=mm.find(endtoken,hit,min(len(mm),hit+5000000))
   if end<0:continue
   data=mm[start:end+len(endtoken)]
   dest=out/f'{name.split(".")[-1]}_{len(report)}.xml';dest.write_bytes(data);report.append(dict(offset=start,size=len(data),file=str(dest)))
(out/'resources.json').write_text(json.dumps(report,indent=2));print(report)
