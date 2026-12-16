"""Extract original, bounded table objects from the existing unpacked source."""
from pathlib import Path
import mmap,re,json,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
SOURCE=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
names=['EntityTable','EntityConfigTable','MapUiLevelTable','MapUiInstTable','MapUiInstNewTable','GroupRespawnTable',
       'GroupRespawnNpcTable','DynRespawnTable','MapBehaviorTable','NPCShowTable',
       'NpcFuncClientEventTable','MapTeleportTable','SparseMapTable']
out=HERE/'original_tables';out.mkdir(exist_ok=True)
rows=[]
with SOURCE.open('rb') as source,mmap.mmap(source.fileno(),0,access=mmap.ACCESS_READ) as mm:
 for name in names:
  term=('<'+name+'>').encode();pos=0;index=0
  while (hit:=mm.find(term,pos))>=0:
   pos=hit+len(term);start=mm.rfind(b'<NewObj',max(0,hit-500),hit)
   end=mm.find(b'</NewObj>',hit,min(len(mm),hit+20000000))
   if start<0 or end<0:
    rows.append({'name':name,'hit':hit,'error':'bounded object not found'});continue
   data=mm[start:end+9];path=out/(name+'_'+str(index)+'.xml');path.write_bytes(data);index+=1
   rows.append({'name':name,'offset':start,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'file':str(path.relative_to(HERE)),'map10001_mentions':data.count(b'10001')})
(HERE/'original_table_sources.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'objects':len(rows),'errors':[r for r in rows if 'error' in r],'entity_tables':[r for r in rows if r['name'] in ('EntityTable','EntityConfigTable')]},ensure_ascii=False))
