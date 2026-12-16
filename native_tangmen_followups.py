"""真实形神合安置与自替身原施放来源；衍生攻击共享原 ActionOwner/Store。"""
from dataclasses import dataclass,replace
import copy,math
from native_career_mechanic_state import profile_fingerprint
from native_career_sequence import _sha
from native_career_target_registry import bind,selected,within

SHAPE=14109001;SUB=14111001;EXPLODE=14113001;PLACE=14110001;COATTACK=(14101001,14103001,14114001,14119001)
CAP='tangmen_followup_cap';_SEAL=object()
POLICY='LOCAL current Tangmen coattack one original numeric hit per actual first impact target;auto Explosion two original numeric root phases/.3s;actual puppet transport ground only'

def enabled(e):return e.profile.get('_description_semantics_enabled')is True and e.profile['id']==4
def own(state):return(state or{}).get('career_semantics',{}).get('4',{})
def _table(e,name):
 rows=getattr(e,name,None)
 if rows is None:rows={};setattr(e,name,rows)
 return rows
def _save(rows,key,value):
 rows[key]=value
 while len(rows)>128:rows.pop(next(iter(rows)))
def cast_key(root,generation,flow):return f'{root}:{generation}:{flow}'

@dataclass(frozen=True)
class Source:
 seal:object;key:str;commit:object;owner:object;entry:object;scope:tuple;profile:str;nonce:object
 root:int;flow:int;generation:int;until:float;ground:object;generations:tuple;origin:tuple
 def __deepcopy__(self,memo):return self

def _source(e,key,context):
 s=_table(e,'_tangmen_followup_sources').get(key)
 if s is None:raise ValueError('Actual committed Tangmen followup source required')
 from native_career_cast_bridge import Commit,_SEAL as CAST_SEAL,_payload
 c=s.commit;o=s.owner
 if(s.seal is not _SEAL or type(c)is not Commit or c.seal is not CAST_SEAL or c.cast.payload_sha256!=_payload(c.cast)
  or s.entry is not e or o.c.active[0].entry_skills is not e or o.c.profile is not e.profile
  or s.profile!=profile_fingerprint(e.profile)or s.scope!=e.scope or s.scope!=tuple(context['scope'])
  or getattr(o.c,'session_nonce',None)!=s.nonce or not o.c.scene_ready or not o.active()or o.store.state.powers[0][0]<=0
  or not e.clock()<s.until or c.action.token not in getattr(e,'_career_action_installed',{})):
  raise ValueError('Original Tangmen followup source scope/profile/lifetime changed')
 row=o.casts.get((s.root,s.flow))
 if not row or row.get('charged')is not True or row.get('entry_controller')!=id(e)or row.get('entry_generation')!=s.generation:
  raise ValueError('Original paid Tangmen source Cast changed')
 return s

def cast_facts(e,facts):
 if enabled(e):facts=movement_facts(e,e._career_cast_owner,facts)
 if not enabled(e)or facts['root']not in COATTACK:return facts
 shape=own(e.state).get('statuses',{}).get('xingshen')
 if not shape or not facts['now']<shape['until']:return facts
 from native_career_tangmen_channels import _puppet
 o=e._career_cast_owner;p=_puppet(o,e,facts);bridge=o.c.puppet_bridge
 proof=bridge.coattack_ground(facts)
 _save(_table(e,'_tangmen_coattack_ground'),(facts['root'],facts['flow']),proof)
 out=copy.deepcopy(facts);out.update(coattack_owner_admitted=True,coattack_placement_owner_verified=True,
  coattack_puppet_position=proof.physical,puppet=p)
 return out

def movement_facts(e,owner,facts):
 if not enabled(e):return facts
 from native_movement_state import MovementState
 movement=owner.c.active[0].movement
 if type(movement)is not MovementState or movement.actor!=e.actor:raise ValueError('Actual Tangmen input movement owner required')
 out=copy.deepcopy(facts);out['moving']=movement.moving
 out.setdefault('fact_origins',{})['moving']='actual validated owner4/C path and stop input;no native velocity inferred'
 return out

