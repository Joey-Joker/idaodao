"""Pure original wilderness spawn descriptors. No actor or role-state mutation.

Build reads exact retained MonsterPointConfig and NPC XML source offsets.
Runtime consumers must verify current native definitions before spawning and
apply their declared local player relationship policy without changing camp.
"""
from pathlib import Path
from functools import lru_cache
import argparse,collections,copy,hashlib,json,math,mmap,os,re,struct,sys,tempfile,xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
PATH=HERE/'catalog.json'
OPEN=re.compile(rb'<mNpcProperty\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>')
COMBAT_TYPES={'ET_NORMAL':2,'ET_ELITE':3}
INITIAL_NATIVE_CAPTURE=HERE.parent/'feature_resources/runtime_20261101_031908/items.jsonl'
ADDITIONAL_NATIVE_CAPTURE=HERE.parent/'feature_resources/runtime_20261101_032342/items.jsonl'

def xml(data):return ET.fromstring(re.sub(rb'\[([^\]]+)\]=',rb'\1=',data))
def sha(data):return hashlib.sha256(data).hexdigest()
def atomic_json(path,doc):
    path=Path(path)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,prefix=path.name+'.',suffix='.tmp',delete=False) as f:
        json.dump(doc,f,ensure_ascii=False,indent=2);name=f.name
    os.replace(name,path)
def integer(a,key,default=None):
    value=a.get(key,default)
    return int(value) if value is not None else None

class WorldMobCatalog:
    def __init__(self,path=PATH):
        doc=json.loads(Path(path).read_text(encoding='utf-8'))
        if doc.get('schema')!='original-wilderness-mob-catalog' or doc.get('version')!=1:raise ValueError('World mob catalog schema')
        self._maps=doc['maps'];self.coverage=copy.deepcopy(doc['coverage'])
        for mid,scene in self._maps.items():
            if str(scene['map_id'])!=mid:raise ValueError('Map identity')
            seen=set()
            for p in scene['points']:
                if p['point_id'] in seen:raise ValueError('Duplicate spawn identity')
                seen.add(p['point_id'])
                d=scene['definitions'][p['definition_key']]
                if d['template_id']!=p['template_id'] or d['hp']<=0 or d['attribute_template_id']!=0:raise ValueError('Unresolved NPC identity/HP')
                if d['type_symbol'] not in COMBAT_TYPES or d['camp'] not in (9,11):raise ValueError('Noncombat/service NPC')
                if p['layer']!=0:raise ValueError('Unresolved terrain layer')
                if d.get('spawn_allowed'):
                    n=d.get('native_definition',{})
                    if not d['native_verified'] or n.get('selectable')!=1 or n.get('hide_condition')!='':raise ValueError('Unverified native spawn predicate')

    def map(self,map_id):
        if type(map_id) is not int:raise ValueError('Map ID must be integer')
        scene=self._maps.get(str(map_id))
        return copy.deepcopy(scene) if scene is not None else None

    def map_ids(self):return sorted(int(v) for v in self._maps)

@lru_cache(maxsize=1)
def catalog():return WorldMobCatalog()

