"""逆骨尘身后落点：原目标朝向、真实地形、同Store位置包和发送回执。"""
import copy,hashlib,math
from native_career_action_read import now as action_now
from native_career_state_patch import _freeze
from native_career_mechanic_state import profile_fingerprint

ROOT=11141045
POLICY='LOCAL逆骨尘身后100cm沿已发布NPC朝向；四点地形与原F位置同步；发送ACK后更新妹妹坐标，原瞬移动画未验'


def _hash(value):return hashlib.sha256(repr(_freeze(value)).encode()).hexdigest()
def _signature(job):
 return _hash((id(job['owner']),id(job['service']),id(job['phase']),id(job['terrain']),job['raw'].hex(),
  {k:v for k,v in job.items()if k not in('owner','service','phase','terrain','raw','signature','notified','last_ready_action')}))
def _jobs(e):
 if not hasattr(e,'_xueyi_sister_command_jobs'):e._xueyi_sister_command_jobs={}
 return e._xueyi_sister_command_jobs


def _validate(e,job,*,committed=None):
 from native_career_target_registry import bind,selected
 from native_entry_motion import sample
 if committed is not None:
  from native_career_image_transfer import _valid,_ack
  _valid(committed);ack=_ack(committed)
  if(committed is not getattr(e,'_remote_image_projection',None)or committed.entry is not e
   or committed.owner is not job['owner']or committed.phase is not job['phase']or committed.raw!=job['raw']
   or committed.result.get('actual_remote_sister')is not True or job['ready']is None
   or ack is None or ack['accepted']is not True):raise ValueError('逆骨尘需要实际已提交镜像命中回执')
 service=job['service'];owner=job['owner'];service._live();entity=service.ledger()['entity']
 authorized=e.authorize(job['raw'])is job['phase']if committed is None else e.issued.get(job['raw'])is job['phase']and job['phase']['valid']is True
 if(job['signature']!=_signature(job)or e.scope!=job['scope']or e.generation!=job['generation']
  or profile_fingerprint(e.profile)!=job['profile']or not authorized
  or job['phase'].get('done')or committed is None and action_now(e)>=job['deadline']or service.e is not e or service.owner is not owner
  or owner.c.sister_owner is not service or owner.terrain is not job['terrain']
  or entity is None or (entity['actor'],entity['generation'],entity['summoned_at'],tuple(entity['position']))!=job['sister']):
  raise ValueError('逆骨尘原施放或妹妹生命周期已改变')
 target=selected(bind(owner,e,dict(scope=e.scope)),job['target'])
 if(target.generation!=job['target_generation']or target.physical!=job['target_position']
  or target.before.get('owned_facing_verified')is not True or target.before.get('owned_facing_radians')!=job['facing']):
  raise ValueError('逆骨尘目标位置、朝向或代次已改变')
 native=sample(owner,e.scope)
 if tuple((*native['physical_position'],native['position'][3]))!=job['origin']:
  raise ValueError('逆骨尘姐姐位置在等待地形时改变')
 return target


