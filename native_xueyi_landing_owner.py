"""已送达妹妹的落地聚拢：真实敌人、四点地形与原Tick单次Store。"""
import copy,math

ROOT=11141068
MARK='xueyi_landing_parent'


def facts(e,context,registry):
 if e.profile['id']!=11:return context
 from native_career_target_registry import within
 from native_career_owner_facts import _controls
 sister=context.get('sister')
 if not sister or not sister['exists']:return context
 from native_career_event_read import values
 state,_,_=values(e,context)
 rows=[]
 for target in within(registry,sister['position'],600):
  armor,immune,origin=_controls(e,registry.scope,target,context['now'],state)
  rows.append(dict(actor=target.actor,generation=target.generation,scope=registry.scope,
   alive=True,hostile_verified=True,position=target.physical,control_immune=immune))
 return dict(context,hostiles_verified=True,hostiles=rows)


def gather_center(authority,request):
 if MARK not in request:return None
 from native_career_target_motion import EffectAuthority
 import native_career_action_owner as actions
 from native_career_sister_owner import SisterOwner
 if type(authority)is not EffectAuthority or type(authority.source)is not actions.ActionsProposal:
  raise ValueError('妹妹聚拢必须使用真实落地Tick的封印动作')
 proposal=authority.source;e=proposal.controller;actions.validate(proposal,cooldowns=proposal.owner.cooldowns)
 service=getattr(proposal.owner.c,'sister_owner',None)
 if type(service)is not SisterOwner or service.e is not e or service.owner is not proposal.owner:
  raise ValueError('妹妹落地原实体来源不符')
 row=service.ledger();entity=row['entity']
 pending=(e.state or{}).get('career_semantics',{}).get('11',{}).get('counters',{}).get('summon_pending')
 from native_xueyi_fusion import summon_root
 if(entity is None or row['pending']or pending is None or request[MARK]!=pending['parent_cast']
  or row.get('landing_parent')!=pending['parent_cast']or row['revision']<=pending['before_revision']
  or request.get('source_root')!=summon_root(e.profile)or request.get('sister_actor')!=entity['actor']
  or request.get('sister_revision')!=row['revision']or tuple(request['landing_center'])!=tuple(entity['position'])
  or request['mode']!='pull_to_effect_center'):
  raise ValueError('妹妹送达ACK、落点、代次或施放来源改变')
 from native_career_target_registry import selected
 target=selected(proposal.registry,request['target'])
 if target.generation!=request['target_generation']or target.physical[3]!=entity['position'][3]or math.dist(target.physical[:3],entity['position'][:3])>600:
  raise ValueError('妹妹聚拢目标离开原600cm范围或刷新')
 return tuple(entity['position'])


def prepare_motion(e,action,context,store,routed):
 requests=[copy.deepcopy(a)for a in routed if MARK in a]
 if not requests:return None
 from native_career_target_motion_bridge import begin_or_ready
 ctx=dict(context,target_motion_actions=requests,event_id='xueyi-landing:'+requests[0][MARK],
  target_generation_map={a['target']:a['target_generation']for a in requests})
 return begin_or_ready(action.owner,e,action,ctx,store_draft=store)
