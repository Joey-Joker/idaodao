"""Read-only target joins; writes only its independent audit result."""
from pathlib import Path
import collections,hashlib,json,mmap,re,sys,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
import identity_hunting_catalog as animals
import identity_hunting_capture_catalog as capture
import identity_hunting_pet_catalog as pets
import identity_hunting_resources as runtime

def sha(raw):return hashlib.sha256(raw).hexdigest()
def xml(raw):return ET.fromstring(re.sub(rb'\[([^\]]+)\]=',rb'\1=',raw))
def source(path):
    raw=path.read_bytes();return dict(file=str(path.relative_to(ROOT)),sha256=sha(raw),bytes=len(raw))

def main():
    manifest=ROOT/'static/identity/hunting_source_join.json'
    invpath=ROOT/'static/world_mobs/source_inventory.json'
    bindingpath=ROOT/'static/dungeons/all_map_asset_bindings.json'
    join=json.loads(manifest.read_bytes());inv=json.loads(invpath.read_bytes());bindings=json.loads(bindingpath.read_bytes())
    original=animals.catalog()['animals'];ca=capture._catalog()['animals'];live=runtime._catalog(True)
    fly={i for i,r in original.items()if r['AnimalType']=='AT_FLYING'}
    capfly={i for i in ca if i in fly}
    if capfly!={30109101,30109151,30109156}:raise ValueError('original three-capture-bird evidence changed')
    npcrows=[r for r in join['npc_rows']if int(r['attributes'].get('dwAnimalID',0))in fly]
    ids={int(r['attributes']['dwNpcID'])for r in npcrows};symbols={r['attributes']['dwNpcIDName']for r in npcrows}
    selected=[];scans=[];count=0
    for src in inv['rows']:
        if src['name']not in('MonsterPointConfig.xml','DesignerStats.xml'):continue
        path=ROOT/'static/world_mobs'/src['file'];raw=path.read_bytes()
        if sha(raw)!=src['sha256']:raise ValueError('retained map source hash changed')
        tree=xml(raw);tag='PointCfg'if src['name']=='MonsterPointConfig.xml'else'DesignerItem'
        rows=[];n=0
        for node in tree.iter(tag):
            p=dict(node.attrib);n+=1
            tid=int(p.get('TypeId',0)or p.get('NPCID',0))
            if tid in ids or p.get('C_BaseInstanceName')in symbols:
                r=dict(map_id=src['map_id'],source_file=src['file'],source_sha256=src['sha256'],point=p)
                rows.append(r);selected.append(r)
        scans.append(dict(map_id=src['map_id'],file=src['file'],kind=src['name'],sha256=src['sha256'],nodes=n,matches=len(rows)))
        if tag=='PointCfg':count+=n
    allhits=[dict(map_id=r['map_id'],source=r.get('source'),point=p)for r in bindings['rows']for p in r.get('points',[])
             if int(p.get('NPCID',0))in ids]
    collisions=[]
    for path in sorted((ROOT/'static/npc/original_tables').glob('EntityTable_*.xml')):
        for node in xml(path.read_bytes()).iter('m_vecEntity'):
            if int(node.get('m_nID',0))in ids:collisions.append(dict(source=source(path),attributes=dict(node.attrib)))
    tablebin=ROOT.parents[1]/'analysis/server_build/out/tablebin_decomp.bin'
    with tablebin.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for row in npcrows:
            off=row['source_offset'];raw=re.match(rb'<mNpcProperty\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>',mm[off:off+100000]).group()
            decoded=ET.fromstring(raw[:-1].rstrip(b'/')+b'/>').attrib
            if decoded!=row['attributes']:raise ValueError('original NPC source row mismatch')
            row['original_source']=dict(file=str(tablebin),offset=off,sha256=sha(raw),bytes=len(raw))
            row['native_selectable_verified']=False
            row['selectable_status']='absent from this XML row; native NpcTable+27C not captured here'
            row['accepted_definition']=int(row['attributes']['dwNpcID'])in live['definitions']
    def matching(rows,ids):return [r for r in rows if int(r['point'].get('TypeId',0)or r['point'].get('NPCID',0))in ids]
    capnids={int(r['attributes']['dwNpcID'])for r in npcrows if int(r['attributes']['dwAnimalID'])in capfly}
    caphits=matching(selected,capnids)
    ordinary=collections.Counter();quality=collections.Counter()
    for v in ca.values():
        quality[pets.row(int(v['original']['nPetId']))['original']['eQuality']]+=1
        if pets.is_ordinary_animal(v['original']):ordinary[v['original']['AnimalType']]+=1
    report=dict(schema='original-hunting-bird-target-gap-audit-v1',read_only=True,
        sources=[source(manifest),source(invpath),source(bindingpath),*animals.catalog()['sources']],
        animal_type_counts=dict(collections.Counter(r['AnimalType']for r in original.values())),
        capture_quality_counts=dict(quality),ordinary_capture_type_counts=dict(ordinary),
        animal_rows=[dict(animal_id=i,original=original[i],capture_catalog=i in ca,
            accepted_placements=sum(p['animal_id']==i for rows in live['maps'].values()for p in rows))for i in sorted(fly)],
        bird_npc_rows=npcrows,wild_maps=len(inv['wild_maps']),scanned_sources=scans,
        monster_point_total=count,matched_placements=selected,all_designer_binding_rows=len(bindings['rows']),all_designer_matches=allhits,
        entity_id_collisions=collisions,capturable_bird_placement_matches=caphits,
        no_radius_fix_needed=all(r['accepted_definition']for r in npcrows if int(r['attributes']['dwAnimalID'])in capfly),
        missing_categories={k:[i for i,r in original.items()if r['AnimalType']==k]for k in('AT_PREYER','AT_REPTILE')},
        limits=['No matching original point for the three capturable test birds in retained sources; do not substitute IDs or create random points.',
            'EntityPoint numeric IDs resolve in EntityTable, not NpcTable;10130003/4/5 are stone/grain/wine, not the same-ID NPC flying cranes.',
            'Nine non-test flying AnimalTable rows explicitly bCanBeTrapped=0; do not turn them into capture targets.',
            '73open wilderness MapConfig rows have only51retained MonsterPoint files. This does not prove absent server dynamic spawn configuration globally.',
            'Original XML selectability omitted; no new native verification claimed. No production/filter/gate changes.'])
    out=HERE/'hunting_bird_target_gap_audit.json';out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(file=str(out),types=report['animal_type_counts'],ordinary=report['ordinary_capture_type_counts'],
        capbird_ids=sorted(capfly),capbird_points=len(caphits),monster_files=sum(r['kind']=='MonsterPointConfig.xml'for r in scans),
        monster_nodes=count,designer_files=sum(r['kind']=='DesignerStats.xml'for r in scans),
        matched_object_types=dict(collections.Counter(r['point'].get('ObjectType','MonsterPoint')for r in selected)),
        entity_collisions=[(r['attributes']['m_nID'],r['attributes']['m_szName'])for r in collisions],missing_categories=report['missing_categories']),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