def prepare_context(owner,e,raw,phase,context):
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==11 and phase['root']==ROOT):return False
 from native_career_motion_owner import authorize_phase
 from native_career_target_registry import bind,selected
 from native_career_sister_owner import SisterOwner
 service=getattr(owner.c,'sister_owner',None)
 if type(service)is not SisterOwner or service.owner is not owner or service.e is not e:raise ValueError('逆骨尘真实妹妹来源缺失')
 jobs=_jobs(e);job=jobs.get(raw)
 if job is None:
  authorize_phase(owner,e,raw,phase,context)
  entity=service.ledger()['entity'];cast=owner.casts[(ROOT,phase['flow'])]
  target=selected(bind(owner,e,context),cast['request']['selected_target_id']);origin=tuple(context['position'])
  if target.physical[3]!=origin[3]or math.dist(target.physical[:3],origin[:3])>1500:raise ValueError('逆骨尘原1500cm施距或层级不符')
  facing=target.before.get('owned_facing_radians')
  if target.before.get('owned_facing_verified')is not True or type(facing)not in(int,float)or not math.isfinite(facing):
   raise ValueError('逆骨尘需要真实已发布NPC朝向')
  if entity is None or service.ledger()['pending']:raise ValueError('逆骨尘妹妹尚未送达')
  end=(round(target.physical[0]-100*math.cos(facing)),round(target.physical[1]-100*math.sin(facing)))
  # 瞬移只校验目标附近落点，不将两地连线当成可以穿越的运动路径。
  points=tuple(dict(key=f'xueyi-inverse:{phase["generation"]}:{phase["flow"]}:{i}',
   x=round(target.physical[0]+(end[0]-target.physical[0])*i/3),
   y=round(target.physical[1]+(end[1]-target.physical[1])*i/3),layer=origin[3])for i in range(4))
  ticket=owner.terrain.request(e.scope[2],e.actor,e.scope[1],list(points),target.wire[2])
  if not ticket:raise ValueError('逆骨尘地形查询未受理')
  job=dict(owner=owner,service=service,raw=raw,phase=phase,scope=e.scope,generation=e.generation,
   profile=profile_fingerprint(e.profile),sister=(entity['actor'],entity['generation'],entity['summoned_at'],tuple(entity['position'])),
   target=target.actor,target_generation=target.generation,target_position=target.physical,origin=origin,
   facing=facing,points=points,ticket=ticket,terrain=owner.terrain,started=action_now(e),
   deadline=min(phase['expires'],action_now(e)+3),ready=None,notified=False)
  job['signature']=_signature(job);jobs[raw]=job
 _validate(e,job)
 if job['ready']is None:
  answer=owner.terrain.take(job['ticket'])
  if answer is None:return True
  if type(answer)is not dict or answer.get('scene')!=e.scope[2]or len(answer.get('points',()))!=4:raise ValueError('逆骨尘四点地形回包不符')
  rows={p['key']:p for p in answer['points']};previous=job['target_position'][2]
  if len(rows)!=4:raise ValueError('逆骨尘地形键重复')
  for q in job['points']:
   p=rows[q['key']];z=p['physical_z'];wz=p['wire_z']
   if(p.get('ok')is not True or any(p.get(k)!=q[k]for k in('x','y','layer'))
    or any(type(v)not in(int,float)or not math.isfinite(v)for v in(z,wz))or abs(z-previous)>80):
    raise ValueError('逆骨尘落点不在可用地形')
   previous=z
  job['ready']=dict(physical=(q['x'],q['y'],z,q['layer']),wire=(q['x'],q['y'],round(wz),q['layer']))
  job['signature']=_signature(job)
 return False


def validate_waiting(action,raw,job):
 """公共首次 DEFAULT 认证复用原妹妹、目标和 terrain job 来源。"""
 from native_career_sister_owner import SisterOwner
 from native_dungeon_units import rows,position
 e=action.entry;phase=job['phase'];owner=action.owner;service=job['service'];c=owner.c
 action.boundary.validate(owner.document_mechanics)
 if(_jobs(e).get(raw)is not job or job['owner']is not owner or job['raw']!=raw
  or e.issued.get(raw)is not phase or phase['root']!=ROOT or phase['kind']!='default'
  or phase['valid']is not True or job['started']!=action.at or job['origin']!=action.position
  or phase.get('done')or phase['generation']!=e.generation or action.at>phase['expires']
  or job['ready']is not None or job['notified']):
  raise ValueError('逆骨尘首次发放缺少同动作未完成原地形任务')
 if(job['signature']!=_signature(job)or e.scope!=job['scope']or action.scope!=job['scope']
  or e.generation!=job['generation']or profile_fingerprint(e.profile)!=job['profile']
  or not action.at<job['deadline']or type(service)is not SisterOwner
  or service.e is not e or service.owner is not owner or c.sister_owner is not service
  or owner.terrain is not job['terrain']or service.scope!=action.scope
  or service.nonce!=c.session_nonce or service.connection is not service._connection
  or service.initial_profile!=job['profile']or c.active[0].entry_skills is not e
  or c.profile is not e.profile or c.role['career']!=11 or c.role['actor_id']!=e.actor
  or e.profile.get('_description_semantics_enabled')is not True or owner.mall.actor!=e.actor
  or c.scene_ready is not True or c.npcs.scene!=action.scope[2]or owner.store.state.powers[0][0]<=0):
  raise ValueError('逆骨尘原施放或妹妹生命周期已改变')
 entity=service.ledger()['entity']
 if entity is None or(entity['actor'],entity['generation'],entity['summoned_at'],tuple(entity['position']))!=job['sister']:
  raise ValueError('逆骨尘原施放或妹妹生命周期已改变')
 # Relay 已退出动作域，目标和姐姐姿态使用同一封存边界，不读取较晚 sample/clock。
 captured=action.before.targets.get(job['target'])
 if captured is None:raise ValueError('逆骨尘原目标不在动作捕获中')
 node,before=captured
 if(dict(rows(owner)).get(job['target'])is not node or node!=before or id(node)!=job['target_generation']
  or position(before,action.at)[0]!=job['target_position']
  or before.get('owned_facing_verified')is not True or before.get('owned_facing_radians')!=job['facing']):
  raise ValueError('逆骨尘目标位置、朝向或代次已改变')
 pending=owner.terrain.waiting.get(job['ticket'])
 if(pending is None or pending[1]['scene']!=action.scope[2]or pending[1]['actor']!=str(e.actor)
  or pending[1]['map_id']!=action.scope[1]or pending[1]['points']!=list(job['points'])):
  raise ValueError('逆骨尘首次发放缺少原四点 terrain ticket')
 return job


