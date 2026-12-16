"""Pure actual-Buff stat sources and audited, currently unresolved aftersound.

The host owns temporary leases and profile publication. This module neither
chooses a Buff for a song nor invents duration/regen/targets/rank promotion.
"""
import copy,hashlib,json,struct
from pathlib import Path
from functools import lru_cache
from decimal import Decimal,InvalidOperation
from native_attribute_units import wire_precision
ROOT=Path(__file__).resolve().parent
PATH=ROOT/'static/identity/music_effect_resources.json'
FLAT_GROUPS=frozenset((340016,340022,340023))
PRIMARY={'LiDao':0,'GenGu':1,'YuanQi':2,'ShenFa':3,'DongCha':4,'RenJin':5}

class MusicEffectError(ValueError):pass

@lru_cache(maxsize=1)
def _load():
 raw=PATH.read_bytes();data=json.loads(raw)
 if data.get('schema')!='original-music-benefit-persist-and-aftersound-v1':raise MusicEffectError('original music effect catalog required')
 for source in data['sources']:
  if hashlib.sha256((ROOT/source['file']).read_bytes()).hexdigest()!=source['sha256']:raise MusicEffectError('original music effect source changed')
 actual=json.loads((ROOT/data['sources'][0]['file']).read_bytes())
 if actual['read_only']is not True or actual['method']!='ReadProcessMemory'or actual['session']!=data['capture']['session']:raise MusicEffectError('original music effect provenance')
 actual_rows={str(r['id']):r for r in actual['snapshot']['life_skill_effects']['buff_rows']}
 def compact(fn):
  return [dict(conditions=[dict(name=t['operation_name'],arguments=[a['value']for a in t.get('arguments',[])])for t in frame['conditions']],
   operations=[dict(name=t['operation_name'],arguments=[a['value']for a in t.get('arguments',[])])for t in frame['operations']])for frame in fn.get('frames',[])]
 for key,row in data['buffs'].items():
  blob=bytes.fromhex(row['raw'])
  if(key not in actual_rows or actual_rows[key]['raw']!=row['raw']or len(blob)!=0xc0 or struct.unpack_from('<I',blob)[0]!=row['id']or
     struct.unpack_from('<ii',blob,0x70)!=(row['group'],row['level'])or hashlib.sha256(blob).hexdigest()!=row['raw_sha256']):raise MusicEffectError('actual music Buff raw/group/hash mismatch')
  if row['functions']!={k:compact(v)for k,v in actual_rows[key]['functions'].items()}:raise MusicEffectError('actual music Persist/expression normalization changed')
 skill_rows={str(r['id']):r for r in actual['snapshot']['life_skill_effects']['skills']['rows']}
 for key,row in data['skills'].items():
  if(key not in skill_rows or row['raw']!=skill_rows[key]['raw']or
     row['functions']!={k:compact(v)for k,v in skill_rows[key]['functions'].items()}):raise MusicEffectError('actual music child normalization changed')
 parents={340016:3000001,340022:3000007,340023:3000008}
 if len(data['aftersound_routes'])!=3 or{r['group']for r in data['aftersound_routes']}!=FLAT_GROUPS:raise MusicEffectError('original aftersound parent count')
 for route in data['aftersound_routes']:
  if route['parent_skill']!=2140000 or parents.get(route['group'])!=route['child_skill_literal']:raise MusicEffectError('original aftersound parent mapping')
  expected=[]
  for i,frame in enumerate(data['skills'][str(route['child_skill_literal'])]['functions']['Logic']):
   conditions,operations=frame['conditions'],frame['operations']
   if(len(conditions)!=1 or conditions[0]['name']!='IsHaveBuff'or len(operations)!=1 or operations[0]['name']!='CastSkill'):raise MusicEffectError('unresolved original aftersound branch')
   args=conditions[0]['arguments'];call=operations[0]['arguments']
   if args[:2]!=['EventSource','ID']or args[3:]!=['Stack','1','Source','All','>=','0','True']or call[:2]!=['EventSource','EventSource']or call[3:]!=['0','0']:raise MusicEffectError('unresolved original aftersound arguments')
   expected.append(dict(actual_buff_id=int(args[2]),leaf_skill_literal=int(call[2]),child_frame=i,call_arguments=call))
  if route['bindings']!=expected:raise MusicEffectError('original aftersound leaf mapping changed')
 posture=data['posture_2149101'];pc=data['skills']['2149101']['functions']['PreCast']
 if(posture['proof']!=pc or posture['genders']!=['SEX_FEMALE','SEX_LOLI']or posture['buff_id']!=340088 or posture['lifetime_ms']!=10000 or posture['automatic_song_start_authorized']is not False):raise MusicEffectError('original posture child metadata changed')
 return data,hashlib.sha256(raw).hexdigest()

