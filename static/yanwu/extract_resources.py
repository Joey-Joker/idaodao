from pathlib import Path
from compression import zstd
import hashlib,json,math,mmap,struct,sys

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
ROOT=CORE.parents[1]
sys.path.insert(0,str(HERE.parent/'dungeons'))
sys.path.insert(0,str(HERE.parent/'npc'))
from extract_single_longshoushan import xml
from build_all_map_asset_bindings import original_path_hash
from extract_npc_function_graph import build as graph_build

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def sha(raw):return hashlib.sha256(raw).hexdigest()

capture_path=HERE/'a67622b8cf4240ae871a6a65955b5857_native_npcs.json'
capture_raw=capture_path.read_bytes()
capture=json.loads(capture_raw)
assert capture['schema']=='owned-fixed-yanwu-npc-resources-v1'
assert capture['capture_complete'] and capture['conditions']['capture_complete'] and capture['read_only']
assert not capture['process_writes'] and not capture['native_calls']
native_definitions={str(r['id']):{k:v for k,v in r.items() if k!='raw_hex'} for r in capture['conditions']['rows']}
assert set(native_definitions)=={str(i) for i in range(10112318,10112323)}
for row in capture['conditions']['rows']:
    assert sha(bytes.fromhex(row['raw_hex']))==row['raw_sha256']
native_definition_source=dict(path=capture_path.name,sha256=sha(capture_raw),exe_sha256=capture['exe_sha256'])

snapshot=HERE.parent/'feature_resources/runtime_20261101_031908/items.jsonl'
map_configs={}
for line in snapshot.read_text(encoding='utf-8').splitlines():
    payload=json.loads(line).get('payload',{})
    if payload.get('kind')=='world_mob_mapconfig_batch':
        map_configs.update({r['map_id']:r for r in payload['rows'] if r['map_id'] in (10012,11610)})
assert set(map_configs)=={10012,11610}
archive=ROOT/'Cache/otherbin.sfc'
assets=[]
with archive.open('rb') as stream:
    magic,version,count=struct.unpack('<III',stream.read(12))
    assert (magic,version)==(0x1a434653,4)
    keys=dict(struct.iter_unpack('<QI',stream.read(count*12)))
    for mid,config in map_configs.items():
        for name in ('DesignerStats.xml','MonsterPointConfig.xml'):
            path=f'Data\\Server\\{config["root_dir"]}\\{config["config_subdir"]}\\{name}'
            key=original_path_hash(path)
            offset=keys.get(key)
            if offset is None:continue
            stream.seek(offset)
            size=struct.unpack('<I',stream.read(4))[0]
            raw=zstd.ZstdDecompressor().decompress(stream.read(size),max_length=128*1024*1024)
            output=HERE/f'map{mid}_{name}'
            output.write_bytes(raw)
            assets.append(dict(map_id=mid,path=path,path_hash=f'{key:016x}',archive=str(archive),offset=offset,
                file=output.name,sha256=sha(raw),bytes=len(raw)))

source=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
index=read(HERE.parent/'npc/npc_xml_definitions.json')
wanted=range(10112318,10112323)
definitions={}
scripts=[]
with source.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as mm:
    for row in index['rows']:
        tid=int(row['attributes']['dwNpcID'])
        if tid not in wanted:continue
        start=row['source_offset']
        end=mm.find(b'</mNpcProperty>',start,start+100000)+len(b'</mNpcProperty>')
        assert end>start
        raw=mm[start:end]
        parsed=xml(raw)
        output=HERE/f'npc_{tid}.xml';output.write_bytes(raw)
        a=dict(parsed.attrib)
        definitions[str(tid)]=dict(template_id=tid,source_offset=start,source=str(source),file=output.name,sha256=sha(raw),attributes=a,
            born_actions=[dict(attributes=dict(e.attrib),params=[dict(c.attrib) for p in e.findall('mParams') for c in p]) for e in parsed.iter('mAction') if e.get('mName')])
    for mid in (10012,11610):
        needle=f'<m_vecMapScripts m_dwMapId="{mid}"'.encode()
        start=mm.find(needle)
        if start<0:continue
        end=mm.find(b'</m_vecMapScripts>',start,start+2000000)+len(b'</m_vecMapScripts>')
        assert end>start
        raw=mm[start:end];output=HERE/f'map_scripts_{mid}.xml';output.write_bytes(raw)
        scripts.append(dict(map_id=mid,source_offset=start,file=output.name,sha256=sha(raw)))

