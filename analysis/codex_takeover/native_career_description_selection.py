"""Exact described selectors;no global reinterpretation of native enums.

Feiyan's retained method4 is replaced by a labelled deterministic per-stage
distribution within its original800cm radius. Guixuan's original cooperator2
uses a source-owned logical energy volume with original500 radius/400offset.
No NPC/entity,collision proof,hidden skill or native arrival is invented.
"""
from dataclasses import replace
import copy,math,struct
from native_career_mechanic_state import profile_fingerprint

FEIYAN=16106001;GUIXUAN=18112101;ENERGY=18112201
PISHAN=13102101;PISHAN_HIT=13102501;ZUIYIN=13110001
POLICY='LOCAL exact current Feiyan distribution and Guixuan logical energy selection v1'
MARKER='_current_guixuan_schedule'
GUIXUAN_EXTENDED_GROUPS=frozenset((18112200,18112300))


def guixuan_wave_count(profile):
 # 原物理18112200/18112301对18112401加1000ms：七杀、破军保留第五跳。
 return 5 if GUIXUAN_EXTENDED_GROUPS.intersection(profile.get('_knack_deco_groups',())) else 4

def adapt(e,plan,context):
 if e.profile.get('_description_semantics_enabled')is True and e.profile['id']==3 and plan['spell']==ZUIYIN:
  from native_gaibang_zuiyin import enabled as zuiyin_pojun,adapt as zuiyin_plan
  if zuiyin_pojun(e.profile):return zuiyin_plan(e,plan,context)
  out=copy.deepcopy(plan)
  for stage in out['stages']:
   source=stage['row'].get('_local_career_damage_source')
   if source is None:continue
   if source['root']!=13121001 or source['skill']not in(13122001,13120101):raise ValueError('醉饮二段须使用明确标注的原虎尾系数来源')
   behavior=e.row(source['skill'])['behaviorID']
   stage['row']['behaviorID']=behavior;stage['behavior']=behavior
   stage['row']['selection'].update(identity=0,range=500,distanceMax=500)
   stage['row']['_current_zuiyin_followup_area']=dict(local_radius=500,source=copy.deepcopy(source))
  return out
 if e.profile.get('_description_semantics_enabled')is True and e.profile['id']==3 and plan['spell']==PISHAN:
  out=copy.deepcopy(plan)
  for stage in out['stages']:
   if stage['skill']!=PISHAN_HIT:continue
   if stage['row']['selection']['distanceMax']!=300:raise ValueError('Original Pishan impact reach300cm required')
   # 选敌仍要求原抓取目标在300cm内；范围目标的报价距离需要覆盖300+354。
   stage['row']['selection']['distanceMax']=654
   stage['row']['_current_pishan_area']=dict(original_anchor_reach=300,local_radius=300,longzhu_factor=1.18)
  return out
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=0 or plan['spell']!=GUIXUAN):return plan
 from native_career_sequence import _stage
 ids=[s['skill']for s in plan['stages']]
 if ids!=[18112301,ENERGY]:raise ValueError('Exact original Guixuan enter/body schedule required')
 out=copy.deepcopy(plan);body=out['stages'][1];count=guixuan_wave_count(e.profile)
 stages=[dict(out['stages'][0],hold=0)]
 for n in range(1,count+1):
  stage=copy.deepcopy(body);stage.update(semantic_ordinal=n,career_minimum_gap=0,
   hold=1+(body['delay']/1000 if n==1 else 0),delay=body['delay']if n==1 else 0,
   career_actual_phase_precast_required=n==1)
  if n>1:stage.update(open_routine=0x101,default_routine=0x101)
  stage['row'][MARKER]=dict(policy=POLICY,root=GUIXUAN,leaf=ENERGY,ticks=count,interval_seconds=1,
   radius_cm=500,forward_offset_cm=400,qisha_speed_cm_s=500,
   timing='Four damage instants spanning3s;original18112200/18112301 field1 +1000ms adds fifth spanning4s;use selected original charge',
   travel='LOCAL 500cm/s baseline for Qisha and Pojun moving logical energy')
  stages.append(stage)
 out['stages']=stages;return out

