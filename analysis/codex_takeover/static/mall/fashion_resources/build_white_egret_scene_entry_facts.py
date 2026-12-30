from pathlib import Path
from collections import Counter
import hashlib,json,re,xml.etree.ElementTree as E

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]

def original(path):
    raw=path.read_bytes()
    return E.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')),dict(path=str(path.relative_to(ROOT)),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())

def main():
    probe_path=HERE/'white_egret_map_asset_probe_20261112.json'
    probe=json.loads(probe_path.read_text(encoding='utf8'))
    semantics_path=HERE/'white_egret_interaction_semantics_20261112.json'
    semantics=json.loads(semantics_path.read_text(encoding='utf8'))
    sources=[]
    for path in(probe_path,semantics_path):
        raw=path.read_bytes();sources.append(dict(path=str(path.relative_to(ROOT)),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    des,source=original(HERE/'white_egret_map240170_DesignerStats.xml');sources.append(source)
    monster,source=original(HERE/'white_egret_map240170_MonsterPointConfig.xml');sources.append(source)
    points=[dict(x.attrib)for x in monster.iter('PointCfg')if 'TypeId'in x.attrib]
    assert len(points)==22
    ids={x['TypeId']for x in points}
    npc_functions=[]
    for name in('NpcFuncEntryTable.xml','NpcFuncConfigTable.xml','NpcFuncTreeCfgTable.xml'):
        path=HERE.parents[1]/'npc'/name;raw=path.read_bytes()
        sources.append(dict(path=str(path.relative_to(ROOT)),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
        rows=[dict(re.findall(r'(\w+)="([^"]*)"',m))for m in re.findall(r'<m_NPCFunctionVector\s+([^>]+)>',raw.decode('utf8'))]
        hits=[x for x in rows if x.get('iId')in ids or x.get('iEntryID')in ids]
        npc_functions.append(dict(file=name,ids=sorted(ids),matching_rows=hits))
    fences=[]
    for offset in(404314,2821729):
        tree,source=original(HERE/f'white_egret_level204FC_frame{offset}.original.xml');sources.append(source)
        segments=[dict(attributes=dict(x.attrib),start=dict(x.find('mStartPos').attrib),end=dict(x.find('mEndPos').attrib))for x in tree.iter('QSAreaIndexFence')]
        xs=[float(s[k]['x'])for s in segments for k in('start','end')]
        ys=[float(s[k]['y'])for s in segments for k in('start','end')]
        fences.append(dict(source=source['path'],root=tree.tag,count=len(segments),region_counts=dict(Counter(s['attributes']['mRegionID']for s in segments)),bounds=dict(min_x=min(xs),max_x=max(xs),min_y=min(ys),max_y=max(ys)),segments=segments))
    area,source=original(HERE/'white_egret_level204FC_frame407584.original.xml');sources.append(source)
    config=area.find('.//mPlaneConfig')
    grid=[int(x.get('v'))for x in area.findall('.//mData/mData')]
    assert len(grid)==1024
    plane_area=dict(object_name=area.get('ObjName'),config=dict(config.attrib),top_left=dict(config.find('mTopLeftPos').attrib),range=dict(config.find('mRange').attrib),grid_counts=dict(Counter(grid)),grid_values=grid)
    area_func,source=original(HERE/'white_egret_level204FC_frame2816109.original.xml');sources.append(source)
    area_functions=[dict(x.attrib)for x in area_func.iter('m_vecAreaFunc')if 'ID'in x.attrib]
    transfer_path=HERE.parents[1]/'dungeons'/'Data.Table.TransferTable_91935823.xml'
    transfer,source=original(transfer_path);sources.append(source)
    transfers=[dict(x.attrib)for x in transfer.iter('m_Items')if x.get('MapId')in('10036','240170')]
    result=dict(schema='white-egret-original-scene-entry-facts-v1',method='Fixed original retained MapConfig capture and exact package path/hash extraction; no RPM, native execution, scene loading, restart or production changes.',sources=sources,
        maps=probe['maps'],package_exact_server_assets=probe['exact_server_assets'],level_archive_sources=[{k:v for k,v in a.items()if k!='frames'}for a in probe['level_archives']],
        plane_rows=semantics['original_plane_rows'],independent_transfer_rows=transfers,designer_rows=[dict(x.attrib)for x in des],npc_placements=points,npc_function_lookup=npc_functions,
        fences=fences,plane_area=plane_area,area_functions=area_functions,
        established=[
            'Original map10036 (方寸) and map240170 (梦回白鹭洲) share root_dir level_204FC. Config subdirs differ: 204FC_001 and planes_700256; original map types are 1 and 3 respectively, both open.',
            'Original Plane700256 literally links target map240170, normal map10036 and fenceRegion700256. The retained AreaItem object is Planes.700256 with mRegionID240170 and mOutputPlaneID700256.',
            'Exact original Data\\Server\\level_204FC\\planes_700256\\DesignerStats.xml and MonsterPointConfig.xml exist. Internal DesignerStats MapID10036 is retained authoring data; it does not invalidate exact path ownership under planes_700256.',
            'The 22 explicit monster placement records reference five NPC templates: 2460195,2460196,2460198,2460199,2460200. These are white egrets, feeding point and lotus leaves according to original C_BaseInstanceName. None have an entry/config/tree row in the three checked original NpcFunc tables.',
            'Original fixed scene SFCs exist; RemainingFiles contains PlanesFence, target AreaItem, MapBorderFence, area function and audio/terrain records. This is static asset availability, not a tested scene load.',
            'The one retained scene-wide ResAreaFuncCfg row is ID0 MapBorder=true, PlaneArea=false, Trigger* flags false and PlaneID0; this record does not define a portal or return event.'
        ],
        unknown=[
            'Original server event type3 implementation, exact portal landing resolver and departure/return state restoration are not recovered by these static records.',
            'Transfer2154 independently targets map240170 at XY14768,17604. No direct original link from NPC event group745/type3 to Transfer2154 is proved.',
            'No dedicated return NPC/function is present among the 22 target MonsterPoint records or their checked NpcFunc rows. This does not exclude original generic plane-exit UI or server-generated objects.',
            'NormalMap10036 is an original plane relationship; it does not prove that leaving should teleport to a fixed10036 point instead of the player origin.',
            'Coordinate scale, Transfer landing Z/direction and fence/grid indexing units are not established here; placement Z values must not be substituted as original player landing Z.'
        ],
        local_policy_recommendation=dict(label='Explicit offline policy, not recovered original server behavior',entry_map=240170,entry_xy=[14768,17604],entry_basis='Independent original Transfer2154, same target map. Use existing terrain-height/scene-load path to resolve Z; do not borrow nearby NPC Z.',scene_root='level_204FC',return_policy='Capture pre-entry actual scene/map/pose; restore through existing scene transition on explicit leave. Do not derive a fixed return destination from normalMap10036 alone.',spawn='Only implement fixed original placement templates and interactions once dependencies are supported; source AutoRespawn=0 and mIsEntity=false are preserved, not reinterpreted as proof of automatic client spawn.'))
    out=HERE/'white_egret_scene_entry_facts_20261112.json'
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    text_path=out.with_suffix('.txt')
    lines=['召白鹭：原场景、入口和返程固定证据','',*result['established'],'','Unknown:',*result['unknown'],'','LOCAL policy:',json.dumps(result['local_policy_recommendation'],ensure_ascii=False),'',f'JSON SHA256: {hashlib.sha256(out.read_bytes()).hexdigest()}']
    with text_path.open('x',encoding='utf8')as f:f.write('\n'.join(lines)+'\n')
    print(json.dumps(dict(file=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),fences=[{k:v for k,v in x.items()if k!='segments'}for x in fences],transfers=transfers,plane_config=plane_area['config'],npc_ids=sorted(ids),npc_count=len(points)),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
