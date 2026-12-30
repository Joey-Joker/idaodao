from pathlib import Path
import json,mmap,re,hashlib,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
source=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
inventory=json.loads((HERE/'resource_inventory.json').read_text(encoding='utf-8'))
tables=json.loads((HERE/'resource_tables.json').read_text(encoding='utf-8'));seen={r['offset'] for r in inventory}
with source.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
 for hit in re.finditer(rb'<(ChessCommCfgTable|ChessPieceCfgTable|ChessBoardSlotCfgTable|ChessBoardCfgTable|LingshiEntryPriceTable|RandomPoolTable)>',data):
  start=max(data.rfind(b'<NewObj',max(0,hit.start()-4096),hit.start()),data.rfind(b'<[NewObj]',max(0,hit.start()-4096),hit.start()))
  if start<0 or start in seen:continue
  seen.add(start);close=b'</[NewObj]>' if data[start:start+2]==b'<[' else b'</NewObj>'
  end=data.find(close,hit.end(),min(len(data),start+15000000));raw=bytes(data[start:end+len(close)])
  name=hit[1].decode();filename=name+'_'+str(start)+'.xml';(HERE/filename).write_bytes(raw)
  item=dict(name=name,offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=filename);inventory.append(item)
  text=raw.decode('utf-8-sig').replace('[NewObj]','NewObj');text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',text)
  root=ET.fromstring(text);rows=[dict(tag=e.tag,attributes=dict(e.attrib)) for e in root.iter() if e.attrib and not ('IsStaticArray' in e.attrib or 'RefObj' in e.attrib)]
  tables.append(dict(source=item,rows=rows));print(name,len(rows))
(HERE/'resource_inventory.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf-8')
(HERE/'resource_tables.json').write_text(json.dumps(tables,ensure_ascii=False,indent=2),encoding='utf-8')