def record_cast(commit,proposal):
 e=commit.cast.controller
 if not enabled(e):return
 root=proposal['spell'];key=cast_key(root,proposal['generation'],proposal['flow'])
 meta=own(commit.action.state);shape=meta.get('statuses',{}).get('coattack:'+key)
 auto=meta.get('counters',{}).get('sub_auto_explosion')
 if not shape and root!=PLACE and not(root==SUB and auto and auto['cast_key']==key):return
 o=commit.cast.owner
 if o.store.state is not commit.store or commit.action.token not in getattr(e,'_career_action_installed',{}):
  raise ValueError('Actual installed Tangmen source Store required')
 source=Source(_SEAL,key,commit,o,e,tuple(proposal['scope']),profile_fingerprint(e.profile),getattr(o.c,'session_nonce',None),
  root,proposal['flow'],proposal['generation'],shape['until']if shape else e.clock()+5 if root==PLACE else auto['expires'],
  commit.puppet.ground if (shape or root==PLACE)and commit.puppet is not None else None,
  tuple(sorted(o.casts[(root,proposal['flow'])].get('generation_map',{}).items())),
  tuple(commit.cast.mechanic_context['position']if commit.cast.mechanic_context['puppet'].get('cosmetic_hidden')is True else commit.cast.mechanic_context['puppet']['position']))
 if shape and source.ground is None:raise ValueError('Actual coattack same-Store ground reposition required')
 _save(_table(e,'_tangmen_followup_sources'),key,source)

@dataclass(frozen=True)
class Attack:
 seal:object;key:str;source:object;event:str;phase:object;target:object;center:tuple
 root:int;leaf:int;catalog:dict;multiplier:float;index:int;signature:str
 def __deepcopy__(self,memo):return self
def _signature(a):return _sha((a.key,a.source.key,a.event,id(a.phase),a.target.actor,a.target.generation,id(a.target.node),
 a.center,a.root,a.leaf,a.catalog,a.multiplier,a.index,POLICY))
def _request(e,s,context,target,center,root,row,*,phase=None,index=1,multiplier=1):
 from native_career_phase_sources import catalog
 data,leaves,_=catalog(e,row)
 if len(leaves)!=1:raise ValueError('Unique actual Tangmen followup numeric leaf required')
 leaf=leaves[0];key='tangmen-followup:'+_sha((s.key,context['event_id'],root,index,target.actor,target.generation))
 # Numeric-only original leaf: no callback, hidden C2S permission or another root cost.
 original=copy.deepcopy(data['nodes'][str(leaf)]);original.update(has_logic=False,functions={},declared_subskills=[])
 original['selection']=dict(distanceMin=0,distanceMax=10000,range=10000)
 data=copy.deepcopy(data);data['nodes']={str(leaf):original}
 a=Attack(_SEAL,key,s,context['event_id'],phase,target,tuple(center),root,leaf,data,multiplier,index,'')
 a=replace(a,signature=_signature(a));_save(_table(e,'_tangmen_followup_attacks'),key,a)
 return dict(kind='followup_damage',source_root=root,coefficient_from_root=root,**{CAP:key},target=target.actor,
  target_generation=target.generation,multiplier=multiplier,counter_receipt=key,trigger_recursive=False,
  coefficient_policy=POLICY,feature='shape.coattack_damage'if s.root in COATTACK else'puppet.path_damage'if s.root==PLACE else'substitute.automatic_explosion')

