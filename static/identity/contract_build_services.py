"""Subset retained exact-map DesignerStats and original NPC/menu resources.

No process access and no new archive extraction. XML definitions are marked
as original-source fallback, pending later small current-native validation.
"""
from pathlib import Path
import sys,json,hashlib,mmap,re,xml.etree.ElementTree as ET
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE));sys.path.insert(0,str(CORE/'static/npc'))
from extract_npc_function_graph import build as graph
from identity_contract import catalog
from identity_escort_catalog import catalog as escorts
HERE=Path(__file__).resolve().parent

def build():
    wanted={}
    for r in catalog().arrest['ArrestPlanePathTable']:wanted.setdefault(int(r['nMapId']),set()).add(int(r['nNPCId']))
    for r in escorts().data['routes']:wanted.setdefault(r['map_id'],set()).add(r['npc_id'])
    ids=set.union(*wanted.values());sources={}
    def read(path):
        raw=path.read_bytes();sources[path.relative_to(CORE).as_posix()]=hashlib.sha256(raw).hexdigest();return json.loads(raw)
    assets=read(CORE/'static/dungeons/all_map_asset_bindings.json')
    # Saved definition offsets avoid another full2.5GB scan.
    definitions={};index=read(CORE/'static/npc/npc_xml_definitions.json');offsets={}
    for row in index['rows']:
        if int(row['attributes']['dwNpcID'])in ids:offsets.setdefault(int(row['attributes']['dwNpcID']),[]).append(row['source_offset'])
    src=CORE.parent/'server_build/out/tablebin_decomp.bin'
    with src.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for tid,values in offsets.items():
            if len(values)!=1:continue
            off=values[0];match=re.match(rb'<mNpcProperty\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>',mm[off:off+131072])
            if not match:raise ValueError('original publisher opening record missing')
            raw=match[0];attrs=dict(ET.fromstring(re.sub(rb'\[([^\]]+)\]=',rb'\1=',raw[:-1]+b'/>')).attrib)
            if int(attrs['dwNpcID'])!=tid:raise ValueError('original publisher offset changed')
            if attrs.get('enumNpcType')!='ET_NPC'or attrs.get('bNpcSelectable','TRUE')not in('TRUE','1'):continue
            hide=attrs.get('HideCondition','')or attrs.get('szHideCondition','')
            if hide:continue
            definitions[str(tid)]=dict(id=tid,name=attrs['szName'],title=attrs.get('szTitle',''),type=1,
                avatar_id=int(attrs.get('iAvatarID','0')),level=max(1,int(attrs.get('nLevel','1'))),selectable=True,hide_condition='',
                source_kind='original-XML-source-fallback',native_verified=False,
                original_definition=dict(source_offset=off,sha256=hashlib.sha256(raw).hexdigest(),attributes=attrs))
    tables=[read(CORE/'static/npc'/f'{name}.json')for name in('NpcFuncEntryTable','NpcFuncConfigTable','NpcFuncTreeCfgTable','NpcFuncCondTable','NpcFuncListTable')]
    functions=graph(ids,*tables);worlds={};missing=[]
    for mid,tids in wanted.items():
        asset=next((r for r in assets['rows']if r['map_id']==mid and r['status']=='exact_original_path_hash_match'),None)
        if asset is None:missing.append(dict(map_id=mid,reason='no exact retained DesignerStats binding'));continue
        path=CORE/'static/dungeons'/asset['source'];raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=asset['sha256']:raise ValueError('publisher DesignerStats source changed')
        sources[path.relative_to(CORE).as_posix()]=asset['sha256'];rows=[];defs={};funcs={}
        for tid in sorted(tids):
            d=definitions.get(str(tid));points=[p for p in asset['points']if int(p.get('NPCID','0'))==tid]
            if d is None or not d['avatar_id']or not points:
                missing.append(dict(map_id=mid,template_id=tid,reason='original definition/avatar/placement missing'));continue
            for p in points:
                rows.append(dict(instance_id=int(p['InstanceID']),template_id=tid,name=d['name'],title=d['title'],
                    position=dict(x=int(p['PosX']),y=int(p['PosY']),z=None),heading=None,original_placement=p,
                    bound_designer={k:v for k,v in asset.items()if k!='points'},
                    reconstruction='explicit offline identity publisher at its own exact original point; no borrowed NPC'))
            defs[str(tid)]=d;funcs[str(tid)]=functions[str(tid)]
        worlds[str(mid)]=dict(manifest=dict(schema='tianya-local-world-npc-resource-load',version=1,map_id=mid,npcs=rows,definitions=defs,excluded=[]),
            functions=dict(schema='tianya-original-npc-service-functions',version=1,map_id=mid,npcs=funcs))
    out=dict(schema='original-identity-contract-publishers-v1',sources=sources,worlds=worlds,missing=missing,
        policy='Original exact-bound source definitions permitted for offline publisher reconstruction; current NpcTable cross-check remains explicit.',
        original_native_definitions_verified=False)
    (HERE/'contract_services.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(maps=len(worlds),points=sum(len(w['manifest']['npcs'])for w in worlds.values()),
        templates=len(definitions),missing=missing),ensure_ascii=False))
if __name__=='__main__':build()
