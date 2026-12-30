"""唐门原有限暗器阶段的队友镜像请求；本体Store确认后结算命中。"""
from dataclasses import dataclass,replace
import copy,math
from weakref import WeakValueDictionary
from native_dungeon_damage import damage_row
from native_career_action_read import now as action_now,active as action_read
from native_career_image_owner import _hash
from native_career_image_remote import RemoteTarget,target as mirror_target,validate as validate_selection
from native_career_mechanic_state import profile_fingerprint

KEY='tangmen_owned_image_outbox';RECEIVED='tangmen_owned_image_received';KIND='tangmen_owned';_SEAL=object()
POLICY='LOCAL original paid four-dark-skill finite-stage/RNG budget;actual source center;receiver-owned HP;original per-root hit/drinking rewards after confirmed ACK'
ROOTS=frozenset((14101001,14103001,14114001,14119001))


def candidates(service,registry,origin):
 if service.root not in(14103001,14119001):return ()
 source=service.source;rows=[]
 for actor,lock in source.remote_locks.items():
  t=mirror_target(registry,int(actor))
  if t is None:continue
  p=t.selection
  if(p.key,p.offer['subject_generation'],tuple(p.offer['source_scope']))!=lock or t.physical[3]!=origin[3]:continue
  if service.root==14103001:inside=math.dist(t.physical[:3],origin[:3])<=600
  else:
   direction=source.plan['direction'];dx=t.physical[0]-origin[0];dy=t.physical[1]-origin[1]
   inside=0<=dx*math.cos(direction)+dy*math.sin(direction)<=2200 and abs(-dx*math.sin(direction)+dy*math.cos(direction))<=327
  if inside:rows.append(t)
 return tuple(rows)


@dataclass(frozen=True)
class Strike:
 seal:object;service:object;source:object;job:object;epoch:int;selection:object;puppet:object;row:dict;facts:dict;drinking:tuple;signature:str
 def __deepcopy__(self,memo):return self


def _signature(p):return _hash((id(p.service),id(p.source),id(p.job),p.epoch,p.selection.token,p.puppet,p.row,p.facts,tuple(h.signature for h in p.drinking)))


