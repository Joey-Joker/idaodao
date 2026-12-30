"""从已解压原始TableBin中保留完整钥匙开箱配置，纯读取。"""
from pathlib import Path
import hashlib,json,mmap,re
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
with SOURCE.open('rb')as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ)as data:
    anchor=data.find(b'Data.Table.KeyOpenBox.KeyOpenBoxTable')
    start=data.rfind(b'<NewObj',max(0,anchor-128),anchor)
    end=data.find(b'</NewObj>',anchor)+len(b'</NewObj>')
    if anchor<0 or start<0 or not 0<end-start<65536:raise ValueError('Original key-box XML bounds')
    raw=data[start:end]
tree=ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',raw))
if tree.attrib['ObjName']!='Data.Table.KeyOpenBox.KeyOpenBoxTable':raise ValueError('Wrong original resource')
rows=[dict(row.attrib,arrays={c.tag:[int(v.attrib['v'])for v in c]for c in row if c.tag.endswith('Array')})
      for row in tree.iter('mItems')if 'nBoxTid'in row.attrib]
(HERE/'KeyOpenBoxTable_original_1111.xml').write_bytes(raw)
doc=dict(schema='tianya-key-open-box-resource-v1',method='Read-only extraction from retained TableBin decompression',
    source=str(SOURCE),offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),rows=rows)
(HERE/'key_open_box_resources_1111.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(rows,ensure_ascii=False,indent=2))
