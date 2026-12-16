"""竹悠悠固定原模板/Born闭包；不解释未知Call14/Respawn21参数。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json,math,re,xml.etree.ElementTree as ET

ROOT=20200822
CORE=Path(__file__).resolve().parent
DIR=CORE/'static/mall/fashion_resources'
POLICY='LOCAL panda triad240cm;299900ms owner group;original templates/Born/space gates'
LEASE_MS=299900
SOURCES={
    'pendant_npc_birth_20261111.json':'ef96b6ccd1f594bad0eb8461d6ad3a8b40e66dfea9bd24e1d8480a25b5bf5bc2',
    'pendant_child_npc_birth_20261111.json':'c391cbd78af4f9c51ae1d31a9f0f0f720713522ada7ef121f3cf5944d6371f42',
    'c62a418f21b64bfc8f1b2cf24847d83c_pendant_birth_resources.json':'c04af9adf151d59359321fed437547f1396be295247d4c0ba98795faab322c40',
    'c62a418f21b64bfc8f1b2cf24847d83c_pendant_child_birth_resources.json':'3e71be7a42ed2718c98c5602c4bf20c4d38c7482bbade667f15f107cd15e0899'}


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books
    root=books()['rows'][ROOT]
    if(root['behaviorID']!=0 or root['costMP']!=0 or root['cdLength']!=180000
       or root['selection']['method']!=3 or root['selection']['modelType']!=2
       or root['selection']['distanceMax']!=700):raise ValueError('Original panda ground root changed')
    sources={}
    for name,wanted in SOURCES.items():
        raw=(DIR/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=wanted:raise ValueError('Original panda source changed: '+name)
        sources[name]=json.loads(raw)
    buffs={};skills={}
    for name in tuple(SOURCES)[2:]:
        source=sources[name]
        if not source['capture_complete']:raise ValueError('Incomplete original panda Born resources')
        for part in source['conditions']['parts']:
            for row in part['rows']:
                if row['param']!=0 or any(fn['frames']for fn in row['functions'].values()):
                    raise ValueError('Unexpected original panda Buff gameplay callback')
                buffs[row['id']]=row
        skills.update({r['id']:r for r in source['conditions']['skills']['rows']})
    router=skills[20200830]
    children=[int(op['arguments'][1]['value'])for f in router['functions']['LogicFunc']['frames']for op in f['operations']]
    if(router['behaviorID']!=0 or children!=[20186055,20186056,20186060]
       or any(op['operation_name']!='RespawnMonsterByTarget'or len(op['arguments'])!=21
              for f in router['functions']['LogicFunc']['frames']for op in f['operations'])):
        raise ValueError('Original panda child route changed')
    templates={}
    for name in tuple(SOURCES)[:2]:
        for row in sources[name]['rows']:
            raw=(DIR/f'pendant_npc_{row["id"]}.original.xml').read_bytes()
            if hashlib.sha256(raw).hexdigest()!=row['sha256']:raise ValueError('Original panda NPC XML changed')
            xml=ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',raw))
            attrs=xml.attrib
            actions=[dict(name=a.attrib['mName'],params=[p.attrib for p in a.iter('mParams')if'mName'in p.attrib])
                     for a in xml.iter('mAction')if'mName'in a.attrib]
            if actions!=row.get('born_actions',row.get('actions'))or int(attrs['dwNpcID'])!=row['id']:
                raise ValueError('Original panda Born XML mismatch')
            born=[]
            for action in actions:
                values=[p['mValue']for p in action['params']]
                if action['name']=='CastSkill':
                    if values!=['EventSource','EventSource','20200830','0','0']:raise ValueError('Original panda Born cast changed')
                elif action['name']=='AddBuff':
                    if(values[:2]!=['EventSource','EventSource']or values[3:]!=['299900','1','0','1','None']
                       or int(values[2])not in buffs):raise ValueError('Original panda Born Buff changed')
                    born.append(int(values[2]))
                else:raise ValueError('Unsupported original panda Born operation')
            templates[row['id']]=dict(id=row['id'],name=attrs['szName'],level=int(attrs['nLevel']),
                hp=(int(attrs['nINIT_HP']),int(attrs['nMAX_HP'])),camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']),buffs=tuple(born))
    if set(templates)!={20186052,20186053,20186054,*children}:raise ValueError('Incomplete original panda group templates')
    return dict(root=root,templates=templates,children=tuple(children),buffs=buffs)


def points(x,y,heading,layer):
    # 本地站位规则；不是对原21参数或布局prop坐标的解释。
    out=[dict(key='carrier',x=x,y=y,layer=layer,direction=heading)]
    for i in range(3):
        angle=heading+i*math.tau/3
        out.append(dict(key='panda'+str(i),x=round(x+240*math.cos(angle)),
            y=round(y+240*math.sin(angle)),layer=layer,direction=angle+math.pi))
    return out
