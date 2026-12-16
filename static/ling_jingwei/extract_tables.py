from pathlib import Path
import hashlib,json,mmap,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
inventory=[];tables=[]
with SOURCE.open('rb') as handle,mmap.mmap(handle.fileno(),0,access=mmap.ACCESS_READ) as data:
 for hit in re.finditer(rb'<(?:\[NewObj\]|NewObj)\s+ObjName="([^"\r\n]+)"',data):
  name=hit[1].decode('utf-8','replace')
  if not any(word in name.lower() for word in ('lingshi','jingwei')):continue
  start=hit.start();close=b'</[NewObj]>' if data[start:start+2]==b'<[' else b'</NewObj>'
  end=data.find(close,hit.end(),min(len(data),start+10000000))
  if end<0:raise ValueError(name)
  raw=bytes(data[start:end+len(close)])
  filename=re.sub(r'[^A-Za-z0-9_.-]','_',name)+'_'+str(start)+'.xml'
  (HERE/filename).write_bytes(raw)
  source=dict(name=name,offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=filename);inventory.append(source)
  text=raw.decode('utf-8-sig').replace('[NewObj]','NewObj');text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',text)
  try:
   root=ET.fromstring(text);rows=[dict(tag=e.tag,attributes=dict(e.attrib)) for e in root.iter() if e.attrib and not ('IsStaticArray' in e.attrib or 'RefObj' in e.attrib)]
   tables.append(dict(source=source,rows=rows))
  except Exception as error:source['parse_error']=str(error)
 for term in (b'JingWei',b'Jingwei',b'jingwei',b'JINGWEI'):
  index=data.find(term);print('term',term,'first',index,repr(bytes(data[max(0,index-100):index+100])) if index>=0 else '')
(HERE/'resource_inventory.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf-8')
(HERE/'resource_tables.json').write_text(json.dumps(tables,ensure_ascii=False,indent=2),encoding='utf-8')
print([(r['source']['name'],len(r['rows'])) for r in tables])