def stage(service,job,phase,target,caster,puppet):
 if service.root not in ROOTS:raise ValueError('暗器镜像请求只接受原四暗器有限阶段')
 from native_dungeon_damage import Combatant,CombatStats
 from native_career_phase_bridge import quote_player
 source=service.source;p=target.selection;r=p.offer;c=r['combat'];e=service.e
 if source.remote_locks.get(str(target.actor))!=(p.key,r['subject_generation'],tuple(r['source_scope'])):
  raise ValueError('暗器镜像必须在原付款时已实际送达并锁定')
 npc=Combatant(r['subject'],'npc',*c['hp'],dingli=c['dingli'][0],max_dingli=c['dingli'][1],level=c['level'],
  position=tuple(r['physical']),stats=CombatStats(**c['stats']),hp_floor=c['hp_floor'],broken_dingli_multiplier=c['broken_dingli_multiplier'])
 facts=dict(phase.facts,target=npc.actor_id);numeric=replace(phase,facts=facts,drinking_hits=[])
 modifier=replace(phase.math,target=npc.actor_id)
 plan=quote_player(numeric,numeric.quote_owner,job['stage']['row']['id'],caster,npc,root=service.root,context=facts,
  policy='offline-dungeon-combat-v1',rng=phase.rng,aggregate_combo=False,remote_image=p,career_modifiers=modifier)
 plan=copy.deepcopy(plan);plan.update(target=target.actor,actual_owned_baoyu_source=service.root==14103001,actual_owned_baoyu_image=service.root==14103001,
  actual_owned_dark_image=service.root in(14101001,14114001,14119001),
  source_career_root=service.root,source_channel_flow=source.flow,source_channel_generation=source.generation,
  damage_source_actor=puppet['actor']if puppet else e.actor,physical_origin=tuple(puppet['position'])if puppet else tuple(facts['position']),
  coefficient_policy=copy.deepcopy(job['stage']['row'].get('_local_career_damage_source')),source_policy=POLICY)
 key='owned-baoyu-image:'+_hash((source.scope,source.session,source.flow,source.generation,job['ordinal'],p.key))
 row=dict(key=key,transfer_kind=KIND,attacker=e.actor,attacker_scope=source.scope,attacker_generation=id(e),
  attacker_profile=source.profile,source_lease=r['source_lease'],source_scope=r['source_scope'],source_generation=r['source_generation'],
  image=target.actor,image_identity=r['identity'],subject=r['subject'],subject_generation=r['subject_generation'],subject_identity=r['subject_identity'],
  combat_revision=r['combat_revision'],source_root=r['source_root'],root=service.root,skill=job['stage']['row']['id'],flow=source.flow,
  generation=source.generation,ordinal=job['ordinal'],semantic_ordinal=job['stage'].get('semantic_ordinal',job['ordinal']),
  expected_hp=plan['expected_hp'],new_hp=plan['new_hp'],damage=plan['damage'],plan=plan,origin=plan['physical_origin'],
  created=action_now(e),until=min(r['until'],source.until),visual_actor=plan['damage_source_actor'],wire_flow=job['wire_flow'],
  direction=source.plan['direction'],policy=POLICY)
 outbox=phase.builder.state.setdefault('status',{}).setdefault(KEY,{})
 if len(outbox)>=128 and key not in outbox:raise ValueError('暴雨持续镜像队列超过原有界预算')
 outbox[key]=row
 from native_career_image_transfer import _adapt_drinking
 strike=Strike(_SEAL,service,source,job,service.epoch,p,copy.deepcopy(puppet),copy.deepcopy(row),copy.deepcopy(phase.facts),
  tuple(_adapt_drinking(h,target.actor)for h in numeric.drinking_hits),'')
 return replace(strike,signature=_signature(strike))


def validate(strike):
 p=strike;s=p.service;e=s.e
 if(type(p)is not Strike or p.seal is not _SEAL or p.signature!=_signature(p)or s.source is not p.source
    or not s.valid()or s.pending is not p.job or s.epoch!=p.epoch or p.job['ordinal']in s.done):
  raise ValueError('暴雨持续镜像必须使用未消费原付费阶段')
 validate_selection(p.selection)
 if p.puppet is not None:
  from native_career_tangmen_channels import _puppet
  current=_puppet(p.source.owner,e,dict(scope=p.source.scope))
  if current!=p.puppet:raise ValueError('暴雨持续镜像实际傀儡归属或姿态改变')
 if action_now(e)>=p.row['until']:raise ValueError('暴雨镜像在原Store前到期')
 return True


@dataclass(frozen=True)
class Committed:
 seal:object;owner:object;entry:object;row:dict;facts:dict;drinking:tuple;token:object;signature:str
 def __deepcopy__(self,memo):return self


def _committed_signature(p):return _hash((id(p.owner),id(p.entry),p.row,p.facts,tuple(h.signature for h in p.drinking),id(p.token)))


def installed(commit,strikes):
 if not strikes:return
 from native_career_phase_bridge import Commit,_SEAL as PHASE_SEAL
 p=commit;e=p.phase.controller;owner=p.phase.owner
 if(type(p)is not Commit or p.seal is not PHASE_SEAL or owner.store.state is not p.store
    or p.action.token not in e._career_action_installed):raise ValueError('暴雨镜像只接受原阶段Store提交')
 ledger=e.__dict__.setdefault('_tangmen_owned_image_committed',{})
 for strike in strikes:
  row=strike.row
  if p.action.state['status'][KEY][row['key']]!=row:raise ValueError('暴雨镜像提交偏离原报价')
  record=Committed(_SEAL,owner,e,copy.deepcopy(row),copy.deepcopy(strike.facts),strike.drinking,p.action.token,'')
  ledger[row['key']]=replace(record,signature=_committed_signature(record))
  strike.service.remote_keys.add(row['key'])


