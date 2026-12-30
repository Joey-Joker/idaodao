"""按成就引用提取原拜访NPC定义和公共地图原点位。"""
from collections import Counter,defaultdict
import hashlib
import json
import mmap
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE.parent/'calendar')]
from achievement_catalog import event_requirements
from resources_build_npc_metadata import OPEN,resolve

targets={r['iAchvReqParam1'] for r in event_requirements()[31]}
index=json.loads((HERE.parent/'npc/npc_xml_definitions.json').read_bytes())
offsets=defaultdict(list)
for row in index['rows']:
    tid=int(row['attributes']['dwNpcID'])
    if tid in targets:offsets[tid].append(row['source_offset'])
definitions={}
with (CORE.parent/'server_build/out/tablebin_decomp.bin').open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as raw:
    for tid,positions in offsets.items():
        if len(positions)!=1:raise ValueError(('原拜访NPC定义不唯一',tid,positions))
        match=OPEN.match(raw,positions[0])
        if match is None:raise ValueError(('原NPC定义偏移失配',tid))
        opening=match[0]
        attributes=dict(ET.fromstring(opening[:-1].rstrip(b'/')+b'/>').attrib)
        definition,origins=resolve(attributes)
        definitions[tid]=dict(attributes=attributes,definition=definition,field_origins=origins,
                              offset=positions[0],sha256=hashlib.sha256(opening).hexdigest())
inventory=json.loads((HERE.parent/'world_mobs/source_inventory.json').read_bytes())
maps={}
spawns={}
for source in inventory['rows']:
    if source['name'] not in ('DesignerStats.xml','MonsterPointConfig.xml'):continue
    path=HERE.parent/'world_mobs'/source['file']
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('原地图点位文件已变化')
    if source['name']=='DesignerStats.xml':
        points=[dict(node.attrib) for node in ET.fromstring(raw).iter('DesignerItem')
                if int(node.get('NPCID','0')) in targets]
        if points:maps[source['map_id']]=dict(points=points,source=source)
    else:
        points=[dict(node.attrib) for node in ET.fromstring(re.sub(rb'\[([^\]]+)\]=',rb'\1=',raw)).iter('PointCfg')
                if int(node.get('TypeId','0')) in targets]
        if points:spawns[source['map_id']]=dict(points=points,source=source)
placed={int(p['NPCID'])for world in maps.values()for p in world['points']}
doc=dict(schema='original-achievement-npc-visits-v1',definitions=definitions,maps=maps,spawns=spawns,
         missing_definitions=sorted(targets-definitions.keys()),unplaced=sorted(targets-placed),
         metadata_resolver='static/calendar/resources_build_npc_metadata.py',
         metadata_evidence='static/calendar/resources_npc_metadata_catalog.json')
(HERE/'npc_visits.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print('definitions',len(definitions),'points',sum(len(m['points'])for m in maps.values()),'unplaced',doc['unplaced'])
print('types',Counter(d['definition']['type']for d in definitions.values()),'unresolved',
      {tid:[k for k,v in d['definition'].items()if v is None]for tid,d in definitions.items()if None in d['definition'].values()})
print('placement attributes',list(next(iter(maps.values()))['points'][0].items()))
print('hidden',[(tid,d['definition']['hide_condition'])for tid,d in definitions.items()if d['definition']['hide_condition']])
for field in ('AutoRespawn','IgnoreAutoRespawn','IsCinematicNPC','WeatherAction','DayTimeAction','TemplateFlag',
              'AlignedLayer','RespawnTimes','AutoGenFlag','DelayTime','FlockID'):
    print(field,Counter(p.get(field)for w in spawns.values()for p in w['points']))
