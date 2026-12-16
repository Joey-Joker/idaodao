"""Normalize owned Music/driver evidence; retain original capture unchanged."""
from pathlib import Path
import sys,json,hashlib,struct
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
import identity_performance as performance
from identity_music import SYLLABLE_ENUM
PATH=HERE/'activity_resources_20261101_140026.json'

def compact(expression):
 return [dict(conditions=[dict(name=t['operation_name'],arguments=[a['value']for a in t.get('arguments',[])])for t in frame['conditions']],
              operations=[dict(name=t['operation_name'],arguments=[a['value']for a in t.get('arguments',[])])for t in frame['operations']])
         for frame in expression.get('frames',[])]

def main():
 raw_source=PATH.read_bytes();doc=json.loads(raw_source);snapshot=doc['snapshot'];music=snapshot['music'];skills=snapshot['music_skills']
 if doc['read_only']is not True or doc['method']!='ReadProcessMemory'or doc['session']!='e576b421ca37464988869c88286d5a57':raise ValueError('owned source guard')
 if music['missing_music']or music['missing_buffs']or music['expression_errors']:raise ValueError('music capture incomplete')
 normalized=[];seen=set()
 offsets={'Rhythm_buff':0x54,'Rhythm_partner_buff':0x58,'Qin_num':0x5c,'Xiao_num':0x60,
          'Max_proficiency':0x64,'Add_proficiency':0x68,'Cd_sec':0x6c,'Quyi_cost':0x70}
 for row in music['music_rows']:
  raw=bytes.fromhex(row['raw']);sid=row['id'];original=performance.original_song(sid)
  if len(raw)!=0xc8 or struct.unpack_from('<I',raw,0x20)[0]!=sid or sid in seen or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']:raise ValueError('original Music row identity/hash')
  seen.add(sid);values={name:struct.unpack_from('<i',raw,off)[0]for name,off in offsets.items()}
  values['Rhythm_time']=struct.unpack_from('<f',raw,0x50)[0]
  for name,value in values.items():
   if float(original.get(name,'0'))!=value:raise ValueError(f'original Music XML/runtime mismatch {sid}:{name}')
  expected=[[SYLLABLE_ENUM[n]for n in phrase]for phrase in original['prelude']]
  if expected!=row['prelude_enums']:raise ValueError('original music prelude mismatch')
  normalized.append(dict(id=sid,name=original['Name'],raw_sha256=row['raw_sha256'],fields=values,
   prelude_enums=expected,raw=raw.hex(),runtime_equivalence_verified=True))
 if seen!=set(range(1,18)):raise ValueError('exact original17 songs')
 drivers=[]
 expected=[dict(conditions=[dict(name='IsEventSkillAttrib',arguments=['Category','71']),dict(name='IsEventSkillAttrib',arguments=['Category','9']),
   dict(name='Or',arguments=[]),dict(name='Not',arguments=[])],operations=[dict(name='BlockEvent',arguments=['All'])])]
 for row in music['buff_rows']:
  raw=bytes.fromhex(row['raw']);bid=row['id']
  if len(raw)!=0xc0 or struct.unpack_from('<I',raw)[0]!=bid or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']:raise ValueError('original Buff identity/hash')
  if row['behavior_id']!=0 or struct.unpack_from('<I',raw,0x70)[0]!=bid:raise ValueError('original driver identity/group')
  functions={name:compact(f)for name,f in row['functions'].items()}
  if functions.pop('SkillOutFunc')!=expected or any(functions.values()):raise ValueError('unhandled original driver effect')
  drivers.append(dict(id=bid,group=bid,name=row['name'],description=row['description'],raw=raw.hex(),raw_sha256=row['raw_sha256'],
    classification='driver_skill_event_filter_only',skill_out=expected,benefit_stat_source=None,
    show=bool(raw[0xb0]),behavior_id=0,server_lifetime_ms=None,benefit_range=None))
 if {r['id']for r in drivers}!=set(range(340001,340016)):raise ValueError('exact original15 drivers')
 identity_source=json.loads((HERE/'skill_effects.json').read_bytes())['source']
 out=dict(schema='original-music-runtime-driver-audit-v1',source=dict(file=str(PATH.relative_to(CORE)),sha256=hashlib.sha256(raw_source).hexdigest(),
   session=doc['session'],actor=doc['actor'],map_id=doc['request']['map_id'],exe_sha256=doc['exe_sha256']),
   xml_source=performance.catalog()['source'],songs={str(r['id']):r for r in normalized},drivers={str(r['id']):r for r in drivers},
   same_number_skilldata=dict(rows=[dict(id=r['id'],group_id=r['group_at8'],rank=r['rank'],raw_sha256=r['raw_sha256'],
       functions={name:compact(v)for name,v in r.get('functions',{}).items()})for r in skills['rows']],missing=skills['missing'],
       relationship_to_music='no recovered reference; numeric equality is not a semantic alias'),
   derived_field_correction=dict(source_untouched=True,old_captured_qin_num_offset='0x58 (actually Rhythm_partner_buff)',
      old_captured_xiao_num_offset='0x5c (actually Qin_num)',correct_qin_num_offset='0x5c',correct_xiao_num_offset='0x60',
      evidence='4B16372 reflection Rhythm_partner_buff;4B16436 Qin_num;18E563B/18E5648 consumer+5C/+60'),
   effect_chain=dict(source=identity_source,
    aftersound=[dict(skill=2140000,condition=dict(kind='Group',value=group),cast_skill=child)for group,child in((340016,3000001),(340022,3000007),(340023,3000008))],
    performance_posture=dict(skill=2149001,buff_check=dict(kind='ID',value=340088),cast_skill=2149101,
      cast_delays_ms=[2000,20],add_buff=dict(kind='ID',value=340089,lifetimes_ms=[2050,50])),
    not_captured=dict(buff_groups=[340016,340022,340023],buff_ids=[340088,340089],child_skill_literals=[3000001,3000007,3000008,2149101])),
   status=dict(score_playback=True,score_proficiency=True,original_gain_formula_recovered=False,
      driver_buff_is_stat_buff=False,benefit_support='unrecovered_effect_definitions',
      gaps=['effect Buff/stat formula','benefit duration','benefit target/range','aftersound child skills','posture child skill']))
 (HERE/'music_runtime_resources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
 print('original songs',len(normalized),'driver-only Buffs',len(drivers),'gain recovered',False)
if __name__=='__main__':main()