def _proof(e,row):
 p=e._tangmen_owned_image_committed[row['key']]
 if(type(p)is not Committed or p.seal is not _SEAL or p.signature!=_committed_signature(p)or p.entry is not e or p.row!=row
    or p.owner.c.active[0].entry_skills is not e or tuple(row['attacker_scope'])!=e.scope
    or row['attacker_generation']!=id(e)):raise ValueError('已提交暴雨镜像精确凭据改变')
 return p


def publish(c,e,value):
 if e.scope!=tuple(value['scope']):return value
 from native_career_image_transfer import OUT
 for row in(e.state or{}).get('status',{}).get(KEY,{}).values():
  p=_proof(e,row)
  if p.owner.c is c and action_now(e)<row['until']and row['attacker_profile']==profile_fingerprint(e.profile):
   value[OUT]=(*value.get(OUT,()),copy.deepcopy(row))
 return value


def outgoing_actor(row):
 plan=row['plan']
 if(row.get('transfer_kind')!=KIND or row['root']not in ROOTS
    or plan.get('actual_owned_baoyu_image'if row['root']==14103001 else'actual_owned_dark_image')is not True or plan['caster']!=row['attacker']
    or plan['source_career_root']!=row['root']or plan['source_channel_flow']!=row['flow']
    or plan['source_channel_generation']!=row['generation']or plan['damage_source_actor']!=row['visual_actor']):
  raise ValueError('暴雨镜像原持续段与实际来源不符')
 return plan['caster']


def receiver_plan(row,*,hp=None,hp_floor=0):
 from native_career_image_area import rebase
 outgoing_actor(row)
 return rebase(row['plan'],tuple(row['current_hp']if hp is None else hp),hp_floor=hp_floor)


def _receipt(e,row):
 p=_proof(e,row);owner=p.owner;team=owner.c.team
 peer=team.registry.peers.get(team.lease.token)
 if peer is None:return None
 ack=peer.image_receipts.get(row['key'])
 if(ack is None or ack['source_lease']!=row['source_lease']or ack['source_generation']!=row['source_generation']
    or tuple(ack['source_scope'])!=tuple(row['source_scope'])or ack['attacker_lease']!=team.lease.token
    or ack['attacker_generation']!=id(e)or tuple(ack['attacker_scope'])!=e.scope or ack['image_identity']!=row['image_identity']
    or peer.nonce!=ack['recipient_nonce']or peer.nonce!=owner.c.session_nonce or action_now(e)>=ack['until']):return None
 if ack['accepted']and ack['plan']!=receiver_plan(row,hp=ack['plan']['expected_hp'],hp_floor=ack['hp_floor']):
  raise ValueError('暴雨镜像ACK改变原固定伤害')
 return copy.deepcopy(ack)


_REQUESTS=WeakValueDictionary()


@dataclass(frozen=True,eq=False)
class AckRequest:
 seal:object;entry:object;record:object;boundary:object;ack:object;expired:bool;signature:str
 def __deepcopy__(self,memo):return self
 @property
 def key(self):return self.record.row['key']
 def digest(self):return _hash((id(self.entry),id(self.record),id(self.boundary),self.ack,self.expired))
 def validate(self,e,action):
  if(self.seal is not _SEAL or _REQUESTS.get(id(self))is not self or self.entry is not e
     or self.signature!=self.digest()or action is None or action.entry is not e
     or action.boundary is not self.boundary or _proof(e,self.record.row)is not self.record):
   raise ValueError('镜像ACK必须绑定入队时的原队伍回执')
  self.boundary.validate(self.record.owner.document_mechanics)
  return self


