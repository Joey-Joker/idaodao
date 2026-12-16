"""Narrow exact original NPC/entity/item joins for hunting; no live access."""
from pathlib import Path
import sys,json,re,mmap,collections,xml.etree.ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_hunting_catalog as h
ROOT=Path(__file__).resolve().parents[2]
def main():
    index=json.loads((ROOT/'static/npc/npc_xml_definitions.json').read_text('utf8'))
    animals=h.catalog()['animals'];wanted={int(k) for k in animals}
    candidates=[r for r in index['rows'] if r['attributes'].get('enumNpcType')=='ET_ANIMAL' or int(r['attributes']['dwNpcID']) in wanted]
    rows=[]
    with Path(index['source']).open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
        for r in candidates:
            off=r['source_offset'];raw=re.match(rb'<mNpcProperty\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>',data[off:off+100000]).group()
            a=ET.fromstring(raw[:-1].rstrip(b'/')+b'/>').attrib
            rows.append(dict(source_offset=off,attributes=a))
    ids={int(a[k]) for a in animals.values() for k in ('nDropId','nPetCageId')}
    entities=[]
    for path in (ROOT/'static/npc/original_tables').glob('EntityTable_*.xml'):
        raw=path.read_bytes()
        tree=ET.fromstring(re.sub(rb'\[([^\]]+)\]=',rb'\1=',raw))
        for e in tree.iter('m_vecEntity'):
            if int(e.attrib.get('m_nID',0)) in ids:entities.append(dict(file=str(path),attributes=e.attrib))
    sources=json.loads((ROOT/'static/world_mobs/source_inventory.json').read_text('utf8'))
    placements=[]
    for src in sources['rows']:
        if src['name']!='MonsterPointConfig.xml':continue
        raw=(ROOT/'static/world_mobs'/src['file']).read_bytes()
        tree=ET.fromstring(re.sub(rb'\[([^\]]+)\]=',rb'\1=',raw))
        for point in tree.iter('PointCfg'):
            tid=int(point.attrib.get('TypeId',0))
            if tid in wanted:placements.append(dict(map_id=src['map_id'],source=src,original=point.attrib))
    doc=dict(npc_rows=rows,entity_rows=entities,placements=placements)
    (Path(__file__).with_name('hunting_source_join.json')).write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print('NPC',len(rows),'animal-ID matches',sum(int(r['attributes']['dwNpcID']) in wanted for r in rows),'entity',len(entities))
    print('Placements',collections.Counter(p['map_id']for p in placements))
    print(json.dumps(placements[:1],ensure_ascii=False,indent=2))
    print('NPC keys',collections.Counter(k for r in rows for k in r['attributes'] if any(x in k.lower() for x in ('animal','pet','hunt','drop'))))
    print(json.dumps(entities[:3],ensure_ascii=False,indent=2))
    print(json.dumps(rows[:2],ensure_ascii=False,indent=2)[:7000])
if __name__=='__main__':main()