def verify_native(doc,snapshot):
    snapshot=Path(snapshot);raw=snapshot.read_bytes();events=[json.loads(line).get('payload',{}) for line in raw.splitlines() if line.strip()]
    done=next((p for p in events if p.get('kind')=='world_mob_combined_done'),None)
    head=next((p for p in events if p.get('kind')=='world_mob_npc_header'),None)
    end=next((p for p in events if p.get('kind')=='world_mob_npc_done'),None)
    rows=[r for p in events if p.get('kind')=='world_mob_npc_batch' for r in p['rows']]
    if not done or not done.get('ok') or not head or head['stride']!=0x288 or not end or end['missing'] or len(rows)!=end['count'] or len(rows)!=end['requested_count']:raise ValueError('Incomplete native NPC verification')
    native={r['id']:r for r in rows}
    if len(native)!=len(rows):raise ValueError('Duplicate native IDs')
    source={'path':str(snapshot),'sha256':sha(raw),'row_stride':head['stride'],'table_count':head['count'],'captured_count':len(rows)}
    identity=snapshot.with_name('identity.json')
    if identity.exists():source.update(identity_file=str(identity),identity_sha256=sha(identity.read_bytes()))
    report=[]
    for scene in doc['maps'].values():
        for d in scene['definitions'].values():
            n=native.get(d['template_id'])
            if n is None:continue
            native_raw=bytes.fromhex(n['raw_hex'])
            if len(native_raw)!=0x288:raise ValueError('Native raw row bounds')
            for key,off in [('id',0),('level',0x24),('attribute_template_id',0x28),('type',0x30),('avatar_id',0xc4)]:
                if struct.unpack_from('<I',native_raw,off)[0]!=n[key]:raise ValueError('Native raw/field mismatch '+key)
            if native_raw[0x27c]!=n['selectable']:raise ValueError('Native selectable/raw mismatch')
            diff={k:[d.get(k),n.get(k)] for k in ('symbol','name','type','avatar_id','level','attribute_template_id') if d.get(k)!=n.get(k)}
            issues=[]
            if diff:issues.append('native_identity_or_attribute_template_mismatch')
            if n['selectable']!=1:issues.append('native_not_selectable')
            if n['hide_condition']:issues.append('native_hide_condition_requires_quest_or_phase')
            if not isinstance(n['hide_condition'],str):issues.append('native_hide_condition_unreadable')
            if not n['avatar_id']:issues.append('native_missing_avatar')
            d.update(native_verified=not bool(diff),native_definition=n,native_verification_source=source,spawn_allowed=not bool(issues),native_spawn_exclusions=issues)
            report.append({'template_id':d['template_id'],'map_id':scene['map_id'],'identity_matches':not bool(diff),'spawn_allowed':not bool(issues),'differences':diff,'exclusions':issues})
        retained=[]
        for point in scene['points']:
            d=scene['definitions'][point['definition_key']]
            if d.get('native_verified') and not d.get('spawn_allowed'):
                scene['excluded'].append({'point_id':point['point_id'],'template_id':point['template_id'],'name':d['name'],'reasons':d['native_spawn_exclusions'],'native_source':source})
                for reason in d['native_spawn_exclusions']:scene['exclusion_counts'][reason]=scene['exclusion_counts'].get(reason,0)+1
            else:retained.append(point)
        scene['points']=retained
    doc.setdefault('native_validation_sources',[]).append(source)
    return report

