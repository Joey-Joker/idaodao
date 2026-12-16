"""Source-qualified Yihua image reposition/retreat requests.

Uses the existing original image owner/terrain/outbox. Reposition is LOCAL
original DA3 sync,not a recovered travel animation. Never refreshes its lease.
"""
import copy
from native_career_image_owner import _source,_branch,_hash,NS
from native_career_target_registry import selected

def prepare(owner,source):
 context,operations,action,draft=_source(owner.owner,owner.e,source)
 requests=[a for a in operations if a.get('kind')=='delegate_mechanic'and a.get('feature')=='dayin.follow']
 if not requests:return None
 if context.get('root')!=20007001 or context['root']not in owner.e.profile.get('skills',()):raise ValueError('Actual Shuyu follow source root required')
 # LOCAL 群攻择一：优先实际命中的选中目标，否则使用实际命中顺序首个。
 # requests 均来自已封签阶段的逐目标命中，不增加幻象或刷新原寿命。
 request=next((a for a in requests if a['target']==context.get('target')),requests[0])
 state,b=owner._base(action.state);row=b['entities'].get('dayin');reason=None
 if b['outbox']:reason='Prior original image native transport is pending'
 elif not row or row['phase']!='active'or owner.owner.clock()>=row['until']:reason='No active delivered Dayin image'
 elif any(a.get('image_actor')!=row['actor']or a.get('until')!=row['until']for a in requests):raise ValueError('Follow actual image identity/lifetime differs')
 if reason:return owner._plan('follow_deferred',b,state,source=action,draft=draft,deferred=[dict(a,executed=False,reason=reason)for a in requests])
 target=selected(owner._live(),request.get('target'))
 key=f'follow:{context["root"]}:{context["generation"]}:{context["flow"]}:{context.get("ordinal",0)}'
 if key in b['once']:return None
 token='image-follow-ground:'+_hash((owner.scope,key,row['actor'],target.generation,target.physical))
 try:g=owner._query('dayin',row['actor'],target,token)
 except(ValueError,OSError)as error:return owner._plan('follow_deferred',b,state,source=action,draft=draft,deferred=[dict(a,executed=False,reason=str(error))for a in requests])
 row.update(phase='ground',job=g.token,revision=row['revision']+1,follow_source=key,follow_target=target.actor,follow_target_generation=target.generation)
 b['once']=(b['once']+[key])[-128:]
 return owner._plan('follow',b,state,source=action,draft=draft,targets=[target],jobs=[g],handled=requests)

def prepare_original_retreat(owner,source):
 """Consume ONLY the current original PreCast PuppetRetreat(0) literal.

 LOCAL outcome retires owned index0 using original raw0;it does not pretend
 the missing return-skill animation was played or teleport the player.
 """
 from native_career_cast_bridge import Commit as CastCommit
 if type(source)is not CastCommit:return None # PreCast is once per cast,not each damage phase.
 context,operations,action,draft=_source(owner.owner,owner.e,source)
 root=context.get('root');row=owner.e.stage_row(root,root)
 frames=row.get('functions',{}).get('PreCastFunc',{}).get('frames',())
 found=[]
 for frame in frames:
  # Conditional original operations need their accepted PreCast receipt.
  # Do not reevaluate unknown original conditional frames from a tooltip.
  if any(c.get('operation_name',c.get('name'))!='None'or c.get('arguments')for c in frame.get('conditions',())):continue
  for cell in frame.get('operations',()):
   if cell.get('operation_name',cell.get('name'))!='PuppetRetreat':continue
   args=cell.get('arguments',());values=[x.get('value')for x in args]
   if values==['0']:found.append(cell)
 if len(found)!=1:return None
 state,b=owner._base(action.state);entity=b['entities'].get('dayin')
 if not entity or entity['index']!=0 or entity['phase']=='missing':return None
 if b['outbox']:return owner._plan('retreat_deferred',b,state,source=action,draft=draft,deferred=[dict(kind='original_PuppetRetreat',index=0,executed=False,reason='Prior original image outbox pending')])
 packets=()
 if entity.get('wire'):
  packet=owner._packet(entity,0);packets=(packet,);entity['phase']='removing';b['outbox']=dict(token='image-original-retreat:'+_hash((entity['actor'],context['event_id'])),packet=packet.hex(),purpose='dayin',operation='remove',until=owner.owner.clock()+5.)
 else:entity['phase']='missing'
 return owner._plan('original_retreat_local_remove',b,state,source=action,draft=draft,packets=packets,handled=[dict(kind='original_PuppetRetreat',index=0,source_root=root,original_return_animation_executed=False,policy='LOCAL retire index0 with original raw0')])
