"""天香当前说明的真实施放/引导来源；沿用原阶段和唯一Store提交。"""
import copy,math
from functools import lru_cache
from native_career_sequence import _sha
from native_career_target_registry import bind,within,selected
import native_tianxiang_mechanics as tx

POLICY='LOCAL current Tianxiang empowered Mark reuses original last Mark coefficient;forward500cm/300cm half width;singleNPCx2;one actual hit per target'
CAP='tianxiang_empower_source'
def enabled(e):return e.profile.get('_description_semantics_enabled')is True and e.profile['id']==7
def own(state):return(state or{}).get('career_semantics',{}).get('7',{})
def channel(e,context):
 ch=own(e.state).get('statuses',{}).get('channel')
 if not ch or context['now']>ch['end_at']:return None
 root,flow,generation=map(int,ch['receipt'].split(':'));owner=e._career_cast_owner
 cast=owner.casts.get((root,flow))
 if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
  or cast.get('entry_generation')!=generation or e.generation!=generation):return None
 scope=cast.get('entry_scope',{})
 if tuple(scope.get(k)for k in('actor','map_id','scene','instance'))!=tuple(context['scope']):return None
 if cancelled(e,dict(root=root,flow=flow,generation=generation)):return None
 return ch
def facts(e,context):
 if not enabled(e):return context
 out=copy.deepcopy(context);ch=own(e.state).get('statuses',{}).get('channel')
 if not ch:return out
 from native_movement_state import MovementState
 movement=e._career_cast_owner.c.active[0].movement
 if type(movement)is not MovementState or movement.actor!=e.actor:raise ValueError('天香移动必须来自本角色已校验4/C输入')
 out['movement_accepted']=movement.moving or tuple(ch['origin'])!=tuple(context['position'])
 control=(e.state or{}).get('status',{}).get('career_controls',{}).get(str(e.actor))
 from native_player_combat_control import POLICY as player_control_policy,controlled as player_controlled
 out['channel_control_interrupted']=(player_controlled(e,state=e.state,scope=tuple(context['scope']),now=context['now'])
  if control and control.get('policy')==player_control_policy else bool(control and context['now']<control['until']
  and control['control']in('launch','airborne','knockup','knockdown','suppress','suppression')))
 out['channel_other_cast']=getattr(e,'_tianxiang_other_cast',None)==ch['receipt']
 out['fact_origins']['movement_accepted']='actual validated4/C movement or fresh native physical displacement from accepted channel origin'
 return out
def other_cast(e):
 if enabled(e):
  ch=own(e.state).get('statuses',{}).get('channel')
  if ch:e._tianxiang_other_cast=ch['receipt']

def interruption_due(e):
 if not enabled(e):return False
 from native_tianxiang_fusion import interruption_due as following_interruption
 if following_interruption(e):return True
 ch=own(e.state).get('statuses',{}).get('channel')
 return bool(ch and getattr(e,'_tianxiang_other_cast',None)==ch['receipt'])
def cancelled(e,phase):
 if not enabled(e):return False
 key=f'{phase["root"]}:{phase["flow"]}:{phase["generation"]}'
 return key in(e.state or{}).get('status',{}).get('tianxiang_interrupted_channels',())
def cancel_interrupted(e):
 if e.pending and cancelled(e,dict(root=e.pending['plan']['spell'],flow=e.pending['plan']['flow'],generation=e.pending['plan']['generation'])):
  e.cancel('current_tianxiang_channel_interrupted_after_store')
def effect(e,action,state,context):
 if not enabled(e):return None
 kind=action['kind'];root=action.get('source_root')
 if kind=='presentation_stance'and root==tx.SHOW:
  opened=own(state)['counters']['umbrella_walk']
  if context['root']!=tx.SHOW or action['umbrella_walk']is not opened:raise ValueError('表演开关必须来自本次真实Cast')
  return dict(kind=kind,source_root=root,umbrella_walk=opened,policy='LOCAL 原121150动作开启/原FINISH事件关闭；客户端伞姿未验收')
 if kind=='interrupt_channel':
  ch=own(e.state).get('statuses',{}).get('channel')
  if not ch or ch['receipt']!=action['receipt']or ch['root']!=root:raise ValueError('天香打断必须对应本次真实旧引导')
  rows=state.setdefault('status',{}).setdefault('tianxiang_interrupted_channels',[])
  if action['receipt']not in rows:rows.append(action['receipt'])
  del rows[:-64]
  return dict(kind=kind,source_root=root,receipt=action['receipt'],native_animation_verified=False)
 if kind=='revoke_effect_lease'and root in(tx.SPRING,tx.CURTAIN):
  leases=state.setdefault('status',{}).setdefault('career_effect_leases',{})
  for key,value in list(leases.items()):
   if value['source']==root and key.endswith(':'+action['tag']):del leases[key]
  return dict(kind=kind,source_root=root)
 return None
