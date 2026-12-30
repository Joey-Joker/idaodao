"""Three exact current-description hostile selectors,not native enum aliases.

Uncaptured method3/identity4/cooperator4 are never enabled globally. Select
only registered living hostiles in the actual paid original cast lifetime.
No image actor/pose/RID or native collision/arrival observation is invented.
"""
from pathlib import Path
from functools import lru_cache
from dataclasses import replace
import copy,json,math,hashlib
from native_career_target_registry import within,selected,point
from native_career_mechanic_state import profile_fingerprint

PULAO=11121001;HIGH=11151601;ASSIST=11151801;ASSIST_LEAF=11151803
PULAO_SHAPE='LOCAL_Pulao_selected_center_original600_round_forward'

def pulao_pojun(profile):
 from native_career_mechanic_state import selected_knack
 return (profile['id']==10 and profile.get('_description_semantics_enabled') is True
         and PULAO in profile['skills'] and selected_knack(profile,11111025))

def pulao_aim(grant):
 from native_player_combat_relation import Rejected
 origin=grant.source_snapshot.context['position'];center=grant.target_snapshot.context['position']
 if origin[3]!=center[3] or math.dist(origin[:3],center[:3])>2500:
  raise Rejected('裂蒲牢所选玩家超出同物理层2500厘米施放距离')
 return tuple(center)

def pulao_contains(g,origin,position):
 from native_career_target_registry import inside_radius,in_front_half_circle
 return (inside_radius(g['center'],position,g['radius'])
         and in_front_half_circle(origin,position,g['direction_radians'],g['scalar_max']))
POLICY='LOCAL source-specific Pulao/Changsheng hostile logical-volume selection v1'
HERE=Path(__file__).resolve().parent
MARKER='_current_high_hostile_selection'
@lru_cache(maxsize=1)
def _descriptions():
 raw=(HERE/'static/skills/description_lua_audit.json').read_bytes();rows={r['id']:r for r in json.loads(raw)['rows']}
 for sid in(PULAO,HIGH,ASSIST):
  if '前方区域'not in rows[sid]['detailed']:raise ValueError('Exact current forward-area description changed')
 return hashlib.sha256(raw).hexdigest()
def _number(v,label,lo=0,hi=10000):
 if type(v)not in(int,float)or not math.isfinite(v)or not lo<=v<=hi:raise ValueError('Current source selector '+label+' unavailable')
 return v
def _fengling(e,scope):
 if e.scope!=scope:return False
 row=(e.state or{}).get('career_semantics',{}).get('12',{}).get('statuses',{}).get('fengling')
 return bool(11151101 in e.profile['skills']and type(row)is dict and type(row.get('until'))in(int,float)and e.clock()<row['until']and type(row.get('started'))in(int,float)and row['started']<=e.clock()and row.get('source')in(0,11151101,11150001))

