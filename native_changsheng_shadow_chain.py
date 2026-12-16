"""Exactly transferred unspent CSfive native stages;no synthetic Entry.issued.

A real manual-input Source,actual paid shadow Cast/return DEFAULT Store,
original CS actor native ground/transport cap precede every owned Tick.
Every stage has one owner;actual retake moves remaining back to manual C2S.
"""
from dataclasses import dataclass,replace
import copy,json,math
from native_changsheng_shadow_owner import KEY,FIVE,ROOT,_hash,_branch,_pos
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import bind,selected,validate as validate_target

CAP='changsheng_shadow_chain';POLICY='actual manualCSfive remainingbudget/ownedCSactor;LOCAL existingEntry .8 hold/native puppet cadence unrecovered;no new playerinputs'
_SEAL=object()
@dataclass(frozen=True)
class Chain:
 seal:object;service:object;source:object;target:object;stages:tuple;rows:tuple;until:float;token:str;signature:str
 def __deepcopy__(self,memo):return self

def _signature(c):return _hash((id(c.service),id(c.source),c.target.actor,c.target.generation,id(c.target.node),c.stages,c.rows,c.until,c.token))

def _caps(s):
 if not hasattr(s,'chain_caps'):s.chain_caps={};s.chain_pending={};s.chain_frames={}
 now=s.owner.clock();s.chain_pending={k:c for k,c in s.chain_pending.items()if now<c.until}
 if len(s.chain_caps)>128:s.chain_caps={k:c for k,c in s.chain_caps.items()if now<c.until}
 s.chain_frames={k:f for k,f in s.chain_frames.items()if now<f['cap'].until}
 return s.chain_caps

def _valid(c,*,need_active=True):
 if type(c)is not Chain or c.seal is not _SEAL or c.signature!=_signature(c):raise ValueError('Sealed original CS remaining-stage source required')
 s=c.service;s.live();e=s.e
 from native_changsheng_five_source import _signature as original_sig,_SEAL as ORIGINAL_SEAL
 from native_career_cast_bridge import _payload
 from native_career_sequence import _payload as sequence_payload,_source_stage
 if(c.source.seal is not ORIGINAL_SEAL or c.source.signature!=original_sig(c.source)or c.source.profile!=profile_fingerprint(e.profile)
  or _payload(c.source.cast)!=c.source.cast.payload_sha256 or sequence_payload(c.source.sequence)!=c.source.sequence.payload_sha256
  or tuple(_source_stage(e,FIVE,sid)for sid in c.stages)!=c.rows):raise ValueError('Original unspent CS numeric/behavior/selection source changed')
 if need_active:
  if _caps(s).get(c.token)is not c or s.owner.clock()>=c.until:raise ValueError('CS transferred budget owner expired')
  current=selected(bind(s.owner,e,dict(scope=s.scope)),c.target.actor)
  if current.generation!=c.target.generation or current.registry.private and current.node is not c.target.node or not current.registry.private and current.before.get('point_id')!=c.target.before.get('point_id'):raise ValueError('Original CS target lifetime changed')
 return s

def _sequence(c,index,now):
 return dict(root=FIVE,owner_actor=c.service.e.actor,scope=list(c.service.scope),flow=c.source.flow,generation=c.source.generation,
  next_ordinal=index+1,ends_at=c.until,target=c.target.actor,source_cap=c.token)

def facts(s,context):
 _caps(s);out=copy.deepcopy(context);b=s.base();row=b.get('row');r=(b.get('chain')or{})
 if out.get('root')!=ROOT or not row or row['phase']!='active'or not row['transport_confirmed']:return out
 own=(s.e.state or{}).get('career_semantics',{}).get('12',{}).get('statuses',{}).get('shadow')
 if not own:return out
 now=s.owner.clock()
 if own.get('mode')=='casting':
  c=_caps(s).get(r.get('token'))
  if c is not None and r.get('owner')=='shadow'and r.get('next_index',5)<5:
   _valid(c);out['active_shadow_sequence']=_sequence(c,r['next_index'],now)
  return out
 from native_changsheng_five_source import transferable,SPECS
 source=transferable(s.e,s.scope,now)
 if source is None:return out
 target=selected(bind(s.owner,s.e,dict(scope=s.scope)),source.cast.mechanic_context['target'])
 # ExistingLOCAL Entry .8 hold per originalstage plus5sec actor/ground
 # delivery budget. Actor never extends after this bounded source admission.
 stages=SPECS[(12,FIVE)][source.index+1:]
 from native_career_sequence import _source_stage
 rows=tuple(_source_stage(s.e,FIVE,sid)for sid in stages)
 until=now+5+sum(max(.8,float(st.get('hold',.8)))for st in source.sequence.plan['stages'])*len(stages)
 token='cs-chain:'+_hash((s.scope,s.nonce,source.flow,source.generation,source.index,target.actor,target.generation,out['flow']))
 key=(out['flow'],out['generation']);c=s.chain_pending.get(key)
 if c is None:
  if len(s.chain_pending)>=16:raise ValueError('Bounded actual CS transfer queue full')
  c=Chain(_SEAL,s,source,target,tuple(stages),rows,until,token,'');c=replace(c,signature=_signature(c));s.chain_pending[key]=c
 _valid(c,need_active=False);out['active_sequence']=_sequence(c,source.index+1,now);return out