def project_row(e,root,row,context,mechanic):
 if not enabled(e)or root!=tx.EMPOWER or row['id']!=root or own(e.state).get('statuses',{}).get('spin_blink'):return row
 ch=channel(e,context)
 if not ch or ch['root']not in(tx.SPRING,tx.CURTAIN,tx.MARK,tx.RAIN):return row
 from native_entry_skills import args
 out=copy.deepcopy(row);fn=out['functions']['NeedsStatusFunc'];removed=[]
 for frame in fn['frames']:
  conditions=frame['conditions']
  if(len(conditions)==2 and conditions[0]['operation_name']=='IsHaveBuff'
   and args(conditions[0])==['EventSource','Category','17','Stack','1','Source','All','>=','0','True']
   and conditions[1]['operation_name']=='Not'and any(o['operation_name']=='BlockEvent'for o in frame['operations'])):removed.append(frame)
 if len(removed)!=1:raise ValueError('天香意决原Category17限制来源不符')
 fn['frames']=[f for f in fn['frames']if f not in removed]
 out['_current_tianxiang_channel_gate']=dict(receipt=ch['receipt'],source=ch['root'],original=removed)
 return out

def adapt(e,plan,context,mechanic):
 if not enabled(e):return plan
 root=plan['spell'];out=copy.deepcopy(plan)
 if(root==tx.EMPOWER and 12106301 in e.profile.get('_knack_deco_groups',())
  and any(a['kind']=='movement'and a.get('mode')=='to_target_front'for a in mechanic.actions)):
  if tx.RETREAT not in e.profile['skills']or e.row(12111201)['behaviorID']!=121112:raise ValueError('意决武曲需要本职业已学柳暗返回原动作')
  if len(out['stages'])!=1 or out['stages'][0]['skill']!=tx.EMPOWER:raise ValueError('意决武曲原单阶段来源不符')
  s=out['stages'][0];s.update(override=121112,career_actual_phase_precast_required=False)
  s['row']['_current_tianxiang_curtain_blink']=dict(original_return_row_sha256=_sha(e.row(12111201)),
   policy='LOCAL 意决玉帘武曲沿已学柳暗121112返回动作；真实目标朝向前150cm四点地面路径，无原服闪现动画声明')
 if root==tx.SHOW and own(out['state'])['counters']['umbrella_walk']is False:
  if len(out['stages'])!=1 or out['stages'][0]['skill']!=tx.SHOW or out['stages'][0]['behavior']!=121150:raise ValueError('原打伞表演动作来源改变')
  out['stages'][0].update(open_routine=0x400,default_routine=0x400,_current_tianxiang_show_close=True)
  out['stages'][0]['row']['_current_tianxiang_show_close']=True
 if root==tx.XP:
  from native_career_area_owner import geometry
  for stage in out['stages']:
   g=geometry(stage['row'])
   if g['original']['distanceMax']==0:
    reach=g['range']+abs(g['distanceOffset'])
    stage['row']['selection']['distanceMax']=reach
    stage['row']['_current_tianxiang_xp_reach']=dict(reach=reach,original_max=0,policy='LOCAL original phase shape reach plus captured center offset;remove inherited root600cm which made stage7 impossible')
 if root==tx.BURST:
  s=out['stages'][0]
  if s['delay']!=0:raise ValueError('芳华原无读条字段改变')
  s.update(delay=1000,hold=s['hold']+1,open_routine=3)
  s['row']['_current_tianxiang_burst_windup']=dict(milliseconds=1000,policy='LOCAL 原121100 strikeTime1秒作为服务器蓄劲；武曲缩短300ms；客户端动画速率未声明')
 added=mechanic.modifiers.get('range_add_cm',0)if mechanic else 0
 if not added:return out
 if (root,added)not in((tx.BURST,1000),(tx.MARK,500)):raise ValueError('天香描述增距必须对应当前芳华/香痕诀要')
 for stage in out['stages']:
  selection=stage['row']['selection'];before=copy.deepcopy(selection)
  selection['range']+=added
  if selection['distanceMax']>0:selection['distanceMax']+=added
  stage['row']['_current_tianxiang_range']=dict(before=before,added=added,policy='LOCAL exact selected-description range increment over original front selector')
 return out