def capture(p,primary):
 e=p.controller
 if not enabled(e)or p.issued['root']not in COATTACK or not primary:return
 key=cast_key(p.issued['root'],p.issued['generation'],p.issued['flow'])
 status=own(p.builder.state).get('statuses',{});lease=status.get('coattack:'+key)
 if not lease:return
 first=lease.setdefault('first_phase',p.issued['ordinal'])
 if first!=p.issued['ordinal']:return
 target=selected(bind(p.owner,e,p.facts),p.facts['target'])
 if target.actor in lease.setdefault('hit_targets',[]):return
 s=_source(e,key,p.facts)
 from native_career_tangmen_channels import _puppet
 snapshot=p.owner.c.puppet_bridge.lifecycle.snapshot(e.clock())
 if not snapshot or not snapshot['pose_fresh']:
  p.builder.actions.append(dict(kind='defer_mechanic',source_root=p.issued['root'],feature='shape.coattack_ack',
   reason='Actual coattack reposition transport not yet confirmed;no puppet hit claimed',executed=False));return
 puppet=_puppet(p.owner,e,p.facts)
 if puppet['mode']!='placed'or tuple(puppet['position'])!=s.ground.physical:
  raise ValueError('Actual coattack reposition transport acknowledgement required')
 from native_career_sequence import resolve_phase_row
 if p.issued['kind']=='dedicated':
  from native_career_tangmen_owned_channel import row_for_phase
  row=row_for_phase(p)
 else:row=resolve_phase_row(e,p.issued,p.facts)
 p.builder.actions.append(_request(e,s,p.facts,target,puppet['position'],p.issued['root'],row,phase=p))
 lease['hit_targets'].append(target.actor)

def tick_facts(e,facts):
 if not enabled(e):return facts
 auto=own(e.state).get('counters',{}).get('sub_auto_explosion')
 if not auto or auto['done']or facts['now']<auto['at']or facts['now']>=auto['expires']:return facts
 _source(e,auto['cast_key'],facts)
 from native_career_tangmen_channels import _puppet
 p=_puppet(e._career_tick_owner,e,facts)
 if p['actor']!=auto['actor']:raise ValueError('Original substitute puppet identity changed')
 out=copy.deepcopy(facts);out.update(automatic_baotianxing_owner_admitted=True,baotianxing_cost_owner='local',
  explicit_local_baotianxing_cost=40,puppet=p)
 return out

def prepare_tick(e,state,facts,registry):
 if not enabled(e):return state,[]
 actions=placement_damage(e,state,facts,registry)
 status=own(state).get('statuses',{});r=status.get('automatic_explosion')
 if not r:return state,actions
 s=_source(e,r['parent_cast'],facts)
 if 'next_phase'not in r:
  p=facts['puppet'];r.update(next_phase=facts['now'],phase_index=1,center=list(p['position']))
 if r['phase_index']>2 or facts['now']<r['next_phase']:return state,actions
 targets=within(registry,r['center'],600)
 targets=tuple(t for t in targets if registry.private or dict(s.generations).get(t.actor)==t.generation)
 from native_career_owner_facts import _controls
 for t in targets:
  armor,immune,_=_controls(e,registry.scope,t,facts['now'],state);factor=1.44 if armor else 1
  if 14113200 in e.profile.get('_knack_deco_groups',())and len(targets)==1:factor*=2
  actions.append(_request(e,s,facts,t,r['center'],EXPLODE,e.row(EXPLODE),index=r['phase_index'],multiplier=factor))
 r.update(phase_index=r['phase_index']+1,next_phase=facts['now']+(.15 if 14113100 in e.profile.get('_knack_deco_groups',())else .3))
 return state,actions

def _attack(e,action,context):
 key=action.get(CAP);a=_table(e,'_tangmen_followup_attacks').get(key)
 if a is None or a.seal is not _SEAL or a.signature!=_signature(a):raise ValueError('Actual Tangmen numeric followup source required')
 s=_source(e,a.source.key,context)
 if a.source is not s or a.event!=context['event_id']or action.get('target')!=a.target.actor or action.get('target_generation')!=a.target.generation:
  raise ValueError('Original Tangmen followup event/target changed')
 if(action.get('source_root')!=a.root or action.get('coefficient_from_root')!=a.root or action.get('multiplier')!=a.multiplier
  or action.get('counter_receipt')!=key or action.get('trigger_recursive')is not False or action.get('coefficient_policy')!=POLICY):
  raise ValueError('Original Tangmen followup arithmetic changed')
 t=selected(bind(s.owner,e,context),a.target.actor)
 if t.generation!=a.target.generation or t.node is not a.target.node:raise ValueError('Actual Tangmen followup target respawned')
 if a.phase is not None:
  if a.phase.before_state!=e.state or a.phase.generation!=e.generation:raise ValueError('Original coattack impact state changed')
 elif s.root==PLACE:
  if not _in_path(t.physical,s.origin,s.ground.physical):raise ValueError('Actual Qianhun target left original path')
 elif t.physical[3]!=a.center[3]or math.dist(t.physical[:3],a.center[:3])>600:raise ValueError('Actual automatic Explosion target left radius')
 return a