def source(s,commit,b,operations):
 requests=[a for a in operations if a.get('kind')=='sequence_handoff']
 if not requests:return None
 if len(requests)!=1:raise ValueError('One actual CS manual budget handoff required')
 req=requests[0];ctx=commit.cast.mechanic_context;direction=req['direction'];row=b['row'];now=s.owner.clock()
 if direction=='player_to_owned_shadow':
  c=s.chain_pending.get((ctx['flow'],ctx['generation']))
  if c is None or req['sequence']!=_sequence(c,c.source.index+1,now):raise ValueError('Actual manual source handoff token differs')
  _valid(c,need_active=False)
  from native_changsheng_five_source import transferable
  if transferable(s.e,s.scope,now)is not c.source:raise ValueError('Manual remaining budget changed before handoff Store')
  b['chain']=dict(token=c.token,owner='await_return',next_index=c.source.index+1,next=now+.8,source_generation=c.source.generation)
  b['returning']=dict(flow=ctx['flow'],generation=ctx['generation'],position=tuple(row['physical']),token='cs-handoff-return:'+_hash((c.token,ctx['event_id'])),handoff='player_to_owned_shadow')
  native=__import__('native_entry_motion').sample(s.owner,s.scope);physical=_pos((*native['physical_position'],native['position'][3]));wire=_pos(native['position'])
  token='cs-chain-ground:'+_hash((c.token,physical));points=tuple(dict(key=token+':'+str(i),x=physical[0],y=physical[1],layer=physical[3])for i in range(4))
  ticket=s.owner.terrain.request(s.scope[2],s.e.actor,s.scope[1],list(points),wire[2])
  if not ticket:raise ValueError('Actual handoff actor ground query unavailable')
  s.jobs[token]=dict(token=token,ticket=ticket,terrain=s.owner.terrain,points=points,physical=physical,wire=wire,deadline=now+5,committed_source_pose=True)
  b['chain']['ground']=token;b['chain']['position']=physical;b['chain']['wire']=wire;row['until']=c.until
 elif direction=='owned_shadow_to_player':
  r=b.get('chain');c=_caps(s).get((r or{}).get('token'))
  if c is None or r['owner']!='shadow'or req['sequence']!=_sequence(c,r['next_index'],now):raise ValueError('Actual current shadow unspent budget required')
  _valid(c);r['owner']='retake_pending'
  b['returning']=dict(flow=ctx['flow'],generation=ctx['generation'],position=tuple(row['physical']),token='cs-retake-return:'+_hash((c.token,ctx['event_id'])),handoff='owned_shadow_to_player')
 else:raise ValueError('Unknown CS source handoff direction')
 return s.plan('handoff_cast',b,commit.store,source=commit.action)

def install_source(s,p):
 r=p.after.get('chain')
 if not r or p.kind!='handoff_cast':return
 if r['owner']=='await_return':
  c=next((c for c in s.chain_pending.values()if c.token==r['token']),None)
  if c is None:raise ValueError('Actual approved manual transfer source missing after Store')
  from native_changsheng_five_source import transfer_installed
  transfer_installed(c.source,p.source);_caps(s)[c.token]=c
  s.chain_pending={k:v for k,v in s.chain_pending.items()if v is not c}

