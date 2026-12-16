"""Offline exact-capture motion/keyframe classification; no damage invention."""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from build_basic_attack_later_motion_20261102 import classify
TOKEN='f885eed33a044a09b05394f800e79e86'
CAPTURES={'shaolin_basic_damage_sources':'57c74c4c7345645ebd27ebc131669ea5c328b6153d44834b6866e68acab3cae7',
 'gaibang_keyframes':'feaef98af096326a54a916efb0aa61b08be5227046ba05db3670e7db8da28ca8'}

def build():
 sources=[];rows=[]
 for batch,sha in CAPTURES.items():
  p=HERE/(TOKEN+'_basic_motion_'+batch+'.json');raw=p.read_bytes()
  if hashlib.sha256(raw).hexdigest()!=sha:raise ValueError('Exact immutable Shaolin/Gaibang capture SHA256 required')
  d=json.loads(raw);r=d['resources']
  if(p.with_suffix('.error.json').exists()or d['capture_complete']is not True or r['stable']is not True or r['truncated']is not False or
     r['missing_skills']or r['missing_behaviors']or not 0<d['bytes_read']<=1048576 or not 0<=d['rpm_elapsed_seconds']<=10):raise ValueError('Complete exact bounded original capture required')
  if [len(d[k])for k in('native_lookup_code_guards','native_behavior_code_guards','native_keyevent_layout_guards')]!=[17,3,7]:raise ValueError('Original17+3+7 native guards required')
  sources.append(dict(path=p.name,sha256=sha,bytes=len(raw),batch=batch))
  for source in r['rows']:
   row=classify(source);keyframes=[]
   for el in source['elements']:
    for group in el['groups']:
     for st in group['strikes']:
      for case in st['cases']:
       for event in case['events']:
        if event['type']==49:
         if event['raw_size']!=16 or event['rtti']['rtti_name']!='.?AUstKeyEventBehavior@@':raise ValueError('Exact16B typed KeyEvent required')
         keyframes.append(dict(usage=el['usage'],signature=el['signature'],group=group['name'],strike_type=st['strike_type'],
          case_type=case['case_type'],event_signature=event['signature'],enabled=event['enabled'],left_time=event['left_time'],raw_hex=event['raw_hex']))
   row['keyframes']=keyframes;row['capture_batch']=batch
   if batch=='shaolin_basic_damage_sources':
    raw_skill=bytes.fromhex(source['raw_fullskill_hex']);row['raw_damage_fields']=list(struct.unpack_from('<5I',raw_skill,0x60))
    row['damage_source_status']='UNRECOVERED_NOT_ZERO_OR_SUBSTITUTE_DAMAGE'
    row['damage_projectile_class_present']=any('Damage'in e['rtti']or'Projectile'in e['rtti']for e in row['event_classes'])
   rows.append(row)
 return dict(schema='source-bound-shaolin-gaibang-basic-motion-20261102-v1',offline_only=True,sources=sources,rows=rows,
  shaolin_damage=dict(proved=False,reason='Original child damage words are zero;captured class set contains no Damage/Projectile. Buff/CustomEffect and other unknown bodies remain8B+RTTI. No authoritative indirect damage target or coefficient recovered.'),
  gaibang_automatic_dispatch=dict(proved=False,reason='All three caster KeyEvent49 left_time0.0 are presentation markers,not original automatic adjacent-skill or hit scheduling semantics. No group/Param/time rule inferred.'),
  scope='Only exact child motion paths; no HP,damage coefficient,cost,scheduler or spawn change.')

if __name__=='__main__':
 d=build();p=HERE/'basic_attack_shaolin_gaibang_motion_20261102.json';p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({r['skill']:dict(phase=r['phase'],cast_ms=r['cast_ms'],distance=r['distance'])for r in d['rows']}))
