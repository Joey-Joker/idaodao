"""Own exact source assassination boards; read saved artifacts only."""
from pathlib import Path
import sys,json,hashlib,re,xml.etree.ElementTree as E
CORE=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(CORE/'static/npc'))
from extract_npc_function_graph import build as graph

def main():
    sources={}
    def read(path):
        raw=path.read_bytes();sources[path.relative_to(CORE).as_posix()]=hashlib.sha256(raw).hexdigest();return json.loads(raw)
    assets=read(CORE/'static/dungeons/all_map_asset_bindings.json')
    index=read(CORE/'static/npc/npc_xml_definitions.json')
    rows=[r for r in index['rows']if int(r['attributes']['dwNpcID'])==20104578]
    if len(rows)!=1:raise ValueError('original assassination board definition ambiguity')
    offset=rows[0]['source_offset']
    with (CORE.parent/'server_build/out/tablebin_decomp.bin').open('rb')as file:
        file.seek(offset);match=re.match(rb'<mNpcProperty\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>',file.read(65536))
    if not match:raise ValueError('original board opening record missing')
    raw=match[0];a=dict(E.fromstring(raw if raw.endswith(b'/>')else raw[:-1]+b'/>').attrib)
    if(int(a['dwNpcID'])!=20104578 or a['enumNpcType']!='ET_NPC' or a.get('HideCondition','')or a.get('szHideCondition','')):
        raise ValueError('original board type/hide condition')
    tables=[read(CORE/'static/npc'/f'{name}.json')for name in('NpcFuncEntryTable','NpcFuncConfigTable','NpcFuncTreeCfgTable','NpcFuncCondTable','NpcFuncListTable')]
    functions=graph({20104578},*tables);f=functions['20104578']
    if(f['unconditional_roots']!=[2010457800]or f['nodes']['2010457800']['tree']['attributes']['iFunc_type']!='103'):
        raise ValueError('original board assassination function mismatch')
    definition=dict(id=20104578,name=a['szName'],title=a.get('szTitle',''),type=1,avatar_id=int(a['iAvatarID']),
        level=1,selectable=True,hide_condition='',source_kind='original-XML-source-fallback',native_verified=False,
        original_definition=dict(source_offset=offset,sha256=hashlib.sha256(raw).hexdigest(),attributes=a))
    worlds={}
    for asset in assets['rows']:
        points=[p for p in asset.get('points',[])if int(p.get('NPCID','0'))==20104578]
        if not points:continue
        if asset['status']!='exact_original_path_hash_match':raise ValueError('original board exact map binding required')
        path=CORE/'static/dungeons'/asset['source'];raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=asset['sha256']:raise ValueError('original board DesignerStats changed')
        sources[path.relative_to(CORE).as_posix()]=asset['sha256'];rows=[]
        for p in points:
            rows.append(dict(instance_id=int(p['InstanceID']),template_id=20104578,name=definition['name'],title=definition['title'],
                position=dict(x=int(p['PosX']),y=int(p['PosY']),z=None),heading=None,original_placement=p,
                bound_designer={k:v for k,v in asset.items()if k!='points'},
                reconstruction='offline assassination board at its own exact original source point'))
        mid=asset['map_id'];worlds[str(mid)]=dict(manifest=dict(schema='tianya-local-world-npc-resource-load',version=1,map_id=mid,
            npcs=rows,definitions={'20104578':definition},excluded=[]),
            functions=dict(schema='tianya-original-npc-service-functions',version=1,map_id=mid,npcs={'20104578':f}))
    doc=dict(schema='original-npc-assassination-publishers-v1',sources=sources,worlds=worlds,
        source_fallback_explicit=True,original_native_definitions_verified=False)
    (HERE/'assassination_services.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print(dict(maps=len(worlds),points=sum(len(w['manifest']['npcs'])for w in worlds.values())))
if __name__=='__main__':main()