def phase(s,commit,b):
 r=b.get('returning');chain=b.get('chain')
 if not r or 'handoff'not in r:return None
 if not chain or _caps(s).get(chain['token'])is None:raise ValueError('Actual transferred CS budget missing')
 c=_caps(s)[chain['token']];_valid(c)
 if commit.motion is None:raise ValueError('Actual handoff/retake player ground phase required')
 if r['handoff']=='player_to_owned_shadow':
  b['row'].update(phase='ground',physical=chain['position'],wire=chain['wire'],ground=chain['ground'],transport_confirmed=False)
  chain['owner']='await_transport';b['returning']=None
  return s.plan('handoff_phase',b,commit.store,source=commit.action)
 packet=s.packet(b['row'],0);b['row']['phase']='missing';b['row']['transport_confirmed']=False;b['returning']=None;chain['owner']='player'
 b['outbox']=dict(token='cs-retake-remove:'+c.token,packet=packet.hex(),operation='remove',until=s.owner.clock()+5)
 return s.plan('retake_phase',b,commit.store,source=commit.action,packets=(packet,))

def after_install(s,p):
 install_source(s,p)
 if p.kind=='retake_phase':
  r=p.after['chain'];c=_caps(s)[r['token']]
  from native_changsheng_five_source import resume_installed
  resume_installed(s,c.token,c.source,p.source,r['next_index'])

def promoted(b,now):
 r=b.get('chain')
 if r and r.get('owner')=='await_transport':r.update(owner='shadow',next=now+.8)

def prepare_tick(e,state,facts,registry):
 from native_changsheng_shadow_owner import get
 owner=getattr(e,'_career_cast_owner',None);s=get(owner,e)if owner is not None else None
 if s is None:return state,[]
 b=_branch(state);r=b.get('chain');row=b.get('row');now=e.clock()
 if not r or r.get('owner')!='shadow'or not row or row['phase']!='active'or not row['transport_confirmed']or now<r['next']:return state,[]
 c=_caps(s).get(r['token'])
 try:
  _valid(c);target=selected(registry,c.target.actor)
  if target.generation!=c.target.generation or registry.private and target.node is not c.target.node or not registry.private and target.before.get('point_id')!=c.target.before.get('point_id'):raise ValueError('Original CS target respawned')
 except ValueError:
  out=copy.deepcopy(state);out[KEY]['chain']['owner']='cancelled';out[KEY]['row']['until']=now;return out,[]
 index=r['next_index'];sid=__import__('native_changsheng_five_source').SPECS[(12,FIVE)][index]
 if sid not in c.stages:raise ValueError('CS budget cannot replay an already spent original stage')
 from native_career_mechanic_facts import augment
 ctx=augment(s.owner,e,facts,root=FIVE,flow=c.source.flow,generation=c.source.generation,ordinal=index+1,phase=sid,event_id=f'cs-shadow-before:{c.token}:{index}',row=c.rows[c.stages.index(sid)])
 ctx.update(input_segment=index+1,input_phase=1,damage_source='owned_shadow',damage_source_actor=row['actor'],position=tuple(row['physical']),powers=facts['powers'],damage_attempt=True)
 ctx.setdefault('effect_owners',{})['fengling_boost']='changsheng'
 from native_career_mechanic_dispatch import Builder
 builder=Builder(e.profile,state,ctx);before=builder.add('before_damage');batch=builder.finish();out=batch.apply_to_state(state)
 out[KEY]['chain']['next_index']=index+1;out[KEY]['chain']['next']=now+.8
 if index==4:out[KEY]['chain']['owner']='done';out[KEY]['row']['until']=now
 mods=before.modifiers if before else{}
 a=dict(kind='followup_damage',source_root=FIVE,target=target.actor,trigger_recursive=False,
  multiplier=mods.get('damage_multiplier',1),determination_multiplier=mods.get('dingli_multiplier',1),coefficient_policy=POLICY,
  **{CAP:c.token},shadow_index=index,shadow_actor=row['actor'],shadow_origin=tuple(row['physical']))
 s.chain_frames[(c.token,index)]=dict(cap=c,context=ctx,action=copy.deepcopy(a),before=copy.deepcopy(b))
 return out,[a]

def _action(e,action,context):
 owner=getattr(e,'_career_cast_owner',None);s=getattr(owner.c,'_career_changsheng_shadow_owner',None)if owner is not None else None
 if s is None:raise ValueError('Actual CS shadow owner required')
 frame=getattr(s,'chain_frames',{}).get((action.get(CAP),action.get('shadow_index')))
 if frame is None or frame['action']!=action:raise ValueError('Exact prepared one-stage CS damage action required')
 c=frame['cap'];_valid(c);b=s.base();r=b.get('chain');row=b.get('row')
 if(not r or r['token']!=c.token or r['owner']!='shadow'or r['next_index']!=action['shadow_index']or row['phase']!='active'
  or not row['transport_confirmed']or tuple(row['physical'])!=tuple(action['shadow_origin'])or context['scope']!=s.scope):raise ValueError('CS shadow stage owner/pose/budget changed')
 return s,c,frame