def _in_path(position,start,end):
 if position[3]!=start[3]or position[3]!=end[3]:return False
 vector=tuple(end[i]-start[i]for i in range(3));length=sum(v*v for v in vector)
 if not length:return False
 projection=sum((position[i]-start[i])*vector[i]for i in range(3))/length
 return 0<=projection<=1 and math.dist(position[:3],tuple(start[i]+projection*vector[i]for i in range(3)))<=200

def placement_damage(e,state,facts,registry):
 sources=[s for s in _table(e,'_tangmen_followup_sources').values()if s.root==PLACE and e.clock()<s.until]
 if not sources:return []
 done=own(state).setdefault('counters',{}).setdefault('puppet_path_receipts',[]);out=[]
 snapshot=e._career_tick_owner.c.puppet_bridge.augment(facts).get('puppet')
 if not snapshot or not snapshot['pose_fresh']or not snapshot['arrived']:return []
 for s in sources:
  if s.key in done or tuple(snapshot['position'])!=s.ground.physical:continue
  _source(e,s.key,facts)
  for t in within(registry,s.origin,math.dist(s.origin[:3],s.ground.physical[:3])+200):
   if not registry.private and dict(s.generations).get(t.actor)!=t.generation:continue
   if _in_path(t.physical,s.origin,s.ground.physical):
    out.append(_request(e,s,facts,t,s.origin,PLACE,e.row(PLACE)))
  done.append(s.key)
 own(state)['counters']['puppet_path_receipts']=done[-64:]
 return out

def coefficient(e,action,context,source):
 if CAP not in action:return None
 a=_attack(e,action,context);data=copy.deepcopy(a.catalog)
 original=copy.deepcopy(data['nodes'][str(a.leaf)]);original.update(id=a.root,group=a.root)
 data['nodes']={str(a.root):original}
 return a.root,None,a.root,True,data
def caster(e,action,context,value):
 if CAP not in action:return value
 a=_attack(e,action,context)
 return replace(value,position=a.center,attack_source_actor=(a.source.commit.cast.mechanic_context['puppet']['actor']if a.source.root in (*COATTACK,PLACE)else 0),adapter_notes=(*value.adapter_notes,POLICY))

def claim(e,action,facts):
 return bool(enabled(e)and action.get('kind')=='delegate_mechanic'and action.get('feature')=='substitute.pojun_auto'
  and action.get('parent_cast')in _table(e,'_tangmen_followup_sources'))

def damage_values(e,target,values):
 if not enabled(e):return values
 from native_career_target_registry import Target
 from native_longshou_party import SharedNpcTarget
 if type(target)not in(Target,SharedNpcTarget):return values
 from native_tangmen_bind_shared import own_damage_factor
 factor=own_damage_factor(e.profile,own(e.state),e.scope,target.actor,target.generation,
  target_is_player=False,now=e.clock())
 if factor!=1:
  out=dict(values);out['damage_multiplier']*=factor;return out
 return values

def prepare_recall(e,state,facts,draft,batch_actions):
 if not enabled(e):return None
 cosmetic=[a for a in batch_actions if a.get('kind')=='delegate_mechanic'and a.get('feature')=='puppet.battle_display_recall']
 if cosmetic:return e._career_tick_owner.c.puppet_bridge.prepare_actions(cosmetic,facts,state,store_draft=draft)
 if facts.get('automatic_baotianxing_owner_admitted')is not True or 14113300 in e.profile.get('_knack_deco_groups',()):return None
 r=own(state).get('statuses',{}).get('automatic_explosion')
 if not r or r.get('phase_index')!=2:return None
 owner=e._career_tick_owner;p=facts['puppet']
 status=own(state);status['counters']['placement_invalid_revision']=p['revision'];status['statuses'].pop('puppet_placed',None)
 return owner.c.puppet_bridge.prepare_actions([dict(kind='delegate_mechanic',source_root=EXPLODE,
  feature='explosion.recall',puppet_actor=p['actor'])],facts,state,store_draft=draft)

