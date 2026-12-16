"""Bounded original-noon city NPC display, isolated from public-world services."""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,math,re,xml.etree.ElementTree as E
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_world_mob_runtime import actor_id

ROOT=Path(__file__).resolve().parent;POLICY='offline-shijing-original-noon-static-scenery-v1'
RADIUS=6000;MAX_VISIBLE=24
@lru_cache(maxsize=1)
def catalog():
    doc=json.loads((ROOT/'static/identity/city_scenery_sources.json').read_text('utf8'))
    if doc['policy']!=POLICY or doc['map_id']!=202618 or len(doc['rows'])>45:raise ValueError('city scenery source scope')
    for name,sha in doc['sources'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=sha:raise ValueError('city scenery original source changed')
    tables=json.loads((ROOT/'static/identity/city_sources.json').read_text('utf8'))['tables'];original={}
    for name in('ShiJingScheduleBaseTable','ShiJingScheduleSlotTable'):
        table=next(r for r in tables if r['name'].endswith('.'+name))
        raw=(ROOT/'static/identity/assassination_resources'/table['file']).read_bytes()
        original[name]={int(e.attrib['nID']):dict(e.attrib)for e in E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw)).iter()if e.get('nID')}
    npc_index={int(r['attributes']['dwNpcID']):r for r in json.loads((ROOT/'static/npc/npc_xml_definitions.json').read_text('utf8'))['rows']}
    seen=set()
    for row in doc['rows']:
        nid=row['npc_id'];definition=row['definition'];raw=bytes.fromhex(definition['raw'])
        if nid in seen or hashlib.sha256(raw).hexdigest()!=definition['sha256']:raise ValueError('city scenery own original NPC source')
        seen.add(nid);a=dict(E.fromstring(raw if raw.endswith(b'/>')else raw[:-1]+b'/>').attrib)
        if a!=definition['attributes']or int(a['dwNpcID'])!=nid or a['enumNpcType']!='ET_NPC':raise ValueError('city scenery NPC definition mismatch')
        indexed=npc_index.get(nid)
        if not indexed or indexed['source_offset']!=definition['source_offset']or any(a.get(k)!=v for k,v in indexed['attributes'].items()):raise ValueError('city scenery original NPC index mismatch')
        if(row['schedule']!=original['ShiJingScheduleBaseTable'][int(row['schedule']['nID'])]
            or row['slot']!=original['ShiJingScheduleSlotTable'][int(row['slot']['nID'])]):raise ValueError('city scenery normalized schedule source mismatch')
        if row['position']!=list(map(int,row['slot']['position'].split(';')))or row['position'][0]!=202618:raise ValueError('city scenery original schedule position')
    return doc

class CityScenery:
    def __init__(self,city):self.city=city;self.scope=None;self.pending=None;self.visible={};self.heights={};self.retry_at=0
    def close(self):
        packets=[build_npc_leave(r)for r in self.visible.values()];self.scope=None;self.pending=None;self.visible={};self.heights={};return packets
    def poll_replies(self):
        city=self.city
        try:
            scope=city._scope();sample=city._sample();scope.update(role=city.state['selected'],layer=sample['position'][3])
            if not scope['role']:raise ValueError('city scenery requires actual selected role')
        except ValueError:return self.close()
        packets=[]
        if self.scope!=scope:packets+=self.close();self.scope=scope
        nearby=[];pos=sample['physical_position']
        for row in catalog()['rows']:
            if row['npc_id']==scope['role']:continue
            p=row['position'];distance=(p[1]-pos[0])**2+(p[2]-pos[1])**2
            if distance<=RADIUS**2:nearby.append((distance,row))
        nearby.sort(key=lambda v:(v[0],v[1]['npc_id']));wanted={str(r['npc_id']):r for _,r in nearby[:MAX_VISIBLE]}
        for key,rid in list(self.visible.items()):
            if key not in wanted:packets.append(build_npc_leave(rid));del self.visible[key]
        if self.pending:
            answer=city.terrain.take(self.pending);self.pending=None if answer is not None else self.pending
            if answer is not None:
                if(answer.get('scene')==scope['scene']and ('actor'not in answer or answer['actor']==str(scope['owner']))
                    and ('map_id'not in answer or answer['map_id']==scope['map_id'])):
                    for row in answer.get('points',[]):
                        source=next((r for r in catalog()['rows']if str(r['npc_id'])==row.get('key')),None)
                        if(source is not None and row.get('ok')is True and row.get('x')==source['position'][1]and row.get('y')==source['position'][2]
                            and type(row.get('wire_z'))is int and type(row.get('physical_z'))in(int,float)and math.isfinite(row['physical_z'])):
                            self.heights[row['key']]=row
                self.retry_at=city.mono()+2
        for key,row in wanted.items():
            if key in self.visible or key not in self.heights:continue
            p=row['position'];g=self.heights[key];a=row['definition']['attributes']
            rid=actor_id(scope['scene'],202618,f"city-noon:{scope['owner']}:{key}",1)
            packet=build_npc_spawn(NpcSpawn(rid,row['npc_id'],p[1],p[2],g['wire_z'],layer=scope['layer'],
                name=a['szName'],level=int(a['nLevel']),instance_id=row['npc_id'],hp=(int(a['nMAX_HP']),)*2,camp=10,nature=5))
            packets.append(packet);self.visible[key]=rid
            city.h.emit('identity_city_scenery_spawned',policy=POLICY,target=rid,template=row['npc_id'],
                source_schedule=int(row['schedule']['nID']),source_slot=int(row['slot']['nID']),menu='not-invented',relationship='not-granted')
        missing=[dict(key=k,x=r['position'][1],y=r['position'][2],layer=scope['layer'])for k,r in wanted.items()if k not in self.heights]
        if missing and not self.pending and city.mono()>=self.retry_at:
            self.pending=city.terrain.request(scope['scene'],scope['owner'],202618,missing,sample['position'][2])
            if not self.pending:self.retry_at=city.mono()+2
        return packets
