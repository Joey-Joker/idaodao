"""Recover original camp config XML without rebuilding the decompressed archive."""
from pathlib import Path
import hashlib,json,mmap,re,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
SOURCE=ROOT.parents[2]/'server_build/out/tablebin_decomp.bin'
def run():
    sources=[]
    with SOURCE.open('rb') as handle,mmap.mmap(handle.fileno(),0,access=mmap.ACCESS_READ) as data:
        for name,offset in [('original_camp_actions_0.xml',795244493),('original_camp_actions_1.xml',1148976735),('original_prestige_table.xml',1877374972)]:
            end=data.find(b'</[NewObj]>',offset)+len(b'</[NewObj]>')
            if end<offset or end-offset>2**20:raise ValueError('XML object bounds')
            raw=bytes(data[offset:end]);(ROOT/name).write_bytes(raw)
            sources.append(dict(file=name,offset=offset,length=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
        raw=(ROOT/'original_camp_actions_0.xml').read_text(encoding='utf-8')
        node=ET.fromstring(raw.replace('[NewObj]','NewObj'))
        rows=[dict(e.attrib) for e in node.iter('m_vecCampActionElements') if 'm_dwID' in e.attrib]
        prestige=(ROOT/'original_prestige_table.xml').read_text(encoding='utf-8').replace('[NewObj]','NewObj')
        prestige=re.sub(r'\s+\[XlsProp\]="[^"]*"','',prestige)
        tree=ET.fromstring(prestige)
        camps=[dict(e.attrib,relations=[dict(r.attrib) for r in e.iter('CampRelations') if 'm_dwWithCampID' in r.attrib]) for e in tree.iter('prestige') if 'id' in e.attrib]
        (ROOT/'original_camp_resources.json').write_text(json.dumps(dict(source=str(SOURCE),sources=sources,camp_actions=rows,prestige_camps=camps),ensure_ascii=False,indent=2),encoding='utf-8')
        all_tables=[];offset=0
        while True:
            offset=data.find(b'<PrestigeTable>',offset)
            if offset<0:break
            begin=data.rfind(b'<[NewObj]',0,offset);end=data.find(b'</[NewObj]>',offset)+11
            text=data[begin:end].decode('utf-8','replace').replace('[NewObj]','NewObj')
            text=re.sub(r'\s+\[XlsProp\]="[^"]*"','',text)
            try:
                t=ET.fromstring(text);values=[dict(e.attrib) for e in t.iter('prestige') if 'id' in e.attrib]
                all_tables.append(dict(offset=begin,name=t.attrib.get('ObjName'),count=len(values),zero_rows=[v for v in values if v['id']=='0']))
            except Exception as error:all_tables.append(dict(offset=begin,error=str(error)))
            offset+=15
        (ROOT/'original_prestige_xml_inventory.json').write_text(json.dumps(all_tables,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(actions=len(rows),camps=len(camps),sources=sources,prestige_xml_inventory=all_tables),ensure_ascii=False))
if __name__=='__main__':run()