def poll_one(e,raw,job,*,notify=True):
 if _jobs(e).get(raw)is not job:return []
 try:
  _validate(e,job)
  waiting=prepare_context(job['owner'],e,raw,job['phase'],dict(scope=job['scope'],position=job['origin']))
 except ValueError as error:
  _jobs(e).pop(raw,None);job['owner'].emit('xueyi_inverse_ground_rejected',reason=str(error),flow=job['phase']['flow'])
  if e.authorize(raw)is job['phase']and not job['phase'].get('done'):e.cancel('xueyi_inverse_ground_rejected')
  return []
 if not waiting and not job['notified']:
  if notify:job['notified']=True
  return [raw]
 return []


def poll(e):
 out=[]
 for raw,job in list(getattr(e,'_xueyi_sister_command_jobs',{}).items()):out.extend(poll_one(e,raw,job))
 return out


def prepare_phase(p,state,store):
 from native_xueyi_fusion import heal_phase
 if p.controller.profile['id']!=11 or p.issued['root']!=ROOT:return heal_phase(p,state,store)
 if p.facts.get('sister_retired_after_committed_remote_hit')is True:return None
 installed=getattr(p.controller,'_xueyi_inverse_committed',{}).get(id(p.issued))
 if installed is not None:
  phase,service,scope=installed
  if phase is not p.issued or scope!=p.scope or service is not p.owner.c.sister_owner:raise ValueError('逆骨尘已提交同段来源改变')
  return heal_phase(p,state,store)
 e=p.controller;job=next((j for j in _jobs(e).values()if j['phase']is p.issued),None)
 if job is None or job['ready']is None:raise ValueError('逆骨尘结算缺同次地形落点')
 # 已提交的远端HP由原回执期限约束；地形期限只管产生这次攻击前的等待。
 _validate(e,job,committed=getattr(e,'_remote_image_projection',None));service=job['service'];row=service.ledger(state)
 from native_career_sister_follow import driver
 from npc_protocol import build_npc_position_sync
 packet=build_npc_position_sync(row['entity']['actor'],*job['ready']['wire'])
 row['entity'].pop('follow_motion',None)
 driver(service)._out(row,'blink',(packet,),physical=job['ready']['physical'],wire=job['ready']['wire'],command=POLICY)
 proposal=service._prepare('follow','inverse:'+p.facts['event_id'],state,row,packets=(packet,),store_draft=store,
  applied=[dict(kind='owned_sister_inverse_position',source_root=ROOT,policy=POLICY)])
 return heal_phase(p,state,store,proposal)


def installed(commit):
 proposal=commit.sister_command
 if proposal is None:
  if commit.phase.facts.get('sister_retired_after_committed_remote_hit')is True:
   jobs=_jobs(commit.phase.controller)
   for raw,job in list(jobs.items()):
    if job['phase']is commit.phase.issued:jobs.pop(raw)
  return ()
 result=proposal.service.owner.c.sister_runtime.installed(proposal,committed_store=commit.store,action=commit.action)
 if commit.phase.issued['root']==ROOT:
  ledger=commit.phase.controller.__dict__.setdefault('_xueyi_inverse_committed',{})
  ledger[id(commit.phase.issued)]=(commit.phase.issued,proposal.service,commit.phase.scope)
  while len(ledger)>64:ledger.pop(next(iter(ledger)))
 jobs=_jobs(commit.phase.controller)
 for raw,job in list(jobs.items()):
  if job['phase']is commit.phase.issued:jobs.pop(raw)
 return result['packets']


def order_packets(e,phase,packets):
 if e.profile['id']!=11 or phase['root']!=ROOT:return packets
 return [p for p in packets if int.from_bytes(p[4:8],'big')==0xf]+[p for p in packets if int.from_bytes(p[4:8],'big')!=0xf]