def show_finishing(e,packet,phase,context):
 if not enabled(e)or phase['root']!=tx.SHOW or phase['skill']!=tx.SHOW or int.from_bytes(packet[35:37],'big')!=0x400:return False
 if e.authorize(packet)is not phase:raise ValueError('表演关闭须为当前实际已发阶段')
 from native_career_sequence import resolve_phase_row
 row=resolve_phase_row(e,phase,context)
 if row.get('_current_tianxiang_show_close')is not True or own(e.state)['counters']['umbrella_walk']is not False:raise ValueError('表演关闭阶段与真实开关不符')
 return True
def cast_actions(e,proposal,actions,context):
 if not enabled(e)or proposal['spell']!=tx.EMPOWER:return actions
 requests=[a for a in actions if a['kind']=='followup_damage'and a.get('coefficient_from_root')==tx.MARK]
 if not requests:return actions
 ch=channel(e,context)
 if not ch or ch['root']!=tx.MARK or len(requests)!=1:raise ValueError('强化香痕须有唯一真实已付款引导')
 owner=e._career_cast_owner;cast=owner.casts[(tx.EMPOWER,proposal['flow'])];origin=context['position'];direction=cast['request']['caster_direction']
 registry=bind(owner,e,context);targets=[]
 for t in within(registry,origin,500):
  if not registry.private and cast['generation_map'].get(t.actor)!=t.generation:continue
  dx=t.physical[0]-origin[0];dy=t.physical[1]-origin[1]
  if 0<=dx*math.cos(direction)+dy*math.sin(direction)and abs(-dx*math.sin(direction)+dy*math.cos(direction))<=300:targets.append(t)
 data=dict(receipt=ch['receipt'],event=context['event_id'],scope=list(context['scope']),count=len(targets),targets=[(t.actor,t.generation)for t in targets],flow=proposal['flow'],generation=proposal['generation'],policy=POLICY)
 out=[a for a in actions if a not in requests]
 for t in targets:out.append(dict(requests[0],target=t.actor,target_generation=t.generation,source_root=tx.EMPOWER,**{CAP:data},coefficient_policy=POLICY))
 return out

@lru_cache(maxsize=1)
def rush_source():
 import hashlib,json
 from native_career_described_motion import SOURCE,SOURCE_SHA
 raw=SOURCE.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('天香突进原动作捕获改变')
 row=next(r for r in json.loads(raw)['rows']if r['skill']==tx.RUSH)
 if row['behavior']!=121211 or row['status']!='excluded'or len(row['events'])!=1:raise ValueError('原天香突进动作形状改变')
 event=row['events'][0]
 if any(event[k]!=v for k,v in dict(type=6,dashType=5,target=1,distance=900,rotateAngle=0,verticalApproach=0,verticalToTarget=0,refPosType=1).items()):raise ValueError('原天香突进900cm/ref1来源不符')
 return row

def ground_spec(authority,action):
 e=authority.controller
 if not enabled(e)or authority.root!=tx.RUSH or authority.skill!=tx.RUSH or authority.ordinal!=1:return None
 from native_career_described_motion import _cast,SOURCE_SHA
 cast=_cast(authority)
 if cast is None:return None
 source=rush_source();matches=[a for a in cast.batch.actions if a['kind']=='movement'and a.get('mode')=='rush_forward']
 if len(matches)!=1 or action!=matches[0]or action['distance_cm']not in(1000,1500)or authority.behavior!=source['behavior']:raise ValueError('天香突进必须来自本次真实姿态Cast')
 return dict(signed_distance_cm=action['distance_cm'],source_root=tx.RUSH,source_sha256=SOURCE_SHA,
  original_distance_cm=900,original_ref_position_type=1,allow_exact_excluded=True,native_arrival_verified=False,
  policy='LOCAL 当前天香描述战斗10m/治疗15m，以原121211动作和四点地面路径结算；原900cm/ref1物理语义未恢复')