def phase_visual(e,phase,packet,context):
 if e.profile['id']!=0 or phase['root']!=GUIXUAN or phase['skill']!=ENERGY:return packet
 from native_career_sequence import resolve_phase_row
 row=resolve_phase_row(e,phase,context)
 if MARKER not in row or phase['ordinal']<=2:return packet
 # 保留已授权DEFAULT用于结算，只把发给客户端的重复伤害帧设为无动作。
 out=bytearray(packet);struct.pack_into('>H',out,35+8*out[32],0)
 return bytes(out)

def _result(owner,e,packet,context,data,targets,center,geometry,excluded=(),*,policy=POLICY):
 from native_career_area_owner import TargetSet,_SEAL,_cast_stamp,_payload
 phase,row,registry,cast,origin=data
 receipt='entry:'+cast['entry_prefix']+f':{phase["ordinal"]}:{phase["skill"]}'
 receipts=owner.context['casts']if registry.private else owner.state['receipts']
 if receipt in receipts:raise ValueError('Current description selected phase already receipted')
 p=TargetSet(_SEAL,owner,e,packet,phase,cast,copy.deepcopy(context),profile_fingerprint(e.profile),
  _cast_stamp(cast),dict(geometry,center=center,policy=policy,source_root=phase['root'],source_skill=row['id'],damage_authority_granted=False),
  origin,tuple(sorted(targets,key=lambda t:t.actor)),tuple(sorted(excluded)),receipt,'',action_read=registry.action_read)
 return replace(p,payload_sha256=_payload(p))

