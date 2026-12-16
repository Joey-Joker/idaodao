"""Only two original168003 points and their original225 menus."""
from pathlib import Path
import hashlib,json,re,sys,xml.etree.ElementTree as E
CORE=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(CORE/'static/npc'))
from extract_npc_function_graph import build
sources={}
def read(path):
    raw=path.read_bytes();sources[path.relative_to(CORE).as_posix()]=hashlib.sha256(raw).hexdigest();return json.loads(raw)
def main():
    data=read(HERE/'merchant_routes_ui_sources.json');index=read(CORE/'static/npc/npc_xml_definitions.json')
    entry=next(r for r in index['rows']if int(r['attributes']['dwNpcID'])==168003);offset=entry['source_offset']
    with(CORE.parent/'server_build/out/tablebin_decomp.bin').open('rb')as f:
        f.seek(offset);m=re.match(rb'<mNpcProperty\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>',f.read(65536))
    if not m:raise ValueError('merchant full original NPC definition')
    raw=m[0];a=dict(E.fromstring(raw if raw.endswith(b'/>')else raw[:-1]+b'/>').attrib)
    if a['enumNpcType']!='ET_NPC'or int(a['dwNpcID'])!=168003 or a.get('HideCondition',''):raise ValueError('merchant NPC domain')
    tables=[read(CORE/'static/npc'/f'{name}.json')for name in('NpcFuncEntryTable','NpcFuncConfigTable','NpcFuncTreeCfgTable','NpcFuncCondTable','NpcFuncListTable')]
    functions=build({168003},*tables)['168003']
    if functions['unconditional_roots']!=[16800300,16800301,16800302]:raise ValueError('merchant original roots')
    for tid in functions['unconditional_roots']:
        if functions['nodes'][str(tid)]['tree']['attributes']['iFunc_type']!='225':raise ValueError('merchant original function225')
    definition=dict(id=168003,name=a['szName'],title=a.get('szTitle',''),type=1,avatar_id=int(a['iAvatarID']),level=int(a['nLevel']),
        selectable=True,hide_condition='',source_kind='original-XML-source-fallback',native_verified=False,
        original_definition=dict(source_offset=offset,sha256=hashlib.sha256(raw).hexdigest(),attributes=a))
    worlds={}
    for r in data['placements']:
        p=r['point'];mid=r['map_id']
        if p['TypeId']!='168003':continue
        source=CORE/'static/world_mobs'/r['source']['file']
        if hashlib.sha256(source.read_bytes()).hexdigest()!=r['source']['sha256']:raise ValueError('merchant original point SHA')
        sources[source.relative_to(CORE).as_posix()]=r['source']['sha256']
        point=dict(instance_id=int(p['InstanceID']),template_id=168003,name=definition['name'],title=definition['title'],
            position=dict(x=int(p['PosX']),y=int(p['PosY']),z=None),heading=None,original_placement=p,
            bound_designer=dict(status='exact_original_monster_point_source',source=r['source']),reconstruction='own original merchant point; real terrain required')
        worlds[str(mid)]=dict(manifest=dict(schema='tianya-local-world-npc-resource-load',version=1,map_id=mid,npcs=[point],
            definitions={'168003':definition},excluded=[]),functions=dict(schema='tianya-original-npc-service-functions',version=1,map_id=mid,npcs={'168003':functions}))
    if set(worlds)!={'10010','10012'}:raise ValueError('merchant two exact original ports')
    (HERE/'merchant_services.json').write_text(json.dumps(dict(schema='original-shanggu-system-merchants-v1',sources=sources,worlds=worlds),ensure_ascii=False,indent=2),encoding='utf8')
    print('saved original2 broker points; function225 roots3 each')
if __name__=='__main__':main()
