from pathlib import Path
import mmap,re,json
ROOT=Path(__file__).resolve().parents[5];HERE=Path(__file__).resolve().parent
with (ROOT/'analysis/server_build/out/tablebin_decomp.bin').open('rb') as f:
 with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
  hits=[]
  for prefix in [b'<NewObj ObjName="Data.Table.Fashion',b'<NewObj ObjName="Data.ClientTable.Fashion']:
   p=0
   while (p:=mm.find(prefix,p))>=0:
    h=mm[p:mm.find(b'>',p)+1];e=mm.find(b'</NewObj>',p,p+20000000)
    name=re.search(rb'ObjName="([^"]+)',h)[1].decode();hits.append({'name':name,'start':p,'end':e})
    if e>=0:(HERE/(name.replace('.','_')+'.xml')).write_bytes(mm[p:e+9])
    p+=len(prefix)
  (HERE/'fashion_xml_objects.json').write_text(json.dumps(hits,indent=2),encoding='utf8');print(hits)