def coefficient(e,action,context,source):
 if CAP not in action:return None
 s,c,f=_action(e,action,context)
 if source!=FIVE:raise ValueError('CS chain cannot authorize other root')
 sid=__import__('native_changsheng_five_source').SPECS[(12,FIVE)][action['shadow_index']];row=c.rows[c.stages.index(sid)]
 from native_dungeon_damage import player_from_profile,_raw_node
 data=player_from_profile(e.profile,e.actor,position=context['position']).skill_catalog;base=_raw_node(e.row(FIVE));native=_raw_node(row)
 base.update(fields=copy.deepcopy(native['fields']),selection=dict(distanceMin=0,distanceMax=6000,range=6000),has_logic=False,functions={},declared_subskills=[]);data['nodes'][str(FIVE)]=base
 return FIVE,None,FIVE,False,data

def caster(e,action,context,value):
 if CAP not in action:return value
 _action(e,action,context);return replace(value,position=tuple(action['shadow_origin']),attack_source_actor=action['shadow_actor'],adapter_notes=(*value.adapter_notes,POLICY))

def metadata(action):
 return({CAP:action[CAP],'shadow_index':action['shadow_index'],'damage_source_actor':action['shadow_actor'],'shadow_origin':action['shadow_origin'],
  'original_numeric_leaf':__import__('native_changsheng_five_source').SPECS[(12,FIVE)][action['shadow_index']]}if CAP in action else{})

def finish_actions(e,action,routed,state,context,registry):
 requests=[a for a in routed if CAP in a]
 if not requests:return action,list(routed)
 if len(requests)!=1:raise ValueError('One actual CS owned stage per Tick')
 a=requests[0];s,c,frame=_action(e,a,context);quotes=[q for q in action.quotes if q['damage_plan'].get(CAP)==c.token]
 if len(quotes)!=1:return action,list(routed)
 q=quotes[0];plan=q['damage_plan'];ctx=copy.deepcopy(frame['context']);ctx.update(event_id=f'cs-shadow-hit:{c.token}:{a["shadow_index"]}',hit=plan['damage']>0,damage=plan['damage'],target=q['target'],target_powers={0:tuple(plan['new_hp'])},powers=context['powers'],last_phase=a['shadow_index']==4,combo_id=c.token)
 from native_career_mechanic_dispatch import Builder
 builder=Builder(e.profile,state,ctx);builder.add('hit');batch=builder.finish();after=batch.apply_to_state(state)
 # Requote original clones only;actual control/resource hit callbacks remain
 # one sameStore. No second RNG is installed and HP/RNG must match bytewise.
 extra=[a for a in batch.actions if a['kind']!='resource_owner_claim'and not(plan['killed']and a['kind']=='control')]
 from native_career_action_owner import prepare_actions,_fingerprint
 new=prepare_actions(action.owner,e,[*routed,*extra],after,context,registry=registry,cooldowns=action.owner.cooldowns)
 if new.quotes!=action.quotes or new.rng_after!=action.rng_after:raise ValueError('CS sameevent hit callbacks changed original HP/RNG quote')
 powers=dict(new.power_changes);powers.update(batch.power_changes());new=replace(new,power_changes=tuple(sorted(powers.items())),payload_sha256='')
 return replace(new,payload_sha256=_fingerprint(new)),[*routed,*extra]

def validate_proposal(p):
 for q in p.quotes:
  plan=q['damage_plan'];token=plan.get(CAP)
  if token is None:continue
  s=getattr(p.owner.c,'_career_changsheng_shadow_owner',None);frame=getattr(s,'chain_frames',{}).get((token,plan['shadow_index']))
  if frame is None:raise ValueError('CS source stage lost its actual prepared frame')
  _action(p.controller,frame['action'],dict(scope=p.scope));target=selected(p.registry,q['target'])
  if target.generation!=q['generation']or q['target']!=frame['cap'].target.actor:raise ValueError('CS stage target lifetime changed before Store')

def visual_packets(s,state,action):
 if action is None:return[]
 packets=[]
 from skill_protocol import build_cast_visual_probe
 from skill_behavior_protocol import with_behavior
 for q in action.quotes:
  plan=q['damage_plan'];token=plan.get(CAP)
  if token is None:continue
  c=_caps(s)[token];sid=plan['original_numeric_leaf'];row=c.rows[c.stages.index(sid)]
  packets.append(with_behavior(build_cast_visual_probe(sid,plan['damage_source_actor'],c.source.flow,routine=0x101),row['behaviorID']))
 return packets
