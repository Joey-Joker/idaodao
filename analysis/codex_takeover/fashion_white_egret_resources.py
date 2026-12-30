"""召白鹭原入口、归属条件及目标位面；离线房间策略单独列明。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json,xml.etree.ElementTree as ET

NAME='召白鹭'
ROOT=20182907
NPC=20186031
BUFF=400719
FUNCTION=2018603100
PLANE=700256
MAP=240170
CD_MS=300000
# 原Respawn21参数单位/服务端房间分配器未恢复；仅用于单角色离线房间。
LEASE_MS=300000
POLICY='LOCAL owned solo FRIEND plane;Transfer2154 arrival;current-player portal;300s portal lease'
DIR=Path(__file__).resolve().parent/'static/mall/fashion_resources'
SOURCES={'white_egret_dependency_facts_20261112.json':'7d346f2918100e238c438dd92c6dab8635bae6c9c8b145863113c593536b5a9c',
    'white_egret_resource_facts_20261112.json':'a09b0b8f6f95eb1c7fdc5537d872c88c2e88ff32e74b5c5e6d9a236d47e9d36f',
    'white_egret_interaction_semantics_20261112.json':'958d09c819b543e22891ee4bb3dda4a638aca0461b26d7164b8f97f2d588b5fe',
    'white_egret_menu_native_20261112.json':'991272dbb8ecb16e97e279f9eb0a137f7e752a8fb66a1d8083a2ac1a50abdf3d',
    'white_egret_scene_entry_facts_20261112.json':'70c3f772f66c369fad0990909d072a65a8f5b34ca1be93de8bced69633ba31b7'}


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books
    data={}
    for name,want in SOURCES.items():
        raw=(DIR/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=want:raise ValueError('Original white-egret source changed: '+name)
        data[name]=json.loads(raw)
    deps=data['white_egret_dependency_facts_20261112.json'];root=books()['rows'][ROOT]
    if(root['behaviorID']!=ROOT or root['costMP']!=0 or root['cdLength']!=CD_MS
       or root['selection']['method']!=5 or root['selection']['identity']!=4):raise ValueError('Original white-egret root changed')
    original=deps['source_family']['skill']
    if root['functions']!=original['functions']:raise ValueError('Original white-egret functions changed')
    source=deps['source_family']['npc'];raw=(DIR/'white_egret_npc_20186031.original.xml').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('Original white-egret NPC XML changed')
    attrs=ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')).attrib
    if attrs['dwNpcID']!=str(NPC)or attrs['iAvatarID']!='30000512':raise ValueError('Original white-egret entrance changed')
    buff=data['white_egret_resource_facts_20261112.json']['definition']
    if(buff['id']!=BUFF or buff['behavior']!=BUFF or buff['param']!=0
       or any(f['frames']for f in buff['functions'].values())):raise ValueError('Original white-egret Born changed')
    interaction=data['white_egret_interaction_semantics_20261112.json']
    plane=interaction['original_plane_rows'][0]['attributes'];transfer=interaction['independent_transfer_rows'][0]
    if(plane['dwPlaneId']!=str(PLANE)or plane['dwMapId']!=str(MAP)or plane['dwPlaneType']!='E_PLANETYPE_FRIEND'
       or transfer['TransferId']!='2154'or transfer['MapId']!=str(MAP)):raise ValueError('Original white-egret destination changed')
    return dict(root=root,template=dict(id=NPC,name=attrs['szName'],level=int(attrs['nLevel']),
        hp=(int(attrs['nINIT_HP']),int(attrs['nMAX_HP'])),camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude'])),
        # 同图原Transfer2154坐标作为离线落点，不声称原事件745引用了该Transfer。
        arrival=dict(map_id=MAP,x=int(transfer['PosX']),y=int(transfer['PosY']),z=0,layer=0,direction=0.))
