"""Collect exact shipped AvatarConfig XML entries for starter weapon names."""
from pathlib import Path
import json,mmap,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
profiles=json.loads((HERE/'equipment_profiles.json').read_text(encoding='utf-8'))['profiles']
results=[]
with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
    # Single pass gathers exact XML resource records; names are evidence, not synthesized results.
    for hit in re.finditer(rb'Weapon_[A-Z]+_[MFZ]_(?:Main|Auxiliary)_1001',data):
        at=hit.start(); start=data.rfind(b'<',max(0,at-1200),at)
        end=data.find(b'>',at,min(len(data),at+4000))
        if start<0 or end<0:continue
        raw=data[start:end].rstrip(b'/')+b'/>'
        if b'mEntityID=' not in raw: continue
        try: node=ET.fromstring(re.sub(rb'\[([^\]]+)\]',rb'\1',raw))
        except ET.ParseError:continue
        name=hit.group().decode()
        key=(name,node.get('mEntityID'))
        if any((x['name'],x['attributes'].get('mEntityID'))==key for x in results):continue
        results.append({'name':name,'offset':at,'attributes':node.attrib})
out={'source':str(SOURCE),'entries':results,'note':'Avatar config names/mesh/skel are exact XML evidence. Only SW EquipmentRow to config relation was runtime-validated; others have matching career/sex/name but must be validated by equipment table or runtime.'}
(HERE/'weapon_models.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
for x in results:
    print(x['name'],x['attributes'])