def capture_next(e):
 """原socket入队时调用，在队伍锁内先捕获ACK再签发时间边界。"""
 rows=(e.state or{}).get('status',{}).get(KEY,{})
 if not rows:return None
 owner=_proof(e,next(iter(rows.values()))).owner;team=owner.c.team
 with team.registry.lock:
  for row in rows.values():
   ack=_receipt(e,row);expired=action_now(e)>=row['until']+5
   if ack is None and not expired:continue
   boundary=owner.c._request_source.poll()
   request=AckRequest(_SEAL,e,_proof(e,row),boundary,ack,expired,'')
   request=replace(request,signature=request.digest());_REQUESTS[id(request)]=request
   return request
 return None


def poll_one(e,key,*,action=None,captured=None):
 """每次只消费一个原镜像ACK或一个到期项。"""
 if action is not action_read(e):raise ValueError('镜像ACK步骤必须绑定当前原动作')
 if action is not None and captured is None:raise ValueError('镜像ACK步骤缺少入队观测')
 if captured is not None:
  captured.validate(e,action)
  if captured.key!=key:raise ValueError('镜像ACK步骤的原队列键改变')
 e._tangmen_image_completion=None
 packets=_poll(e,key=key,action=action,captured=captured)
 return packets,e._tangmen_image_completion


def poll(e):
 if action_read(e)is not None:raise ValueError('原动作须逐项结算镜像ACK')
 return _poll(e)


