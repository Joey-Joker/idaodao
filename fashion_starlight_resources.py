"""流星初许原动作/性别子/NPC出生闭包。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json,struct,xml.etree.ElementTree as ET

ROOT=20200741
NPC=20186049
BUFF=400866
# 缺失原实体TTL时采用的有限本地窗口，不解释Respawn21的38参数单位。
LEASE_MS=38000
POLICY='LOCAL starlight child at original chant end;38s emitter;zero Born Buff until entity removal'
DIR=Path(__file__).resolve().parent/'static/mall/fashion_resources'
SOURCES={'starlight_family_facts_20261112.json':'366ab087e5ef57150926178b801a405aab9947ed69234f4d04fbc7eda27352f4',
    'starlight_npc_birth_20261112.json':'46326aa9f5ca52c97af23ff93bc7188677c3a85f966c80353644b266d116be72',
    'starlight_birth_buff400866_facts_20261112.json':'0e3afa2463d50d3f247331cb0364b08ed81f98e919df72271d02c3583b885db2'}


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books
    data={}
    for name,want in SOURCES.items():
        raw=(DIR/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=want:raise ValueError('Original starlight source changed: '+name)
        data[name]=json.loads(raw)
    root=books()['rows'][ROOT]
    if(root['behaviorID']!=ROOT or root['costMP']!=0 or root['cdLength']!=10000
       or root['selection']['method']!=5 or root['selection']['identity']!=4):raise ValueError('Original starlight root changed')
    children=[]
    for sid,length in((20200790,6500),(20200791,6500),(20200792,2890)):
        row=books()['rows'][sid];ms=struct.unpack('<f',struct.pack('<I',row['words'][23]))[0]
        ops=[o for f in row['functions']['LogicFunc']['frames']for o in f['operations']]
        if(row['behaviorID']!=0 or row['words'][21]!=1 or ms!=length or len(ops)!=1
           or ops[0]['operation_name']!='RespawnMonsterByTarget'
           or [a['value']for a in ops[0]['arguments']]!=['EventSource',str(NPC),'8','1','38','EventSource','0','EventSource','0','-1','0','-1','-1','-1','0','0','EventSource','0','0','EventTarget','0']):
            raise ValueError('Original starlight gender child changed')
        children.append((sid,int(ms)))
    source=data['starlight_npc_birth_20261112.json']['row'];raw=(DIR/'starlight_npc_20186049.original.xml').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('Original starlight NPC XML changed')
    attrs=ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')).attrib
    if attrs['dwNpcID']!=str(NPC)or attrs['iAvatarID']!='90003095':raise ValueError('Original starlight carrier changed')
    original=data['starlight_birth_buff400866_facts_20261112.json'];buff=original['definition']
    if(buff['id']!=BUFF or buff['behavior']!=BUFF or buff['param']!=0
       or any(f['frames']for f in buff['functions'].values())):raise ValueError('Original starlight Born Buff changed')
    return dict(root=root,children=tuple(children),template=dict(id=NPC,name=attrs['szName'],level=int(attrs['nLevel']),
        hp=(int(attrs['nINIT_HP']),int(attrs['nMAX_HP'])),camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude'])))