def source_sha():
 data,sha=_load()
 if hashlib.sha256(PATH.read_bytes()).hexdigest()!=sha:raise MusicEffectError('original music effect audit changed')
 for source in data['sources']:
  if hashlib.sha256((ROOT/source['file']).read_bytes()).hexdigest()!=source['sha256']:raise MusicEffectError('original music effect source changed')
 return sha

def catalog():source_sha();return copy.deepcopy(_load()[0])

def buff(actual_buff_id):
 if type(actual_buff_id)is not int:raise MusicEffectError('actual music Buff integer ID required')
 source_sha();row=_load()[0]['buffs'].get(str(actual_buff_id))
 if row is None:raise MusicEffectError('unknown actual music Buff ID; group is not an ID')
 return copy.deepcopy(row)

def source_for_buff(actual_buff_id):
 """Inspect a proven Persist flat; this grants no right to issue that Buff."""
 row=buff(actual_buff_id)
 if row['group']not in FLAT_GROUPS:raise MusicEffectError('music posture/driver is not a numeric stat source')
 out=dict(primary=[0]*6,fight=[0]*169,explicit_rating=0,explicit_pve_rating=0,
   source_kind='music_actual_buff',source_key='music_buff:'+str(actual_buff_id),actual_buff_id=actual_buff_id,
   group_id=row['group'],level=row['level'],source_sha256=source_sha(),
   primary_derivation_applied=False,original_persist_only=True)
 fight_map=json.loads((ROOT/'static/shenbing/fight_property_map.json').read_bytes())['properties']
 for frame in row['functions']['PersistFunc']:
  if frame['conditions']:raise MusicEffectError('conditional music Persist not flattened')
  for op in frame['operations']:
   args=op['arguments']
   if len(args)!=3 or args[1]!='Add':raise MusicEffectError('unresolved music arithmetic')
   try:value=Decimal(args[2])
   except InvalidOperation as error:raise MusicEffectError('nonliteral music stat')from error
   if not value.is_finite():raise MusicEffectError('nonfinite music stat')
   if op['name']=='ModifyPrimeProperty':
    if args[0]not in PRIMARY:raise MusicEffectError('unknown music primary field')
    index=PRIMARY[args[0]];value+=Decimal(out['primary'][index])
    if value!=value.to_integral_value():raise MusicEffectError('nonintegral music primary')
    out['primary'][index]=int(value)
   elif op['name']=='ModifyProperty':
    mapped=fight_map.get(args[0])
    if mapped is None or mapped['definition_row_id']!=mapped['wire_index']+1:raise MusicEffectError('unknown native music fight mapping')
    index=mapped['wire_index'];value=value/wire_precision(index,mapped['precision'])+Decimal(out['fight'][index])
    if value!=value.to_integral_value():raise MusicEffectError('nonintegral music fight value')
    out['fight'][index]=int(value)
   else:raise MusicEffectError('unsupported music Persist effect')
 return out