def select_targets(owner,e,packet,context,data):
 from native_taibai_current_source import select_targets as taibai_selection
 taibai=taibai_selection(owner,e,packet,context,data)
 if taibai is not None:return taibai
 from native_changsheng_current_source import select_targets as changsheng_selection
 changsheng=changsheng_selection(owner,e,packet,context,data)
 if changsheng is not None:return changsheng
 from native_xueyi_description_source import select_targets as xueyi_selection
 xueyi=xueyi_selection(owner,e,packet,context,data)
 if xueyi is not None:return xueyi
 from native_yihua_description_source import select_targets as yihua_selection
 yihua=yihua_selection(owner,e,packet,context,data)
 if yihua is not None:return yihua
 from native_conglong_description_source import select_targets as conglong_selection
 conglong=conglong_selection(owner,e,packet,context,data)
 if conglong is not None:return conglong
 from native_shendao_description_source import select_targets as shendao_selection
 shendao=shendao_selection(owner,e,packet,context,data)
 if shendao is not None:return shendao
 from native_shaolin_description_source import select_targets as shaolin_selection
 shaolin=shaolin_selection(owner,e,packet,context,data)
 if shaolin is not None:return shaolin
 from native_wudu_description_source import select_targets as wudu_selection
 wudu=wudu_selection(owner,e,packet,context,data)
 if wudu is not None:return wudu
 from native_shenwei_description_source import select_targets as shenwei_selection
 shenwei=shenwei_selection(owner,e,packet,context,data)
 if shenwei is not None:return shenwei
 phase,row,registry,cast,origin=data;root=phase['root']
 from native_player_combat_heguang import (pojun_area_phase,pojun_area_contains,POJUN_AREA_SHAPE,
  POJUN_AREA_RANGE_CM,POJUN_AREA_WIDTH_CM,POJUN_AREA_HEIGHT_CM,POJUN_AREA_BROAD_PHASE_CM,POJUN_AREA_POLICY)
 if pojun_area_phase(e,phase):
  from native_career_target_registry import within
  if row['id']!=18108001 or (row['selection']['distanceMax'],row['selection']['heightMax'])!=(POJUN_AREA_RANGE_CM,POJUN_AREA_HEIGHT_CM):
   raise ValueError('和光破军范围必须绑定已付款本体射程和高度')
  g=dict(shape=POJUN_AREA_SHAPE,direction_radians=cast['request']['caster_direction'],
   range=POJUN_AREA_RANGE_CM,width=POJUN_AREA_WIDTH_CM,height=POJUN_AREA_HEIGHT_CM)
  targets=[];excluded=[]
  for target in within(registry,origin,POJUN_AREA_BROAD_PHASE_CM,height_cm=POJUN_AREA_HEIGHT_CM):
   if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:
    excluded.append((target.actor,'not_in_accepted_generation_lock'))
   elif pojun_area_contains(g,origin,target.physical):targets.append(target)
   else:excluded.append((target.actor,'outside_LOCAL_heguang_pojun_forward_volume'))
  return _result(owner,e,packet,context,data,targets,origin,g,excluded,policy=POJUN_AREA_POLICY)
 if(e.profile.get('_description_semantics_enabled')is not True or(e.profile['id'],root)not in((1,FEIYAN),(0,GUIXUAN),(3,PISHAN),(3,ZUIYIN))):return None
 from native_career_target_registry import within
 if root==ZUIYIN:
  if '_zuiyin_pojun_center' in row:
   from native_gaibang_zuiyin import select_targets as zuiyin_selection
   return zuiyin_selection(owner,e,packet,context,data)
  if '_current_zuiyin_followup_area'not in row:return None
  direction=cast['request']['caster_direction'];targets=[];excluded=[]
  for target in within(registry,origin,500):
   if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:
    excluded.append((target.actor,'not_in_accepted_generation_lock'));continue
   dx=target.physical[0]-origin[0];dy=target.physical[1]-origin[1]
   if dx*math.cos(direction)+dy*math.sin(direction)<-1e-9:
    excluded.append((target.actor,'outside_current_forward_halfplane'));continue
   targets.append(target)
  return _result(owner,e,packet,context,data,targets,origin,
   dict(shape='LOCAL_Zuiyin_followup_forward_round',radius=500,direction_radians=direction),excluded,
   policy='LOCAL 醉饮二段复用原虎尾伤害系数，前方500cm同层半圆；沿用格反离线半径，每多一名实际范围目标增加10%伤害')
 if root==PISHAN:
  if row['id']!=PISHAN_HIT:return None
  from native_career_target_registry import selected
  meta=row.get('_current_pishan_area')
  if meta!=dict(original_anchor_reach=300,local_radius=300,longzhu_factor=1.18)or row['selection']['distanceMax']!=654:
   raise ValueError('Exact current Pishan impact area projection required')
  anchor_id=context.get('locked_selected_target',context.get('target'))
  targets=[];excluded=[];center=origin
  if anchor_id:
   anchor=selected(registry,anchor_id);center=anchor.physical
   if(center[3]==origin[3]and math.dist(origin[:3],center[:3])<=300
      and(registry.private or cast['generation_map'].get(anchor.actor)==anchor.generation)):
    for target in within(registry,center,354):
     if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:
      excluded.append((target.actor,'not_in_accepted_generation_lock'));continue
     if abs(target.physical[2]-center[2])>300:
      excluded.append((target.actor,'outside_original_height300'));continue
     targets.append(target)
   else:excluded.append((anchor.actor,'original_grab_target_left_impact_reach'))
  return _result(owner,e,packet,context,data,targets,center,
   dict(shape='LOCAL_Pishan_target_round',radius=354,base_radius=300,longzhu_factor=1.18,original_anchor_reach=300),excluded,
   policy='LOCAL current Pishan area:300cm target-centered base radius from retained impact reach as explicit offline rule;current Longzhu18%=354cm;original grab impact reach300cm and height300cm retained')
 if root==FEIYAN:
  from native_taibai_player_feiyan import HEIGHT_CM,RADIUS_CM,player_candidates
  if row['id']!=FEIYAN or row['selection']['method']!=4 or row['selection']['range']!=RADIUS_CM:raise ValueError('Original Feiyan exact selector changed')
  own=(e.state or{}).get('career_semantics',{}).get('1',{})
  status=own.get('statuses',{}).get(f'cast:{root}:{phase["flow"]}:{phase["generation"]}')
  if not status or not e.clock()<status['until']or status.get('hit_limit')is None:raise ValueError('Actual committed Feiyan hit budget required')
  center=origin;radius=RADIUS_CM;targets=[];excluded=[]
  direction=cast['request']['caster_direction']
  jiuxiao=bool(status.get('jiuxiao'))
  for target in within(registry,center,radius):
   if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:
    excluded.append((target.actor,'not_in_accepted_generation_lock'))
   elif abs(target.physical[2]-center[2])>HEIGHT_CM:
    excluded.append((target.actor,'outside_feiyan_height'))
   elif jiuxiao and ((target.physical[0]-center[0])*math.cos(direction)
                     +(target.physical[1]-center[1])*math.sin(direction)) < -1e-9:
    excluded.append((target.actor,'outside_jiuxiao_forward_half_volume'))
   else:targets.append(target)
  empowered=bool(status.get('empowered'))
  players=() if registry.private else player_candidates(owner,phase,center,
      empowered=empowered,jiuxiao=jiuxiao,direction=direction)
  actors=sorted({t.actor for t in targets}|{p[0] for p in players},
                key=lambda actor:(actor!=cast['request']['selected_target_id'],actor))
  if not empowered and actors:
   actors=[actors[(context.get('ordinal',phase['ordinal'])-1)%len(actors)]]
  targets=[target for target in targets if target.actor in actors]
  return _result(owner,e,packet,context,data,targets,center,
   dict(shape='LOCAL_Jiuxiao_forward_half_volume'if jiuxiao else
    'described_Feiyan_each_hit_area'if empowered else'LOCAL_Feiyan_round_robin_single',radius=radius,height=HEIGHT_CM,
     empowered=empowered,jiuxiao=jiuxiao,direction_radians=direction,
     target_actors=tuple(actors),player_candidates=players),excluded)
 meta=row.get(MARKER)
 if row['id']!=ENERGY or meta is None:return None # Enter visual is ordinary zero damage.
 if(meta['policy']!=POLICY or meta['leaf']!=ENERGY or row['selection']['cooperatorType']!=2
    or row['selection']['range']!=500):raise ValueError('Exact original Guixuan energy body source required')
 # The volume starts at the accepted original caster pose and direction. It
 # does not follow later player movement or claim an original entity exists.
 source=(e.pending or{}).get('plan',{}).get('_career_cast')
 from native_career_cast_bridge import Cast,_SEAL as CAST_SEAL,_payload
 if(type(source)is not Cast or source.seal is not CAST_SEAL or source.owner is not owner or source.controller is not e
    or source.scope!=registry.scope or source.generation+1!=phase['generation']or source.payload_sha256!=_payload(source)
    or source.profile_sha256!=profile_fingerprint(e.profile)):raise ValueError('Actual paid Guixuan origin required')
 start=tuple(source.original_context['position']);direction=phase['career_sequence'].sequence.plan['direction']
 step=max(0,context.get('ordinal',phase['ordinal']-1)-1)
 moving=guixuan_wave_count(e.profile)==5
 # 地形终点取整厘米。每道向前499cm，留出取整余量并保持原500cm命中半径。
 distance=400+(499*step if moving else 0)
 center=(start[0]+math.cos(direction)*distance,start[1]+math.sin(direction)*distance,start[2],start[3])
 if 18112200 in e.profile.get('_knack_deco_groups',()):
  follow_key=f'guixuan_follow:{GUIXUAN}:{phase["generation"]}:{phase["flow"]}'
  follow=(e.state or {}).get('career_semantics',{}).get('0',{}).get('statuses',{}).get(follow_key)
  if follow is not None and e.clock()<follow['until']:
   from native_career_target_registry import living_npc
   anchor=living_npc(registry,follow['actor'])
   if anchor is not None and anchor.generation==follow['generation'] and anchor.physical[3]==start[3]:
    center=anchor.physical
 targets=list(within(registry,center,500));excluded=[]
 if not registry.private:
  valid=[]
  for target in targets:
   if cast['generation_map'].get(target.actor)!=target.generation:excluded.append((target.actor,'not_in_accepted_generation_lock'))
   else:valid.append(target)
  targets=valid
 return _result(owner,e,packet,context,data,targets,center,
  dict(shape='LOCAL_Guixuan_logical_energy_round',radius=500,original_cooperator=2,original_offset=400,
   moving=moving,native_projectile_observed=False),excluded)