def finish_actions(e,result,routed,state,context,registry):
 requests=[a for a in routed if CAP in a]
 if not requests:return result
 records=[_attack(e,a,context)for a in requests]
 automatic_records=[a for a in records if a.source.root==SUB];automatic=bool(automatic_records)
 quotes=[q for q in result.quotes if q['damage_plan'].get('coefficient_policy')==POLICY and q['damage_plan'].get('source_career_root')==EXPLODE]
 hits=[q for q in quotes if q['damage_plan']['damage']>0]
 if automatic and 14113200 in e.profile.get('_knack_deco_groups',())and len(automatic_records)>1 and len(hits)==1:
  updated=[]
  for action in routed:
   if CAP not in action or _attack(e,action,context).source.root!=SUB:updated.append(action);continue
   old=_attack(e,action,context);new=replace(old,multiplier=old.multiplier*2,signature='')
   new=replace(new,signature=_signature(new));_table(e,'_tangmen_followup_attacks')[new.key]=new
   updated.append(dict(action,multiplier=new.multiplier))
  from native_career_action_owner import prepare_actions
  result=prepare_actions(result.owner,e,updated,state,context,registry=registry,cooldowns=result.owner.cooldowns)
  routed=updated;quotes=[q for q in result.quotes if q['damage_plan'].get('coefficient_policy')==POLICY and q['damage_plan'].get('source_career_root')==EXPLODE]
  hits=[q for q in quotes if q['damage_plan']['damage']>0]
 if automatic and automatic_records[0].index==2:
  extra=[];state=copy.deepcopy(state);pojun_changed=False
  if 14113100 in e.profile.get('_knack_deco_groups',()):
   extra=[dict(kind='control',source_root=EXPLODE,feature='explosion.wuqu_launch',control='knockup',seconds=2,target=q['target'])for q in hits]
  if 14113300 in e.profile.get('_knack_deco_groups',())and hits:
   pojun_changed=True
   branch=own(state);ready=max(context['now'],branch['counters']['ruyan_ready_at']-2*len(hits));branch['counters']['ruyan_ready_at']=ready
   if ready<=context['now']:branch['statuses']['ruyan_ready']=dict(until=context['now']+86400,source=EXPLODE)
  if extra or pojun_changed:
   from native_career_action_owner import prepare_actions
   result=prepare_actions(result.owner,e,[*routed,*extra],state,context,registry=registry,cooldowns=result.owner.cooldowns)
  if not hits:
   powers=dict(result.power_changes);current,maximum=context['powers'][9];powers[9]=(min(maximum,current+5),maximum)
   result=replace(result,power_changes=tuple(sorted(powers.items())),applied=(*result.applied,dict(kind='automatic_explosion_second_whiff_restore',amount=5)),payload_sha256='')
   from native_career_action_owner import _fingerprint
   result=replace(result,payload_sha256=_fingerprint(result))
 baoyu_hits=[q for q in result.quotes if q['damage_plan'].get('coefficient_policy')==POLICY and q['damage_plan'].get('source_career_root')==14103001 and q['damage_plan']['damage']>0]
 if baoyu_hits:
  powers=dict(result.power_changes);current,maximum=powers.get(9,context['powers'][9]);powers[9]=(min(maximum,current+5*len(baoyu_hits)),maximum)
  result=replace(result,power_changes=tuple(sorted(powers.items())),applied=(*result.applied,dict(kind='coattack_baoyu_actual_hit_restore',hits=len(baoyu_hits),amount=5*len(baoyu_hits))),payload_sha256='')
  from native_career_action_owner import _fingerprint
  result=replace(result,payload_sha256=_fingerprint(result))
 return result

def empty_automatic_reward(e,state,facts,routed,changed):
 if not enabled(e):return
 old=own(e.state).get('statuses',{}).get('automatic_explosion');new=own(state).get('statuses',{}).get('automatic_explosion')
 if old and new and old.get('phase_index')==2 and new.get('phase_index')==3 and not any(CAP in a for a in routed):
  current,maximum=changed.get(9,facts['powers'][9]);changed[9]=(min(maximum,current+5),maximum)
