from pathlib import Path
import sys,re,mmap,json
sys.path.insert(0,str(Path('analysis/codex_takeover/static').resolve()))
import current_listen_static as m
raw=m.EXE_PATH.read_bytes()
for pat in [rb'[^\x00]{0,35}SYNC_SPELL_LEARN_ALL[^\x00]{0,80}',rb'[^\x00]{0,35}REQ_SKILLSEQUENCE_CAST[^\x00]{0,80}']:
 for x in re.finditer(pat,raw):
  print(hex(m.IB+m.PE.get_rva_from_offset(x.start())),x.group().decode('ascii','replace'))
p=Path('analysis/server_build/out/tablebin_decomp.bin')
with p.open('rb') as f:
 mm=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
 for pat in [rb'Data\.Table\.[A-Za-z0-9_]*(?:Skill|Spell)[A-Za-z0-9_]*',rb'AC_BADAO']:
  hits={}
  for x in re.finditer(pat,mm):
   s=x.group().decode();hits.setdefault(s,[x.start(),0])[1]+=1
  print(json.dumps(hits,ensure_ascii=False))