def build(destination=PATH,native_snapshots=None):
    inventory_path=HERE/'source_inventory.json'
    inventory=json.loads(inventory_path.read_text(encoding='utf-8'))
    index_path=HERE.parent/'npc/npc_xml_definitions.json'
    index=json.loads(index_path.read_text(encoding='utf-8'))
    byid=collections.defaultdict(list)
    for r in index['rows']:byid[integer(r['attributes'],'dwNpcID')].append(r)
    camps_path=HERE.parent/'npc/original_camp_resources.json'
    camps=json.loads(camps_path.read_text(encoding='utf-8'))
    actions={int(r['m_dwID']):r for r in camps['camp_actions']}
    camp_symbols={int(r['id']):r['idName'] for r in camps['prestige_camps']}
    service_points=collections.defaultdict(set)
    for rel in ('npc/jiuhua_world_npcs.json','dungeons/jiangnan_entry_world_npcs.json','dungeons/yanyun_entry_world_npcs.json'):
        p=HERE.parent/rel
        if p.exists():
            doc=json.loads(p.read_text(encoding='utf-8'))
            service_points[doc['map_id']].update(int(r['instance_id']) for r in doc['npcs'])
    result={};summary=[];definition_cache={};raw_sources={}
    with Path(index['source']).open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        def definition(entry):
            off=entry['source_offset']
            if off not in definition_cache:
                match=OPEN.match(mm[off:off+100000])
                if not match:raise ValueError('NPC XML opening bounds')
                raw=match.group();a=dict(xml(raw[:-1].rstrip(b'/')+b'/>').attrib)
                definition_cache[off]=(a,sha(raw),len(raw))
            return definition_cache[off]
        for source in inventory['rows']:
            if source['name']!='MonsterPointConfig.xml' or source.get('map_type')!=1 or not source.get('is_open'):continue
            mid=source['map_id'];data=(HERE/source['file']).read_bytes()
            if sha(data)!=source['sha256']:raise ValueError('Placement source digest')
            points=[];definitions={};excluded=[];counts=collections.Counter()
            original=[dict(p.attrib) for p in xml(data).iter('PointCfg') if 'TypeId' in p.attrib]
            instance_counts=collections.Counter(integer(p,'InstanceID') for p in original)
            for p in original:
                tid=integer(p,'TypeId');pid=integer(p,'InstanceID');reasons=[]
                if instance_counts[pid]!=1:reasons.append('duplicate_original_instance_id')
                if p.get('mIsEntity')!='false':reasons.append('entity_not_npc')
                matches=byid.get(tid,[]);symbol=p.get('C_BaseInstanceName','').strip()
                exact=[r for r in matches if r['attributes'].get('dwNpcIDName','').strip()==symbol]
                if len(exact)==1:matches=exact
                if len(matches)!=1:
                    reasons.append('npc_xml_missing_or_ambiguous');a={}
                else:a,digest,length=definition(matches[0])
                if a and symbol and a.get('dwNpcIDName','').strip()!=symbol:reasons.append('placement_symbol_mismatch')
                if a.get('enumNpcType') not in COMBAT_TYPES:reasons.append('not_normal_or_elite')
                if a.get('bFighting','').upper() not in ('TRUE','1'):reasons.append('native_not_fighting')
                if p.get('AutoRespawn')!='1' or p.get('IgnoreAutoRespawn')!='false':reasons.append('not_unconditional_auto_spawn')
                if p.get('IsCinematicNPC')!='false':reasons.append('cinematic')
                if p.get('WeatherAction')!='E_RWA_NONE' or p.get('DayTimeAction')!='E_RWA_NONE':reasons.append('weather_or_daytime_rule')
                for key in ('FlockID','TemplateFlockID','AutoGenFlag','DelayTime','RespawnSecAdjust','TemplateOffsetX','TemplateOffsetY'):
                    if integer(p,key,0)!=0:reasons.append('unrestored_'+key)
                if p.get('TemplateFlag','None')!='None' or p.get('RandomDesc',''):reasons.append('template_or_random_rule')
                if integer(p,'AlignedLayer',0)!=0:reasons.append('unsupported_nonzero_layer')
                if integer(p,'RespawnTimes',0)!=0:reasons.append('finite_respawn_count')
                if integer(p,'LRange',1)!=1 or integer(p,'LWidth',0)!=0 or integer(p,'LHeight',0)!=0:reasons.append('spawn_area_distribution')
                if p.get('EnableRH','false')!='false':reasons.append('spawn_region_height_rule')
                if integer(a,'dwClickEvent',0)!=0:reasons.append('interactive_actor')
                if integer(a,'nTmplID',0)!=0:reasons.append('unrestored_attribute_template')
                try:hp=integer(a,'nMAX_HP',0)
                except (ValueError,TypeError):hp=0
                if not 0<hp<2**31:reasons.append('missing_direct_positive_hp')
                camp=integer(a,'dwGang',-1);nature=integer(a,'dwAttitude',-1)
                if camp not in (9,11):reasons.append('not_original_enemy_force')
                if nature not in actions or actions[nature]['m_dwHate']!='E_CA_ATTACK':reasons.append('original_nature_cannot_attack_at_hate')
                if pid in service_points[mid]:reasons.append('existing_service_instance')
                if reasons:
                    for reason in set(reasons):counts[reason]+=1
                    excluded.append({'point_id':pid,'template_id':tid,'name':a.get('szName'),'reasons':sorted(set(reasons))})
                    continue
                key=f'{tid}:{matches[0]["source_offset"]}'
                d={'template_id':tid,'id':tid,'name':a['szName'],'title':a.get('szTitle',''),'symbol':a['dwNpcIDName'],
                   'type':COMBAT_TYPES[a['enumNpcType']],'type_symbol':a['enumNpcType'],'level':integer(a,'nLevel'),
                   'hp':hp,'camp':camp,'nature':nature,'camp_symbol':camp_symbols[camp],'nature_symbol':actions[nature]['m_dwIDName'],
                   'avatar_id':integer(a,'iAvatarID',0),'attribute_template_id':0,'attributes':a,
                   'original_definition':{'source_offset':matches[0]['source_offset'],'source':index['source'],'opening_sha256':digest,'opening_bytes':length,'attributes':a},
                   'native_verified':False,'spawn_allowed':False,'native_verification_required':['symbol','name','type','avatar_id','attribute_template_id','selectable','hide_condition'],
                   'relationship_policy':'Original camp/nature retained; local player relation HATE is caller policy, not original NPC resource.'}
                definitions[key]=d
                degrees=float(p['Direction']);seconds=integer(p,'RespawnSec',0)
                points.append({'point_id':pid,'instance_id':pid,'template_id':tid,'definition_key':key,
                    'x':integer(p,'PosX'),'y':integer(p,'PosY'),'z':integer(p,'PosZ'),'layer':integer(p,'AlignedLayer',0),
                    'heading':degrees,'heading_degrees':degrees,'heading_radians':math.radians(degrees),
                    'respawn_seconds':seconds if seconds>0 else None,'auto_respawn':True,
                    'path_id':integer(p,'PathID',0),'ai_id':integer(p,'AIID',0),'original_placement':p})
            result[str(mid)]={'map_id':mid,'map_name':source['map_name'],'points':points,'definitions':definitions,
                'source':source,'excluded':excluded,'source_point_count':len(original),'exclusion_counts':dict(counts),
                'heading_unit':'degrees; heading_radians provided explicitly','height_policy':'Original editor PosZ is retained; runtime native terrain must resolve ground height.'}
            summary.append({'map_id':mid,'name':source['map_name'],'source_points':len(original),'eligible_points':len(points),'eligible_templates':len(definitions),'exclusion_counts':dict(counts)})
    doc={'schema':'original-wilderness-mob-catalog','version':1,'maps':result,
        'coverage':{'maps':summary,'mapconfig_source':inventory['mapconfig_source'],'mapconfig_sha256':inventory['mapconfig_sha256'],
                    'npc_index_source':str(index_path),'npc_index_sha256':sha(index_path.read_bytes()),'npc_source':index['source'],'npc_source_bytes':index['source_bytes'],
                    'camp_source_sha256':sha(camps_path.read_bytes()),'mapconfig_total_rows':inventory['mapconfig_rows'],'wild_maps':inventory['wild_maps'],
                    'missing_monster_point_sources':[r for r in inventory['wild_maps'] if str(r['map_id']) not in result],
                    'gaps':['Only exact current MapConfig WILD1/isOpen rows are considered; missing original package paths remain explicit.',
                        'Current native NpcTable identity/selectability/hidden-condition validation is required before runtime actors are emitted.',
                        'Attribute-template inheritance, trigger/group/weather/time spawns, random regions, nonzero layers and bosses remain excluded.',
                        'AI and path IDs are retained; no complete AI/path interpreter or original drop/reward scheduler is claimed.']}}
    validation=[]
    if native_snapshots is None:native_snapshots=[p for p in (INITIAL_NATIVE_CAPTURE,ADDITIONAL_NATIVE_CAPTURE) if p.exists()]
    for capture in native_snapshots:validation.extend(verify_native(doc,capture))
    for entry in summary:
        scene=result[str(entry['map_id'])];entry['eligible_points']=len(scene['points']);entry['exclusion_counts']=scene['exclusion_counts'];entry['native_verified_points']=sum(scene['definitions'][p['definition_key']]['spawn_allowed'] for p in scene['points']);entry['native_verified_templates']=sum(d['spawn_allowed'] for d in scene['definitions'].values())
    requests={mid:sorted({p['template_id'] for p in row['points'] if not row['definitions'][p['definition_key']]['native_verified']}) for mid,row in result.items()}
    atomic_json(destination,doc)
    atomic_json(HERE/'native_definition_request.json',{'map_ids':requests,'ids':sorted({tid for ids in requests.values() for tid in ids})})
    atomic_json(HERE/'native_validation.json',{'sources':doc.get('native_validation_sources',[]),'rows':validation})
    print(json.dumps({'maps_with_sources':len(result),'wild_maps':len(inventory['wild_maps']),
        'points':sum(len(s['points']) for s in result.values()),'verified_points':sum(e['native_verified_points'] for e in summary),
        'nonempty_maps':[{k:e[k] for k in ('map_id','name','eligible_points','native_verified_points')} for e in summary if e['eligible_points']],
        'extra_native_definition_ids':len({tid for ids in requests.values() for tid in ids}),'native_capture_rows':len(validation)},ensure_ascii=False,indent=2))
    return doc

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--native-capture',type=Path,action='append');args=parser.parse_args();build(native_snapshots=args.native_capture)