def _leases(active_buffs,actor,scene,now_ms):
 if(type(actor)is not int or not 0<actor<2**64 or type(scene)is not str or not 0<len(scene)<=128 or
    type(now_ms)is not int or now_ms<0 or type(active_buffs)not in(list,tuple)or len(active_buffs)>64):raise MusicEffectError('music lease context')
 fields={'buff_id','source_actor','instance_id','expires_at_ms','actor','scene'};seen={};active=[];expired=[]
 for lease in active_buffs:
  if type(lease)is not dict or set(lease)!=fields:raise MusicEffectError('music authoritative lease fields')
  if type(lease['actor'])is not int or type(lease['source_actor'])is not int or lease['actor']!=actor or lease['scene']!=scene or lease['source_actor']!=actor:raise MusicEffectError('solo music lease owner/scene mismatch')
  if(type(lease['instance_id'])is not int or not 0<lease['instance_id']<2**32 or type(lease['expires_at_ms'])is not int or not 0<=lease['expires_at_ms']<2**63):raise MusicEffectError('music lease native scalar')
  definition=buff(lease['buff_id']);key=lease['instance_id']
  if key in seen:
   if seen[key]!=lease:raise MusicEffectError('music Buff instance collision')
   continue
  seen[key]=lease
  if lease['expires_at_ms']<=now_ms:expired.append(copy.deepcopy(lease));continue
  active.append((copy.deepcopy(lease),definition))
 return active,expired

def sources(active_buffs,*,actor,scene,now_ms):
 """Trusted host leases only; never accept lease dictionaries from wire input.

    Same-group alternatives must be resolved by the host's original effect
    issuance. Picking the highest captured level is specifically forbidden.
    Only22/23 mutual exclusion is a proven unconditional music BuffIn rule.
    """
 active,expired=_leases(active_buffs,actor,scene,now_ms);groups={};out=[]
 for lease,row in active:
  group=row['group']
  if group not in FLAT_GROUPS:continue # Pose is real state but has no stat delta.
  if group in groups:raise MusicEffectError('same-group music alternatives cannot stack or auto-promote')
  groups[group]=row['id'];out.append(source_for_buff(row['id']))
 if 340022 in groups and 340023 in groups:raise MusicEffectError('original water/battle music BuffIn mutual exclusion')
 return dict(sources=out,expired=expired,active_buff_ids=[r['id']for _,r in active],
   source_sha256=source_sha(),primary_derivation_applied=False,policy='original-actual-music-buff-persist-once',
   gaps=['host-authorized song/level/duration issuance','external BuffIn event integration','HP/inner-breath tick logic'])

def aftersound_route(core,active_buffs,*,actor,scene,now_ms):
 """Return exact original routing, with zero rewards for uncaptured terminals."""
 from identity_effects import core_effects
 if 2140000 not in core_effects(core)['skill_literals']:raise MusicEffectError('original aftersound ability not actually learned')
 active,_=_leases(active_buffs,actor,scene,now_ms)
 # Also reject duplicate levels/forbidden simultaneous water and battle Buffs.
 sources(active_buffs,actor=actor,scene=scene,now_ms=now_ms)
 routes=[]
 for parent in _load()[0]['aftersound_routes']:
  for lease,row in active:
   if row['group']!=parent['group']:continue
   branches=[r for r in parent['bindings']if r['actual_buff_id']==row['id']]
   if len(branches)!=1:raise MusicEffectError('actual music Buff has no exact original aftersound branch')
   routes.append(dict(actual_buff_id=row['id'],buff_instance=lease['instance_id'],group_id=row['group'],
     skill_chain=[2140000,parent['child_skill_literal'],branches[0]['leaf_skill_literal']],
     original_child_frame=branches[0]['child_frame'],terminal_resolved=False))
 return dict(routes=routes,committable=False,terminal_resolved=False,
   reason='original_aftersound_terminal_effects_not_captured'if routes else'no_active_owned_music_effect_buff',
   grants=[],power_delta={},costs={},source_sha256=source_sha())

def posture_contract(child_skill_literal,gender):
 """Inspect a resolved native child only; never auto-issue on score startup."""
 if type(child_skill_literal)is not int or child_skill_literal!=2149101:raise MusicEffectError('unproved music posture child')
 source_sha();row=_load()[0]['posture_2149101']
 if gender not in row['genders']:return dict(applicable=False,reason='original_child_gender_condition',grants=[])
 return dict(applicable=True,buff_id=row['buff_id'],lifetime_ms=row['lifetime_ms'],
  action='ActionSit',status='StatusGaze',automatic_song_start_authorized=False,
  prerequisites='host accepted original2149001-to2149101 child dispatch',source_sha256=source_sha())
