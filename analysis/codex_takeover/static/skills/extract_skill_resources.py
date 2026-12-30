from pathlib import Path
import sys,re,mmap,json
sys.path.insert(0,str(Path('analysis/codex_takeover/static').resolve()))
import current_listen_static as m
raw=m.EXE_PATH.read_bytes()
for x in re.finditer(rb'[ -~]{4,}',raw):
 s=x.group().decode()
 if any(w in s.lower() for w in ['spelllearnall','spell_learn_all','skillsequence','skill_group_num','spellgroupnum']):
  print(hex(m.IB+m.PE.get_rva_from_offset(x.start()))),print(s[:220])
report=[]
with Path('analysis/server_build/out/tablebin_decomp.bin').open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
 for name in ['Data.Table.SkillLearn.MenPai.SkillLearnBD','Data.Table.SkillLearnTable']:
  term=('ObjName="'+name+'"').encode();pos=0
  while (hit:=mm.find(term,pos))>=0:
   pos=hit+len(term);start=mm.rfind(b'<[NewObj]',max(0,hit-200),hit+1);end=mm.find(b'</[NewObj]>',hit,min(len(mm),hit+20000000))
   if start>=0 and end>=0:
    out=Path('analysis/codex_takeover/static/skills')/f'{name.split(".")[-1]}_{len(report)}.xml';out.write_bytes(mm[start:end+11]);report.append(dict(source_offset=start,size=end+11-start,file=str(out)))
Path('analysis/codex_takeover/static/skills/resources.json').write_text(json.dumps(report,indent=2));print(report)
