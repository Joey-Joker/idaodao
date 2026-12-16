"""Classify two complete fixed RPM captures, offline only; no native calls."""
from pathlib import Path
import hashlib,json,math,struct
HERE=Path(__file__).resolve().parent
TOKEN='f885eed33a044a09b05394f800e79e86'
BATCHES=('later_basic_motion','gaibang_transition_phases')
CAPTURE_SHA={
 'later_basic_motion':'0a39f03e834e6edb1322286d5e9565c4887c3d2a959b3d94ce1454d570392b5a',
 'gaibang_transition_phases':'3d468851f796f4a0b827cba303692d937344a9194a8c1824c6af412389b0b0e0'}
ROOTS={18101301:(0,18101001),18101401:(0,18101001),16105201:(1,16105001),16105301:(1,16105001),
 17100201:(5,17100001),17100301:(5,17100001),13118101:(3,13118001),13118201:(3,13118001),
 13118401:(3,13118001),13118301:(3,13118001),13118501:(3,13118001),
 11001101:(6,11001001),11001201:(6,11001001),11001301:(6,11001001)}
POSTPONE_CHANT={16105301:300,11001301:500}

def classify(row):
 raw=bytes.fromhex(row['raw_fullskill_hex']);cast_type=struct.unpack_from('<I',raw,0x54)[0];cast_ms=struct.unpack_from('<f',raw,0x5c)[0]
 expected_usage=2 if row['skill']in POSTPONE_CHANT else 1
 if row['skill']in POSTPONE_CHANT and(cast_type!=2 or cast_ms!=POSTPONE_CHANT[row['skill']]):raise ValueError('Exact source-bound postponed phase required')
 cases=[];all_types=[]
 for el in row['elements']:
  for g in el['groups']:
   for st in g['strikes']:
    for c in st['cases']:
     all_types.extend(dict(type=e['type'],rtti=e['rtti']['rtti_name'])for e in c['events'])
     if el['usage']==expected_usage and g['name']=='attacker'and st['strike_type']==0 and c['case_type']==0:
      cases.append((el,st,c))
 result=dict(skill=row['skill'],behavior=row['behavior'],career=ROOTS[row['skill']][0],root=ROOTS[row['skill']][1],
  group=row['group'],direction=row['direction'],direction_offset=row['direction_offset'],cast_type=cast_type,cast_ms=cast_ms,
  phase='open_alternate_chant'if expected_usage==2 else'default',routine='0x21'if expected_usage==2 else'0x101',
  event_classes=[dict(type=t,rtti=n)for t,n in sorted({(e['type'],e['rtti'])for e in all_types})])
 if not cases:
  result.update(status='NO_MATCHING_CASTER_CASE_CAPTURED',distance=None,meaning='Not evidence of zero motion or an automatic transition.')
  return result
 if len(cases)!=1 or row['direction']not in(1,2)or row['direction_offset']!=0:raise ValueError('One exact plain caster phase required')
 el,st,c=cases[0];movement=[e for e in c['events']if e['type']in(3,5,6,80)]
 if not movement or any(e['type']!=3 or e['enabled']!=1 or e['rtti']['rtti_name']!='.?AUstMoveBehavior@@'for e in movement):raise ValueError('Only exact enabled type3 caster motion supported')
 if len(c['movement_groups'])!=1 or c['movement_groups'][0]['type']!=0:raise ValueError('Exactly one native group0 required')
 selected=[e for e in movement if abs(e['signed_length'])>=.001]
 if [e['address']for e in selected]!=c['movement_groups'][0]['members']:raise ValueError('Original native signed member order mismatch')
 total=0.
 for e in selected:
  if not all(math.isfinite(e[k])for k in('signed_length','duration','left_time')):raise ValueError('Finite native typed values required')
  total=struct.unpack('<f',struct.pack('<f',total+e['signed_length']))[0]
 if total!=c['movement_groups'][0]['signed_length']:raise ValueError('Original native float32 ADDSS distance mismatch')
 result.update(status='PROVED_SINGLE_SIGNED_GROUND_GROUP',distance=total,usage=el['usage'],signature=el['signature'],
  strike_time=st['time'],segments=movement,native_group=c['movement_groups'][0],
  path_points=2,endpoint_z='unchanged',group_zero_threshold=.001,unknown_other_event_bodies=True)
 return result

def build():
 sources=[];rows=[]
 for batch in BATCHES:
  p=HERE/(TOKEN+'_basic_motion_'+batch+'.json');raw=p.read_bytes()
  if hashlib.sha256(raw).hexdigest()!=CAPTURE_SHA[batch]:raise ValueError('Exact immutable original capture SHA256 required')
  doc=json.loads(raw);data=doc['resources']
  if p.with_suffix('.error.json').exists()or not doc['capture_complete']or not data['stable']or data['truncated']or data['missing_skills']or data['missing_behaviors']:raise ValueError('Complete immutable capture without error required')
  if len(doc['native_lookup_code_guards'])!=17 or len(doc['native_behavior_code_guards'])!=3:raise ValueError('Original17+3 code guards required')
  if not doc['read_only']or not 0<doc['bytes_read']<=1048576 or not 0<=doc['rpm_elapsed_seconds']<=10:raise ValueError('Exact bounded original capture required')
  sources.append(dict(path=p.name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),batch=batch))
  rows.extend(classify(r)for r in data['rows'])
 return dict(schema='source-bound-basic-later-motion-20261102-v1',offline_only=True,sources=sources,rows=rows,
  gaibang_schedule=dict(proved=False,reason='SN1/2/4 carry caster Animation/type3;SN3/5 are defender-only. No transition-specific event class observed. stKeyEvent/Buff payloads were not decoded,so neither three-press grouping nor automatic adjacent phase is established.',
   rejected_guesses=['five presses','[SN1],[SN2,SN3],[SN4,SN5]','derive dispatch from numeric Param or strike times']),
  limits=['Typed native ground path evidence,not collision/visual acceptance.','Caster paths do not include defender knockback.','No damage or extra timing inferred.'])

if __name__=='__main__':
 d=build();p=HERE/'basic_attack_later_motion_20261102.json';p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({r['skill']:dict(phase=r['phase'],distance=r['distance'],status=r['status'])for r in d['rows']}))