def adapt(e,plan,context):
 """Before Sequence seal:only exact self-HIGH gains its local hostile reach."""
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=12 or plan['spell']!=HIGH):return plan
 _descriptions();out=copy.deepcopy(plan)
 for stage in out['stages']:
  row=stage['row'];s=row['selection']
  if stage['skill']!=HIGH or row['id']!=HIGH or tuple(s.get(k)for k in('cooperatorType','refPoint','method','modelType','identity','range'))!=(0,0,5,0,4,0):raise ValueError('Exact current original self-HIGH stage required')
  marker=dict(policy=POLICY,root=HIGH,range_cm=500,original_selection=copy.deepcopy(e.row(HIGH)['selection']),
    original_row_sha256=hashlib.sha256(json.dumps(e.row(HIGH),sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest(),description_sha256=_descriptions(),
    reason='LOCAL existing offline500cm hostile reach;original self marker has no attack range;method/model/identity remain original')
  if MARKER in row:
   if row[MARKER]!=marker or s['distanceMax']!=500:raise ValueError('Current HIGH hostile reach source changed')
  else:
   if s['distanceMax']!=0:raise ValueError('Original HIGH zero reach changed;review local missing-range rule')
   s['distanceMax']=500;row[MARKER]=marker
 return out

def _result(owner,e,packet,context,data,targets,center,geometry,excluded):
 from native_career_area_owner import TargetSet,_SEAL,_cast_stamp,_payload
 phase,row,registry,cast,origin=data
 receipt='entry:'+cast['entry_prefix']+f':{phase["ordinal"]}:{phase["skill"]}'
 receipts=owner.context['casts']if registry.private else owner.state['receipts']
 if receipt in receipts:raise ValueError('Current exact source selector phase already receipted')
 p=TargetSet(_SEAL,owner,e,packet,phase,cast,copy.deepcopy(context),profile_fingerprint(e.profile),
  _cast_stamp(cast),dict(geometry,center=center),origin,tuple(sorted(targets,key=lambda t:t.actor)),tuple(sorted(excluded)),receipt,'')
 return replace(p,payload_sha256=_payload(p))

def select_targets(owner,e,packet,context,data):
 phase,row,registry,cast,origin=data;pair=e.profile['id'],phase['root'];s=row['selection']
 if e.profile.get('_description_semantics_enabled')is not True or pair not in((10,PULAO),(12,HIGH),(12,ASSIST)):return None
 if pair==(12,ASSIST)and row['id']!=ASSIST_LEAF:return None
 from native_career_area_owner import _phase
 # Caller supplies only the result of the actual original area authority.
 fresh=_phase(owner,e,packet,context)
 if fresh is None or fresh!=data:raise ValueError('Exact original issued selector source required')
 desc=_descriptions();excluded=[];targets=[]
 if pair==(10,PULAO):
  if row['id']!=PULAO or tuple(s.get(k)for k in('cooperatorType','refPoint','method','modelType','identity'))!=(0,0,3,2,0):raise ValueError('Exact original Pulao method3/model2 source changed')
  radius=_number(s['range'],'original Pulao radius',1);reach=_number(s['distanceMax'],'original Pulao reach',1)
  target=context.get('target')
  aim=cast.get('zhenwu_area_aim')
  if not target and not aim:
   center=origin;geometry=dict(shape='LOCAL_Pulao_no_selected_center',radius=radius,scalar_max=reach,original_method=3,unexecuted='No verified selected hostile center/ground point')
  else:
   if aim:
    service=owner.c.player_combat
    wave=service.zhenwu_area
    if wave is not None and wave.phase is phase:
     # 首个受方可能已被本击击倒。后续受方仍按同一击已确定的中心验证距离。
     issued=wave.batch.selection
     if issued.packet!=packet or issued.cast is not cast:raise ValueError('裂蒲牢作用范围的原施放已改变')
     center=issued.source_geometry['center'];anchor=issued.source_geometry['anchor']
    else:
     with service.manager.registry.lock:
      service.c.fashion_youyu.publish_current()
      grant=service.manager.relations.authorize(service.lease,aim,root=PULAO,flow=phase['flow'])
      try:center=pulao_aim(grant);anchor=(aim,grant.target_snapshot.entry_id,grant.target.token)
      finally:service.manager.relations.grants.pop(grant.token)
    if anchor!=cast['request']['pulao_anchor']:raise ValueError('裂蒲牢所选玩家连接已更换')
   else:
    mob=selected(registry,target);center=mob.physical;anchor=(mob.actor,mob.generation)
   if center[3]!=origin[3]or math.dist(center[:3],origin[:3])>reach:raise ValueError('Pulao actual selected center outside original2500 reach')
   geometry=dict(shape=PULAO_SHAPE,radius=radius,scalar_max=reach,original_method=3,center=center,anchor=anchor,
    direction_radians=_number(cast['request']['caster_direction'],'accepted direction',-1e6,1e6),
    center_policy='LOCAL actual selected hostile center;uncaptured native method3 constructor not restored',front_policy='Current forward description excludes caster back halfplane;no original angle enum claimed')
   for t in within(registry,center,radius):
    if pulao_contains(geometry,origin,t.physical):targets.append(t)
    else:excluded.append((t.actor,'outside_current_forward_halfplane_original_scalar_reach'))
 elif pair==(12,HIGH):
  if row['id']!=HIGH or tuple(s.get(k)for k in('cooperatorType','refPoint','method','modelType','identity'))!=(0,0,5,0,4):raise ValueError('Exact original High self selector source changed')
  from native_changsheng_current_source import MARKER as CURRENT_RANGE
  added=row.get(CURRENT_RANGE,{}).get('distance',0)
  if row.get(MARKER,{}).get('policy')!=POLICY or s['distanceMax']!=500+added:raise ValueError('Actual sealed HIGH current hostile reach marker required')
  radius=500+added
  center=origin
  from native_career_target_registry import in_front_half_circle
  direction=_number(cast['request']['caster_direction'],'accepted direction',-1e6,1e6)
  for t in within(registry,center,radius):
   if in_front_half_circle(origin,t.physical,direction,radius):targets.append(t)
   else:excluded.append((t.actor,'outside_current_forward_halfplane'))
  geometry=dict(shape='LOCAL_High_forward_half',radius=radius,original_identity=4,
   dimension_policy='LOCAL existing offline500cm baseline;original self-root range0 has no hostile area dimensions',native_identity_reinterpreted=False)
 else:
  from world_mob_targeting import decode_geometry
  from native_career_area_owner import _direction
  from native_career_target_registry import in_horizontal_rectangle
  raw=row.get('raw_hex','')
  if len(raw)<0x110*2:raise ValueError('Original exact assist full rectangle required')
  g=decode_geometry(raw)
  from native_changsheng_current_source import geometry as changsheng_current_geometry
  g=changsheng_current_geometry(row,g)
  if(tuple(g[k]for k in('cooperatorType','refPoint','method','modelType','identity','direction'))!=(4,0,2,4,0,0)
     or any(g[k]!=s[k]for k in('cooperatorType','refPoint','method','modelType','identity'))
     or g['directionParam']!=0 or g['directionOffset']!=0):raise ValueError('Original assist logical rectangle structure changed')
  radius=_number(s['distanceMax']or s['range'],'original assist scalar reach',1);length=_number(s['range'],'original assist length',1)
  width=_number(g['width'],'original assist width',1);offset=_number(g['distanceOffset'],'original assist offset',-10000);height=_number(g['height'],'original assist height')
  direction,notes=_direction(g,cast,origin,registry,context.get('target'),retired_aim=context.get('target_aim_position')if context.get('locked_selected_target')else None)
  center=(origin[0]+math.cos(direction)*offset,origin[1]+math.sin(direction)*offset,origin[2],origin[3])
  for t in within(registry,origin,radius):
   q=t.physical
   if (not height or abs(q[2]-center[2])<=height) and in_horizontal_rectangle(center,q,direction,length,width):targets.append(t)
   else:excluded.append((t.actor,'outside_original_assist_rectangle_height_scalar'))
  geometry=dict(shape='LOCAL_owned_fengling_assist_original_rectangle',range=length,width=width,distanceOffset=offset,height=height,scalar_max=radius,
   direction_radians=direction,original_cooperator=4,logical_origin_policy='LOCAL actual player source pose;no fabricated residual image actor/pose/existence',
   source_raw_sha256=hashlib.sha256(bytes.fromhex(raw)).hexdigest(),owned_fengling=_fengling(e,registry.scope),native_cooperator_reinterpreted=False)
 if not registry.private:
  valid=[]
  for t in targets:
   if cast['generation_map'].get(t.actor)==t.generation:valid.append(t)
   else:excluded.append((t.actor,'not_in_accepted_generation_lock'))
  targets=valid
 geometry.update(policy=POLICY,description_sha256=desc,source_root=phase['root'],source_skill=row['id'],damage_authority_granted=False)
 return _result(owner,e,packet,context,data,targets,center,geometry,excluded)
