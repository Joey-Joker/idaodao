"""Parse retained original split recipe resources without modifying them."""
from pathlib import Path
import collections,hashlib,json,re,mmap,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
def xml(path):
    return ET.fromstring(re.sub(r'\s+\[[^\]]+\]="[^"]*"','',path.read_text(encoding='utf8')))
def main():
    rows=[];sources=[]
    for path in sorted((ROOT/'resource_tables').glob('Anonymous.CraftRecipeTable_*.xml')):
        sources.append(dict(file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        for row in xml(path).iter('m_vInfo'):
            if 'nRecipeID' in row.attrib:
                rows.append(dict(file=path.name,attributes=dict(row.attrib),arrays={c.tag:[dict(x.attrib) for x in c] for c in row if len(c)}))
    counts=collections.Counter(r['attributes']['nRecipeID'] for r in rows)
    result=dict(schema='original-craft-resource-audit',sources=sources,recipes=len(rows),unique_ids=len(counts),
        duplicate_ids={k:v for k,v in counts.items() if v>1},fields=sorted({k for r in rows for k in r['attributes']}),
        skill_types=dict(collections.Counter(r['attributes']['enSkillType'] for r in rows)),sample=rows[:1])
    (ROOT/'craft_resource_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('sources','sample')},ensure_ascii=False))
    source=ROOT.parents[3]/'analysis/server_build/out/tablebin_decomp.bin'
    extra=ROOT/'craft_extra';extra.mkdir(exist_ok=True);inventory=[]
    with source.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
        for match in re.finditer(rb'<\[?NewObj\]?\s+ObjName="([^"]+)"[^>]*>',data):
            name=match[1].decode('utf8','replace')
            child=re.match(rb'\s*<([A-Za-z_][A-Za-z_0-9]*)',data[match.end():match.end()+200])
            table=child[1].decode() if child else ''
            if not any(word in name or word in table for word in ('Craft','Manufacture')):continue
            if 'BattleRoyale' in name or 'AirCraft' in name:continue
            if table=='CraftRecipeTable':continue
            end=data.find(b'</NewObj>',match.end(),min(len(data),match.end()+10000000))
            if end<0:continue
            raw=data[match.start():end+9];path=extra/(re.sub(r'[^\w.-]','_',name if name!='None' else table)+'_'+str(match.start())+'.xml')
            path.write_bytes(raw);inventory.append(dict(name=name,table=table,offset=match.start(),file=path.name,sha256=hashlib.sha256(raw).hexdigest()))
    (ROOT/'craft_extra_inventory.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf8')
    print('Other original craft/manufacturing tables:',[(r['table'],r['offset']) for r in inventory])
if __name__=='__main__':main()