npc=HERE.parent/'npc'
tables=[read(npc/(name+'.json')) for name in ('NpcFuncEntryTable','NpcFuncConfigTable','NpcFuncTreeCfgTable','NpcFuncCondTable','NpcFuncListTable')]
graphs=graph_build([10112318,10112319],*tables)
groups=read(npc/'NpcFuncEventGroupTable.json')
groups=[r for r in groups['rows'] if r['id'] in (304,305,11,70,63)]
conditions=[r for r in tables[3]['rows'] if r['id']==416]
worlds={}
points={}
for mid in (10012,11610):
    raw=(HERE/f'map{mid}_DesignerStats.xml').read_bytes()
    respawns={int(e['InstanceID']):e for e in
        (dict(node.attrib) for node in xml((HERE/f'map{mid}_MonsterPointConfig.xml').read_bytes()).iter('PointCfg'))
        if 'InstanceID' in e}
    rows=[]
    for e in xml(raw).iter('DesignerItem'):
        a=dict(e.attrib);tid=int(a.get('NPCID','0'))
        if tid not in wanted:continue
        respawn=respawns[int(a['InstanceID'])]
        assert (int(respawn['TypeId']),int(respawn['PosX']),int(respawn['PosY']))==(tid,int(a['PosX']),int(a['PosY']))
        points[str(tid)]=dict(map_id=mid,instance_id=int(a['InstanceID']),template_id=tid,
            position=dict(x=int(a['PosX']),y=int(a['PosY']),z=None),heading=math.radians(int(respawn['Direction'])),
            original_placement=a,original_respawn=respawn)
        if tid in (10112318,10112319):rows.append(points[str(tid)])
    worlds[str(mid)]=dict(manifest=dict(schema='tianya-yanwu-service-points',version=1,map_id=mid,npcs=rows,
        definitions={str(r['template_id']):native_definitions[str(r['template_id'])] for r in rows},height_policy='requires_current_native_terrain'),functions=dict(schema='tianya-original-npc-service-functions',version=1,map_id=mid,npcs={str(r['template_id']):graphs[str(r['template_id'])] for r in rows}))
doc=dict(schema='tianya-original-kaifeng-yanwu-resources',version=1,map_id=11610,plane_id=410220,minimum_level=70,
    entry_function_id=1011231800,exit_function_id=1011231903,transfer=dict(map_id=11610,x=295223,y=166671,z=0,layer=0,direction_degrees=270),
    map_configs=map_configs,map_config_source=dict(path=str(snapshot),sha256=sha(snapshot.read_bytes())),assets=assets,
    definitions=definitions,points=points,worlds=worlds,event_groups=groups,entry_conditions=conditions,map_scripts=scripts,
    native_definitions=native_definitions,native_definition_source=native_definition_source,
    modes=[dict(mode=1,function_id=1011231900,template_id=10112320),dict(mode=3,function_id=1011231901,template_id=10112322),dict(mode=2,function_id=1011231902,template_id=10112321)],
    limits=['Native NpcTable metadata comes from the fixed retained read-only capture; terrain height still requires the current native terrain provider.',
        'CE5 carries at most three supplemental functions; the native client independently builds NpcFuncEntry roots. Both Yanwu NPCs can use an empty supplemental list; repeated roots are appended again by the native menu builder.',
        'NPC attributes and born actions are original XML facts; no runtime combat or mode behavior is claimed.',
        'Both entry and exit type50 functions send 151A. A successful 1519 only processes event41 loading UI and dialog closure; it does not send 3F4 or perform the server scene transition. See menu_entry_evidence.txt.'])
(HERE/'resources.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(assets=len(assets),definitions=len(definitions),points=points,scripts=scripts),ensure_ascii=False))