def _poll(e,*,key=None,action=None,captured=None):
 rows=(e.state or{}).get('status',{}).get(KEY,{})
 if key is not None:rows={key:rows[key]} if key in rows else {}
 if not rows:return []
 owner=_proof(e,next(iter(rows.values()))).owner;team=owner.c.team
 with team.registry.lock:
  received=[(row,ack)for row in rows.values()if(ack:=_receipt(e,row))is not None]
 expired=[row for row in rows.values()if action_now(e)>=row['until']+5]
 if captured is not None:
  captured.validate(e,action)
  if received!=([(rows[key],captured.ack)] if captured.ack is not None else []):raise ValueError('镜像ACK偏离入队时原观测')
  if bool(expired)!=captured.expired:raise ValueError('镜像过期步骤偏离入队时原观测')
 if not received and not expired:return []
 from native_tangmen_boundary import begin,complete
 before=begin(owner,action) if key is not None else None
 record=_proof(e,rows[key]) if key is not None else None
 from native_career_image_transfer import DONE
 from native_career_mechanic_dispatch import Builder
 state=copy.deepcopy(e.state);powers=dict(owner.c.active[1].bag.effect_handler.powers);powers.update(owner.store.state.powers);changes={};reward_actions=[];deferred=[]
 for row,ack in received:
  state['status'][KEY].pop(row['key']);state['status'].setdefault(DONE,[]).append(row['key'])
  state['status'].setdefault(RECEIVED,{})[row['key']]=dict(accepted=ack['accepted'],damage=ack['plan']['damage']if ack['accepted']else 0)
  if(not ack['accepted']or ack['plan']['damage']<=0 or powers[0][0]<=0 or row['attacker_profile']!=profile_fingerprint(e.profile)):continue
  if row['root']!=14103001:
   from native_tangmen_dark_image import hit as dark_hit
   state,delta,extra,skipped=dark_hit(e,_proof(e,row),ack,state,powers)
   powers.update(delta);changes.update(delta);reward_actions.extend(extra);deferred.extend(skipped);continue
  facts=dict(scope=e.scope,powers=powers,now=action_now(e),root=row['root'],flow=row['flow'],generation=row['generation'],
   ordinal=row['semantic_ordinal'],event_id=row['key'],target=row['image'],target_is_enemy=True,target_is_player=False,
   accepted=True,hit=True,damage=ack['plan']['damage'],killed=ack['plan']['killed'],damage_source_actor=row['visual_actor'])
  builder=Builder(e.profile,state,facts);builder.add('hit');batch=builder.finish()
  if batch.actions:raise ValueError('暴雨镜像命中只可结算原机巧收益')
  state=batch.apply_to_state(state);delta=batch.power_changes();powers.update(delta);changes.update(delta)
 for row in expired:state['status'][KEY].pop(row['key'],None)
 state['status'][DONE]=state['status'].get(DONE,[])[-256:]
 done=state['status'].get(RECEIVED,{})
 while len(done)>256:done.pop(next(iter(done)))
 from native_item_effects import build_power_sync
 from native_dungeon_packets import build_unit_powers,append_damage_feedback,_cast_layout
 from skill_protocol import build_cast_visual_probe
 packets=[];frames=[]
 for row,ack in received:
  if not ack['accepted']:continue
  plan=ack['plan'];visual=build_cast_visual_probe(row['skill'],e.actor,row['wire_flow'],routine=0x101,caster_direction=row['direction'])
  if plan['damage']:
   visual=append_damage_feedback(visual,[damage_row(row['subject'],plan)])
   targets,*_=_cast_layout(visual);offset=33+8*(len(targets)-1)
   if targets[-1]!=row['subject']:raise ValueError('暴雨镜像原反馈目标槽改变')
   visual=visual[:offset]+row['image'].to_bytes(8,'big')+visual[offset+8:]
  visual=visual[:16]+row['visual_actor'].to_bytes(8,'big')+visual[24:]
  frames.append((visual,dict(owner=owner,entry=e,phase=None,scope=e.scope,key=row['key'],until=ack['until'],accepted=False,sent=False)))
  packets.extend((visual,build_power_sync(row['image'],{0:tuple(plan['new_hp'])})))
 if changes:packets.append(build_unit_powers(e.actor,powers=changes))
 draft=copy.deepcopy(owner.store.state)
 for index,pair in changes.items():
  if index in(0,1,4):draft.powers[index]=tuple(pair)
 boundary_action=action;action_proposal=None
 if reward_actions:
  import native_career_action_owner as actions
  from native_career_tangmen_owned_channel import _context
  context=dict(_context(owner,e),target=None,powers=powers,now=action_now(e),event_id='owned-image-ack:'+_hash(tuple(r['key']for r,_ in received)),store_draft=draft)
  action_proposal=actions.prepare_actions(owner,e,reward_actions,state,context,cooldowns=owner.cooldowns)
  actions.validate(action_proposal,cooldowns=owner.cooldowns);actions.validate_store_draft(action_proposal,action_proposal.after_store_state)
  draft=action_proposal.after_store_state
 with team.registry.lock:
  for row,ack in received:
   if _receipt(e,row)!=ack:raise ValueError('暴雨镜像ACK在原Store前改变')
 # 各socket只提交自己的Store；磁盘等待不占用所有队员共享的邮箱锁。
 try:
  if e.scope[3]:owner._commit(draft)
  else:owner.store._commit(draft)
 except OSError as exc:
  if action is not None:raise
  owner.emit('tangmen_owned_image_ack_waiting',reason=str(exc));return []
 if action_proposal is not None:
  installed_action=actions.install_after_store(action_proposal,cooldowns=owner.cooldowns,merge=False,committed_store=owner.store.state)
  state=e.state;packets.extend(installed_action['packets'])
 e.state=state;owner.c.active[1].bag.effect_handler.powers.update(changes)
 if deferred:owner.emit('tangmen_owned_image_target_effects_deferred',actions=deferred)
 with team.registry.lock:
  peer=team.registry.peers.get(team.lease.token)
  for row,ack in received:
   if peer is not None:
    current=peer.image_receipts.get(row['key'])
    if current is not None and current!=ack:raise ValueError('暴雨已提交ACK消费改变')
    peer.image_receipts.pop(row['key'],None)
   e._tangmen_owned_image_committed.pop(row['key'])
 for row in expired:e._tangmen_owned_image_committed.pop(row['key'],None)
 saved=e.__dict__.setdefault('_remote_image_frames',{});saved.update(frames)
 while len(saved)>512:saved.pop(next(iter(saved)))
 if key is not None:
  ack=received[0][1] if received else None
  e._tangmen_image_completion=complete('image-ack',owner,e,before,(record,ack,action_proposal),action=boundary_action)
 return packets
