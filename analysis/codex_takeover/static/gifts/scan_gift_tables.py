from pathlib import Path
import mmap,re,json
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
 rows=[]
 for m in re.finditer(rb'<NewObj ObjName="([^"\r\n]+)"[^>]*>',mm):
  name=m[1].decode('utf8','replace')
  if not any(x.lower() in name.lower() for x in ('GiftDrop','Reward','DropCtrl','DropItem','ItemTable')):continue
  p=m.start();end=mm.find(b'</NewObj>',p,p+32000000)
  row=dict(name=name,start=p,end=end);rows.append(row)
  if end>=0 and any(x in name for x in ('GiftDrop','DropCtrl','Reward')):
   dest=HERE/(name.replace('.','_').replace('/','_')+'.xml');dest.write_bytes(mm[p:end+9]);row['file']=dest.name
 (HERE/'gift_xml_inventory.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps(rows,ensure_ascii=False,indent=2))
