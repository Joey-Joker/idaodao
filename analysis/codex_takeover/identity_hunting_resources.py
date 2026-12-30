"""Exact original animal/NPC/placement join; bounded local spawning is caller policy.

Animal.dwNpcIDName is stale in this artifact. The reliable join is the NPC's
dwAnimalID, with exact placement TypeId + C_BaseInstanceName. No random points.
"""
import json,hashlib,copy,struct
from pathlib import Path
from functools import lru_cache
try:
    from td_native_rs import clone_plain as _rs_clone_plain
except ImportError:
    _rs_clone_plain = None

def _clone(v):
    return _rs_clone_plain(v) if _rs_clone_plain is not None else copy.deepcopy(v)
import identity_hunting_catalog as original
import identity_tools
from native_family import HOME_MAP, HOME_PLANE
PATH=Path(__file__).resolve().parent/'static/identity/hunting_source_join.json'
HOME_POINTS=PATH.parents[1]/'social/family_hunt_points.json'

@lru_cache(maxsize=2)
def _catalog(include_capture=False):
    data=PATH.read_bytes();doc=json.loads(data);animals=original.catalog()['animals'];npcs={}
    for row in doc['npc_rows']:
        a=row['attributes'];aid=int(a.get('dwAnimalID',0));nid=int(a['dwNpcID'])
        if aid not in animals or nid not in animals or a.get('enumNpcType')!='ET_ANIMAL':continue
        shootable=animals[aid].get('bCanBeShot')=='1';capturable=False
        if include_capture:
            from identity_hunting_capture_catalog import capture_animal
            from identity_hunting_pet_catalog import is_ordinary_animal
            try:capturable=is_ordinary_animal(animals[aid])and capture_animal(aid)['original_definition']['attributes']==a
            except ValueError:pass
        if not shootable and not capturable:continue
        if int(a.get('nMAX_HP',0))<=0 or int(a.get('nPhysicalRadius',0))<=0 or int(a.get('nTmplID',0))or not a.get('iAvatarID'):continue
        if nid in npcs:raise ValueError('hunting NPC identity ambiguous')
        npcs[nid]=dict(template_id=nid,animal_id=aid,name=a['szName'],hp=int(a['nMAX_HP']),level=int(a['nLevel']),
            camp=int(a.get('dwGang',0)),nature=int(a.get('dwAttitude',0)),radius=int(a['nPhysicalRadius']),
            original_definition=_clone(row),original=_clone(animals[aid]),
            source_sha256=hashlib.sha256(json.dumps(a,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
    if not include_capture and len(npcs)!=63:raise ValueError('original ordinary shooting63 NPC coverage; lord excluded')
    maps={};seen=set()
    home=json.loads(HOME_POINTS.read_bytes())
    if (home['map_id'],home['source']['plane_id'])!=(HOME_MAP,HOME_PLANE):raise ValueError('Invalid original family hunting plane')
    placements=[*doc['placements'],*(dict(original=p,source=home['source'],map_id=HOME_MAP) for p in home['placements'])]
    for r in placements:
        p=r['original'];tid=int(p['TypeId']);src=r['source'];mid=r['map_id']
        public=src.get('map_type')==1 and src.get('is_open') is True
        if tid not in npcs or not (public or mid==HOME_MAP and src.get('plane_id')==HOME_PLANE):continue
        d=npcs[tid];attrs=d['original_definition']['attributes']
        if p.get('mIsEntity')!='false'or p.get('C_BaseInstanceName')!=attrs['dwNpcIDName']or int(p.get('AlignedLayer',0))or p.get('IsCinematicNPC')!='false':continue
        key=f'{mid}:{p["InstanceID"]}'
        if key in seen:raise ValueError('hunting placement identity duplicate')
        seen.add(key)
        point=dict(key=key,point_id=int(p['InstanceID']),map_id=mid,template_id=tid,animal_id=d['animal_id'],
            x=int(p['PosX']),y=int(p['PosY']),z=int(p['PosZ']),layer=0,heading_radians=float(p['Direction'])*3.141592653589793/180,
            original_placement=dict(p),placement_source=dict(src),definition=d)
        maps.setdefault(mid,[]).append(point)
    return dict(maps=maps,definitions=npcs,source_file=str(PATH),source_sha256=hashlib.sha256(data).hexdigest(),
        policy='offline-original-animal-point-centres-nearby-v1',native_runtime_equivalence_verified=False)

def map_points(map_id,*,include_capture=False):return _clone(_catalog(include_capture)['maps'].get(map_id,[]))
def definition(template_id):
    try:return _clone(_catalog()['definitions'][template_id])
    except KeyError:raise ValueError('original shooting NPC unavailable')from None
def coverage():return dict(maps={str(mid):len(points)for mid,points in _catalog()['maps'].items()},definitions=len(_catalog()['definitions']),source_sha256=_catalog()['source_sha256'])
def initial_uses(template_id):
    row=identity_tools.row(template_id)
    if 2 not in row['equipment']['positions']:return 0
    value=struct.unpack_from('<i',bytes.fromhex(row['raw']),0xbc)[0]
    if not 0<=value<=32767:raise ValueError('original tool nUseNum bounds')
    return value
