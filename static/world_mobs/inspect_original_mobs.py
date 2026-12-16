from pathlib import Path
import collections,json,mmap,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
def xml(data):return ET.fromstring(re.sub(rb'\[([^\]]+)\]=',rb'\1=',data))

def main():
    inv=json.loads((HERE/'source_inventory.json').read_text(encoding='utf-8'))
    index=json.loads((HERE.parent/'npc/npc_xml_definitions.json').read_text(encoding='utf-8'))
    byid=collections.defaultdict(list)
    for r in index['rows']:byid[int(r['attributes']['dwNpcID'])].append(r)
    report=[]
    with Path(index['source']).open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        for source in inv['rows']:
            if source['name']!='MonsterPointConfig.xml':continue
            points=[dict(p.attrib) for p in xml((HERE/source['file']).read_bytes()).iter('PointCfg') if 'TypeId' in p.attrib]
            selected=[];counts=collections.Counter();fields=collections.defaultdict(collections.Counter)
            for p in points:
                tid=int(p['TypeId']);matches=byid.get(tid,[])
                if len(matches)!=1:counts['definition_missing_or_ambiguous']+=1;continue
                off=matches[0]['source_offset'];m=re.match(rb'<mNpcProperty\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>',mm[off:off+100000])
                if not m:raise ValueError(off)
                a=xml(m.group()[:-1].rstrip(b'/')+b'/>').attrib
                if a.get('enumNpcType') not in ('ET_NORMAL','ET_ELITE'):continue
                counts['normal_elite']+=1
                for k in ('mIsEntity','AutoRespawn','RespawnSec','WeatherAction','DayTimeAction','FlockID','IsCinematicNPC','RandomDesc','IgnoreAutoRespawn','DelayTime','AlignedLayer','TemplateFlag','TemplateFlockID'):
                    fields[k][p.get(k,'<absent>')]+=1
                for k in ('dwGang','dwAttitude','nMAX_HP','nTmplID','bNpcSelectable','bUseActorHp','HideCondition','bShowNamePanel'):
                    fields['npc.'+k][a.get(k,'<absent>')]+=1
                if source['map_id']==10011 and p.get('AutoRespawn')=='1' and p.get('mIsEntity')=='false' and len(selected)<12:
                    selected.append({'point':p,'npc':a,'npc_source_offset':off})
            report.append({'map_id':source['map_id'],'name':source['map_name'],'points':len(points),'counts':dict(counts),'fields':{k:dict(v) for k,v in fields.items()},'samples':selected})
    (HERE/'placement_definition_inspection.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([{k:v for k,v in r.items() if k not in ('samples',)} for r in report],ensure_ascii=False,indent=2))
    print(json.dumps(report[[r['map_id'] for r in report].index(10011)]['samples'][:2],ensure_ascii=False,indent=2))
if __name__=='__main__':main()