def coefficient(e,action,context,source):
 if enabled(e)and source==tx.CURTAIN and action['kind']=='owned_periodic_damage':
  ch=own(e.state).get('statuses',{}).get('channel')
  if(not ch or ch['root']!=tx.CURTAIN or context['root']!=0 or context['now']>ch['end_at']+ch['interval']
   or action['target']!=ch['target']or action['target_generation']!=ch['target_generation']):raise ValueError('玉帘周期必须来自当前已付款引导目标')
  checked=channel(e,dict(context,now=min(context['now'],ch['end_at'])))
  if checked is None:raise ValueError('玉帘周期原引导来源失效')
  from native_career_phase_sources import catalog
  data,leaves,_=catalog(e,e.stage_row(tx.BASIC,12112101))
  if leaves!=(12112101,):raise ValueError('玉帘LOCAL周期缺少原寒林第一式正系数')
  leaf=copy.deepcopy(data['nodes']['12112101']);leaf.update(id=tx.CURTAIN,group=tx.CURTAIN,has_logic=False,functions={},declared_subskills=[],selection=dict(distanceMin=0,distanceMax=3000,range=3000))
  data=copy.deepcopy(data);data['nodes']={str(tx.CURTAIN):leaf}
  return tx.CURTAIN,None,tx.CURTAIN,True,data
 meta=action.get(CAP)
 if meta is None:return None
 if(not enabled(e)or source!=tx.EMPOWER or context['root']!=tx.EMPOWER or meta['event']!=context['event_id']
  or meta['scope']!=list(context['scope'])or meta['flow']!=context['flow']or meta['generation']!=e.generation+1
  or (action['target'],action['target_generation'])not in meta['targets']or meta['count']!=len(meta['targets'])):raise ValueError('真实强化香痕本次Cast身份不符')
 ch=channel(e,context)
 if not ch or ch['receipt']!=meta['receipt']:raise ValueError('强化香痕真实原引导已失效')
 from native_career_phase_sources import catalog
 data,leaves,_=catalog(e,e.stage_row(tx.MARK,12114301))
 if leaves!=(12114301,):raise ValueError('原香痕末段正系数不符')
 leaf=copy.deepcopy(data['nodes']['12114301']);leaf.update(id=tx.MARK,group=tx.MARK,has_logic=False,functions={},declared_subskills=[],selection=dict(distanceMin=0,distanceMax=500,range=500))
 data=copy.deepcopy(data);data['nodes']={str(tx.MARK):leaf}
 return tx.MARK,None,tx.MARK,False,data
def damage_values(e,action,context,values):
 meta=action.get(CAP)
 if meta is None:return values
 out=dict(values,unblockable=1);out['damage_multiplier']*=2 if meta['count']==1 else 1
 if 12106201 in e.profile.get('_knack_deco_groups',()):out['crit_add']=.5
 return out
def finish_cast(e,proposal,action,context,routed):
 if not enabled(e)or proposal['spell']!=tx.EMPOWER or not any(CAP in a for a in routed):return action
 from native_career_action_owner import prepare_actions
 from native_career_owner_facts import _controls
 additional=[];registry=action.registry;team=False
 for q in action.quotes:
  plan=q['damage_plan']
  if plan['source_career_root']!=tx.EMPOWER or plan['damage']<=0:continue
  target=selected(registry,q['target']);armor,immune,_=_controls(e,context['scope'],target,context['now'],proposal['state'])
  additional.append(dict(kind='control',source_root=tx.EMPOWER,target=target.actor,control='launch',seconds=2))
  team=team or armor
 if team:
  additional.append(dict(kind='team_aura',source_root=tx.EMPOWER,duration=40,radius_cm=3000,external_attack_multiplier=1.05,require_authenticated_party=True))
 if not additional:return action
 # Recompute with the same detached original RNG; one final Store and one hit.
 return prepare_actions(e._career_cast_owner,e,[*routed,*additional],proposal['state'],context,registry=registry,cooldowns=e._career_cast_owner.cooldowns)
