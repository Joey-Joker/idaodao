"""Original CS puppet66/70/74,ground/Store/outbox lifecycle.

PAT_NORMAL NPC2301..3 and avatar170040042..44 are saved original sources.
Slot0 is explicit LOCAL selection of the original four config indices.
Transport-confirmed server pose is not native physics observation/arrival.
"""
from dataclasses import asdict,dataclass,is_dataclass,replace
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,math
from native_career_mechanic_state import profile_fingerprint
from native_career_state_patch import _freeze
from native_entry_motion import sample,MAX_STEP,MAX_DRIFT
from native_puppet_protocol import PuppetState,build_puppet_sync

ROOT=11152001;FIVE=11150101;RUSH=11150301
KEY='changsheng_shadow_owner';ATTR='_career_changsheng_shadow_owner'
POLICY='originalCS2301..3/PAT_NORMAL/260011;LOCALslot0/transport-confirmed-server-pose,not native arrival'
_SEAL=object()
def _serial(v):
 if type(v)is bytes:return('bytes',v.hex())
 if type(v)is dict:return{k:_serial(x)for k,x in v.items()}
 if type(v)in(tuple,list):return tuple(_serial(x)for x in v)
 if type(v)in(set,frozenset):return('set',tuple(sorted((_serial(x)for x in v),key=repr)))
 if is_dataclass(v)and not isinstance(v,type):return(type(v).__name__,_serial(asdict(v)))
 return v
def _hash(v):return hashlib.sha256(repr(_freeze(_serial(v))).encode()).hexdigest()
def _branch(s):return copy.deepcopy((s or{}).get(KEY,{}))
def _store(s):return asdict(s)if is_dataclass(s)and not isinstance(s,type)else copy.deepcopy(vars(s))
def _pos(p):
 if len(p)!=4 or any(type(v)not in(int,float)or not math.isfinite(v)for v in p):raise ValueError('Exact finite CS shadow pose required')
 return tuple(round(v)for v in p)
def enabled(e):
 from native_changsheng_fusion import selected
 return e.profile.get('_description_semantics_enabled')is True and e.profile['id']==12 and(ROOT in e.profile.get('skills',())or selected(e.profile))

@lru_cache(maxsize=3)
def original_model(gender):
 from native_career_puppet_owner import resource_catalog,GENDERS
 source=resource_catalog();rid=(66,70,74)[gender];a=source['rows'][rid]
 if(a['m_eMasterCareer']!='AC_CHANGSHENG'or a['m_eMasterSex']!=GENDERS[gender]or int(a['m_nConfigIdx'])!=0
  or a['m_eAvatarType']!='PAT_NORMAL'or int(a['m_nNpcID'])!=2301+gender or int(a['m_nPuppetReturnDistance'])!=3000
  or a['m_nBuffID']!='260011'or a['m_nEquipRelative']!='100'or a['m_fComboHoldTime']!='1'):raise ValueError('Exact original CS config/gender/index source changed')
 base=Path(__file__).resolve().parent/'static/skill_semantics/changsheng_shadow_original_sources'
 import re
 npc=base/f'npc_{2301+gender}.original.xml';avatar=base/f'avatar_{170040042+gender}.original.xml'
 raw=npc.read_bytes();araw=avatar.read_bytes();text=raw.decode('utf8')
 na=dict(re.findall(r'([A-Za-z_][A-Za-z_0-9]*)="([^"]*)"',text.split('>',1)[0]));aa=dict(re.findall(r'([A-Za-z_][A-Za-z_0-9]*)="([^"]*)"',araw.decode('utf8').split('>',1)[0]))
 if(na.get('dwNpcID')!=str(2301+gender)or na.get('nMAX_HP')!='1000'or na.get('enumNpcType')!='ET_NORMAL'
  or na.get('dwTag4Name')!='CTGN_4_PlayerLike'or na.get('bFighting')!='FALSE'or str(170040042+gender)not in text
  or aa.get('mNpcId')!=str(170040042+gender)or aa.get('mNetworkName')!=('CS'if gender==0 else'CSF')
  or aa.get('meBodyBuild')!=('MBB_NEWB_M','MBB_NEWD_FZW','MBB_NEWZ_LOLIZW')[gender]):raise ValueError('Original CS NPC/avatar/HP source changed')
 return dict(config=rid,index=0,npc=2301+gender,avatar=170040042+gender,hp=(1000,1000),
  config_sha256=source['sha256'],npc_sha256=hashlib.sha256(raw).hexdigest(),avatar_sha256=hashlib.sha256(araw).hexdigest(),policy=POLICY)

@dataclass(frozen=True)
class Prepared:
 seal:object;service:object;kind:str;before:dict;after:dict;before_store:dict;store_identity:object;after_store_state:object
 source:object;packets:tuple;token:str;receipt:object;signature:str
 def __deepcopy__(self,memo):return self

def _signature(p):return _hash((p.kind,p.before,p.after,p.before_store,_store(p.after_store_state),
 None if p.source is None else(id(p.source.token),p.source.payload_sha256),p.packets,p.token,None if p.receipt is None else(id(p.receipt[0]),*p.receipt[1:])))

class Owner:
 def __init__(self,owner,e,context):
  self.owner=owner;self.e=e;self.c=owner.c;self.scope=tuple(context['scope']);self.connection=getattr(self.c,'connection',None)
  role=getattr(self.c,'role',{});model=bytes.fromhex(role.get('model',''));self.gender=int.from_bytes(model[:4],'big')if len(model)>=4 else None
  if(role.get('career')!=12 or role.get('actor_id')!=e.actor or self.gender not in(0,1,2)
   or not callable(getattr(self.connection,'sendall',None))):raise ValueError('Actual original CS role/gender/connection required')
  self.nonce=getattr(self.c,'session_nonce',None)
  if not isinstance(self.nonce,str)or not self.nonce:raise ValueError('Actual CS session nonce required')
  self.model=original_model(self.gender);self.profile=profile_fingerprint(e.profile)
  self.jobs={};self.answers={};self.sent={};self.history={};self.installed=set();self.write=0
 def live(self):
  role=getattr(self.c,'role',{});model=bytes.fromhex(role.get('model',''));g=int.from_bytes(model[:4],'big')if len(model)>=4 else None
  if(not enabled(self.e)or self.c.active[0].entry_skills is not self.e or self.c.profile is not self.e.profile
   or self.owner.mall.actor!=self.e.actor or role.get('actor_id')!=self.e.actor or role.get('career')!=12 or g!=self.gender
   or getattr(self.c,'connection',None)is not self.connection or getattr(self.c,'session_nonce',None)!=self.nonce
   or profile_fingerprint(self.e.profile)!=self.profile or self.c.npcs.scene!=self.scope[2]or not self.c.scene_ready):raise ValueError('CS shadow actual lifecycle revoked')
  ins=self.owner.store.state.travel.get('instance')
  if(ins['id']if ins else 0)!=self.scope[3]or ins and ins['map_id']!=self.scope[1]:raise ValueError('CS shadow original Store scope changed')
  return True
 def base(self,state=None):
  self.live();b=_branch(self.e.state if state is None else state)
  if b and(b.get('scope')!=self.scope or b.get('nonce')!=self.nonce or b.get('profile')!=self.profile):raise ValueError('CS shadow state belongs to different lifecycle')
  return b
 def packet(self,row,raw):return build_puppet_sync(self.e.actor,[PuppetState(row['actor'],self.e.actor,row['config'],raw,0,0,*row['wire'])])
 def plan(self,kind,b,draft,*,source=None,packets=(),receipt=None):
  before=self.base();draft=copy.deepcopy(draft);token='cs-shadow:'+_hash((self.scope,self.nonce,kind,b,tuple(packets)))
  # An actual damage Action already owns its append-only casts vector.
  # Reuse its exact committed source receipt;do not append a competing ledger.
  source_writes_casts=bool(source is not None and (source.store_patch_base.travel.get('instance')or{}).get('casts')!=(source.after_store_state.travel.get('instance')or{}).get('casts'))
  if self.scope[3]and not source_writes_casts:
   ins=draft.travel['instance'];ins['casts']=(ins['casts']+[token])[-256:]
  p=Prepared(_SEAL,self,kind,before,copy.deepcopy(b),_store(self.owner.store.state),self.owner.store.state,draft,source,tuple(packets),token,receipt,'')
  p=replace(p,signature=_signature(p));self.validate(p);return p
 def source(self,commit):
  import native_career_cast_bridge as casts
  if type(commit)is not casts.Commit or commit.seal is not casts._SEAL:return None
  c=commit.cast
  if c.controller is not self.e or c.owner is not self.owner or c.payload_sha256!=casts._payload(c):raise ValueError('Actual sealed CS shadow Cast required')
  from native_changsheng_fusion import ROOTS as FUSIONS,selected
  source_root=c.mechanic_context['root'];fusion=source_root in FUSIONS and selected(self.e.profile)==source_root
  if source_root!=ROOT and not fusion:
   b=self.base(commit.action.state);row=b.get('row')
   if not row or row['root']not in FUSIONS or row['phase']=='missing':return None
   packets=(self.packet(row,0),)if row.get('transport_confirmed')or row['phase']=='transport'else()
   row.update(phase='missing',transport_confirmed=False);b['returning']=None
   b['outbox']=dict(token='cs-fusion-cancel:'+_hash((row,source_root,c.mechanic_context['event_id'])),packet=packets[0].hex(),operation='remove',until=self.owner.clock()+5)if packets else None
   return self.plan('fusion_cancel',b,commit.store,source=commit.action,packets=packets)
  operations=c.batch.actions;place=[a for a in operations if a['kind']=='shadow_place'];ret=[a for a in operations if a['kind']=='position_return']
  b=self.base(commit.action.state);now=self.owner.clock()
  if place:
   if len(place)!=1 or ret:raise ValueError('Exact first CS shadow source action required')
   native=sample(self.owner,self.scope);physical=_pos((*native['physical_position'],native['position'][3]));wire=_pos(native['position'])
   if physical!=_pos(c.mechanic_context['position']):raise ValueError('CS shadow source native pose changed')
   token='cs-ground:'+_hash((self.scope,self.nonce,c.mechanic_context['flow'],c.mechanic_context['generation'],physical))
   self.jobs={k:j for k,j in self.jobs.items()if now<j['deadline']}
   self.answers={k:a for k,a in self.answers.items()if k in self.jobs}
   old=self.jobs.get(token)
   if old is None:
    if len(self.jobs)>=16:raise ValueError('Bounded CS source ground queue full')
    points=tuple(dict(key=_hash((token,i)),x=physical[0],y=physical[1],layer=physical[3])for i in range(4))
    ticket=self.owner.terrain.request(self.scope[2],self.e.actor,self.scope[1],list(points),wire[2])
    if not ticket:raise ValueError('CS native ground query unavailable')
    old=dict(token=token,ticket=ticket,terrain=self.owner.terrain,points=points,physical=physical,wire=wire,deadline=now+1.5);self.jobs[token]=old
   from native_zhenwu_shadow import shadow_actor_id
   actor=shadow_actor_id(self.e.actor)
   if actor in getattr(self.c.npcs,'by_actor',{})or actor==self.e.actor:raise ValueError('Original CS puppet RID collision')
   row=dict(self.model,actor=actor,physical=physical,wire=wire,phase='ground',ground=token,until=c.mechanic_context['now']+5,
    root=source_root,flow=c.mechanic_context['flow'],generation=c.mechanic_context['generation'],source_receipt=commit.action.payload_sha256,
    transport_confirmed=False,native_observed=False,arrival_verified=False)
   b=dict(scope=self.scope,nonce=self.nonce,profile=self.profile,row=row,outbox=None,returning=None)
   return self.plan('place',b,commit.store,source=commit.action)
  if ret:
   if len(ret)!=1:raise ValueError('Exact CS return source action required')
   row=b.get('row')
   if not row or row['phase']!='active'or now>=row['until']or not row['transport_confirmed']:raise ValueError('Original delivered owned CS shadow required')
   if math.dist(_pos(c.mechanic_context['position'])[:3],row['physical'][:3])>3000:raise ValueError('Original CS return30m exceeded')
   if any(a['kind']=='sequence_handoff'for a in operations):
    from native_changsheng_shadow_chain import source as chain_source
    return chain_source(self,commit,b,operations)
   b['returning']=dict(flow=c.mechanic_context['flow'],generation=c.mechanic_context['generation'],position=row['physical'],token='cs-return:'+_hash((row['actor'],c.mechanic_context['event_id'])))
   return self.plan('return_cast',b,commit.store,source=commit.action)
  return None
 def ground(self,row):
  j=self.jobs.get(row['ground']);now=self.owner.clock()
  if not j or now>=j['deadline']or self.owner.terrain is not j['terrain']:raise ValueError('CS shadow native ground source expired')
  # Static source pose was sealed by the actual paid Cast beforeStore;the
  # owner may now move. Nativeground still verifies this exact original pose.
  answer=self.answers.get(j['token'])
  if answer is None:
   answer=self.owner.terrain.take(j['ticket'])
   if answer is None:return None
   self.answers[j['token']]=answer
  if answer.get('scene')!=self.scope[2]or len(answer.get('points',()))!=4:raise ValueError('CS native ground scene/count mismatch')
  rows={r['key']:r for r in answer['points']};previous=j['physical'][2]
  if len(rows)!=4:raise ValueError('CS native ground duplicate key')
  for q in j['points']:
   r=rows.get(q['key'])
   if not r or r.get('ok')is not True or any(r.get(k)!=q[k]for k in('x','y'))or r.get('layer',q['layer'])!=q['layer']:raise ValueError('CS native ground point rejected')
   z=r.get('physical_z');wz=r.get('wire_z')
   if any(type(v)not in(int,float)or not math.isfinite(v)for v in(z,wz))or abs(z-previous)>MAX_STEP:raise ValueError('CS native ground unsafe step')
   previous=z
  return dict(physical=(q['x'],q['y'],round(z),q['layer']),wire=(q['x'],q['y'],round(wz),q['layer']))
 def prepare_displacement(self,proof,*,store_draft):
  from native_dungeon_jiaowang_motion import validate_grounded
  validate_grounded(self,proof);b=self.base();row=b['row']
  destination=dict(row,wire=proof.wire);packet=self.packet(destination,2)
  row['phase']='transport';row['transport_confirmed']=False
  b['outbox']=dict(token=proof.token,packet=packet.hex(),operation='displacement',
   physical=proof.physical,wire=proof.wire,until=row['until'])
  return self.plan('displacement',b,store_draft,packets=(packet,))
 def tick(self,state,draft,*,action=None):
  b=self.base(state);row=b.get('row');out=b.get('outbox');now=self.owner.clock()
  if not row:return None
  from native_changsheng_shadow_chain import visual_packets
  packets=visual_packets(self,state,action);receipt=None
  from native_changsheng_fusion import ROOTS as FUSIONS
  interrupted=row['root']in FUSIONS and row['generation']!=self.e.generation
  if interrupted or now>=row['until']or self.owner.store.state.powers[0][0]<=0:
   if row['phase']!='missing':
    if row.get('transport_confirmed')or row['phase']=='transport':packets.append(self.packet(row,0))
    row['phase']='missing';b['outbox']=None;b['returning']=None
    if row['root']in FUSIONS and packets:
     b['outbox']=dict(token='cs-fusion-expire:'+_hash((row,self.scope)),packet=packets[-1].hex(),operation='remove',until=now+5)
   else:return None
  elif out:
   receipt=self.sent.get(out['token'])
   if receipt is None:return None
   if receipt[0]is not self.connection or receipt[1]!=bytes.fromhex(out['packet']):raise ValueError('CS shadow actual sendall receipt changed')
   if out['operation']=='displacement':row.update(physical=tuple(out['physical']),wire=tuple(out['wire']))
   row['phase']='active'if out['operation']in('spawn','displacement')else'missing';row['transport_confirmed']=out['operation']in('spawn','displacement');b['outbox']=None
   if row['phase']=='active'and out['operation']=='spawn':
    from native_changsheng_shadow_chain import promoted
    promoted(b,now)
  elif row['phase']=='ground':
   try:g=self.ground(row)
   except ValueError:row['phase']='missing';b['returning']=None;return self.plan('invalid_ground',b,draft)
   if g is None:return None
   row.update(g,phase='transport');packet=self.packet(row,2);packets.append(packet)
   b['outbox']=dict(token='cs-spawn:'+_hash((row['actor'],row['flow'],row['generation'],row['ground'],row['physical'],self.scope)),packet=packet.hex(),operation='spawn',until=row['until'])
  elif not packets:return None
  return self.plan('tick',b,draft,source=action if packets else None,packets=packets,receipt=receipt)
 def phase(self,commit):
  import native_career_phase_bridge as phases
  if type(commit)is not phases.Commit or commit.seal is not phases._SEAL:return None
  p=commit.phase;b=self.base(commit.action.state);r=b.get('returning')
  from native_changsheng_fusion import ROOTS as FUSIONS
  row=b.get('row')
  if p.issued['root']in FUSIONS and p.issued['ordinal']==3:
   if not row or (row['root'],row['flow'],row['generation'])!=(p.issued['root'],p.issued['flow'],p.generation):raise ValueError('融合影子结束来源不符')
   packet=self.packet(row,0);row.update(phase='missing',transport_confirmed=False);b['returning']=None
   b['outbox']=dict(token='cs-fusion-remove:'+_hash((row,self.scope)),packet=packet.hex(),operation='remove',until=self.owner.clock()+5)
   return self.plan('fusion_end',b,commit.store,source=commit.action,packets=(packet,))
  if p.issued['root']!=ROOT or r is None:return None
  if(p.issued['flow'],p.issued['generation'])!=(r['flow'],r['generation'])or commit.motion is None:raise ValueError('Actual CS return ground motion phase required')
  from native_changsheng_shadow_chain import phase as chain_phase
  handled=chain_phase(self,commit,b)
  if handled is not None:return handled
  packet=self.packet(b['row'],0);b['row']['phase']='missing';b['row']['transport_confirmed']=False;b['returning']=None
  b['outbox']=dict(token='cs-remove:'+_hash((r,self.scope)),packet=packet.hex(),operation='remove',until=self.owner.clock()+5)
  return self.plan('return_phase',b,commit.store,source=commit.action,packets=(packet,))
 def validate(self,p,draft=None):
  self.live()
  if type(p)is not Prepared or p.seal is not _SEAL or p.service is not self or p.signature!=_signature(p)or p.token in self.installed:raise ValueError('Sealed CS shadow proposal required')
  if self.base()!=p.before or _store(self.owner.store.state)!=p.before_store:raise ValueError('CS original Store/namespace CAS changed')
  if draft is not None and _store(draft)!=_store(p.after_store_state):raise ValueError('CS shadow final Store changed')
  if p.source is not None:
   from native_career_action_owner import validate
   validate(p.source,cooldowns=self.owner.cooldowns)
  return True
 def install(self,p):
  self.live()
  if type(p)is not Prepared or p.seal is not _SEAL or p.service is not self or p.signature!=_signature(p)or p.token in self.installed:raise ValueError('Sealed unconsumed CS shadow install required')
  actual=self.owner.store.state
  if actual is p.store_identity or _store(actual)!=_store(p.after_store_state):raise ValueError('Actual CS source Store replacement required')
  if p.source is not None and p.source.token not in getattr(self.e,'_career_action_installed',{}):raise ValueError('CS source ActionOwner install receipt missing')
  after=copy.deepcopy(p.after);row=after.get('row');packets=p.packets
  if row and self.owner.clock()>=row['until']and p.kind=='place':row['phase']='missing';after['outbox']=None;packets=()
  if row and self.owner.clock()>=row['until']and(p.kind=='displacement'or row['phase']=='active'):
   row.update(phase='cleanup',transport_confirmed=True);after['outbox']=None;packets=()
  self.e.state=copy.deepcopy(self.e.state)or{};self.e.state[KEY]=after;self.installed.add(p.token)
  if len(self.installed)>256:self.installed={p.token}
  from native_changsheng_shadow_chain import after_install
  after_install(self,p)
  cursor=getattr(self.e,'_career_tick_cursor',None)
  if row and row['phase']in('ground','transport')and cursor and cursor['next_at']>self.owner.clock()+.25:self.e._career_tick_cursor=dict(cursor,next_at=self.owner.clock()+.25)
  out=after.get('outbox')
  for packet in packets:
   token=out['token']if out and packet.hex()==out['packet']else p.token
   if int.from_bytes(packet[4:8],'big')==0x15f:
    token='cs-attack:'+p.token+':'+hashlib.sha256(packet).hexdigest()
    if not hasattr(self,'attacks'):self.attacks={}
    q=next(q for q in p.source.quotes if q['damage_plan'].get('original_numeric_leaf')==int.from_bytes(packet[12:16],'big'))
    plan=q['damage_plan'];self.attacks[token]=(p.source.token,self.owner.clock()+5,plan['changsheng_shadow_chain'],plan['shadow_index'])
   self.history[packet]=token
  while len(self.history)>1024:self.history.pop(next(iter(self.history)))
  return list(packets)
 def augment(self,context):
  b=self.base();out=copy.deepcopy(context);row=b.get('row');now=self.owner.clock()
  if row and row['phase']=='active'and row['transport_confirmed']and now<row['until']and self.owner.store.state.powers[0][0]>0:
   out['owned_shadow_position']=tuple(row['physical']);out['owned_shadow_actor']=row['actor'];out['shadow_owner_verified']=True
   out['shadow_owner_policy']=POLICY;out['return_motion_owner_verified']=True
  if(out.get('root')==ROOT and (self.e.state or{}).get('career_semantics',{}).get('12',{}).get('statuses',{}).get('shadow')
   and not out.get('shadow_owner_verified')and not(row and out.get('ordinal',0)>0 and(out.get('flow'),out.get('generation'))==(row['flow'],row['generation']))):raise ValueError('CS original shadow not transport-confirmed/expired')
  from native_changsheng_shadow_chain import facts as chain_facts
  return chain_facts(self,out)

def get(owner,e,context=None,*,create=False):
 if not enabled(e):return None
 old=getattr(owner.c,ATTR,None)
 if old is not None:
  try:old.live()
  except(ValueError,IndexError,AttributeError):
   rows=getattr(owner.c,ATTR+'_retired',[]);rows.append(old);setattr(owner.c,ATTR+'_retired',rows[-32:]);setattr(owner.c,ATTR,None);old=None
 if old is None and create:
  if context is None:raise ValueError('Actual CS shadow context required')
  old=Owner(owner,e,context);setattr(owner.c,ATTR,old)
 return old

def augment(owner,e,context):
 if not enabled(e):return context
 from native_changsheng_fusion import ROOTS as FUSIONS
 old=get(owner,e,context,create=context.get('root')in(ROOT,*FUSIONS))
 return old.augment(context)if old is not None else context

def prepare_source(owner,e,commit):
 old=get(owner,e)
 return old.source(commit)if old is not None else None

def prepare_phase(owner,e,commit):
 old=get(owner,e)
 return old.phase(commit)if old is not None else None

def prepare_tick(owner,e,state,draft,*,action=None):
 old=get(owner,e)
 return old.tick(state,draft,action=action)if old is not None else None

def validate(p,draft):return p.service.validate(p,draft)if p is not None else True

def installed(p):return p.service.install(p)if p is not None else[]

def send_owned_response(c,connection,packet):
 current=getattr(c,ATTR,None)
 for old in([current]if current is not None else[])+list(getattr(c,ATTR+'_retired',())):
  if packet not in old.history:continue
  token=old.history[packet]
  if token.startswith('cs-fusion-attack:'):
   record=old.__dict__.get('fusion_attacks',{}).get(token)
   if(not record or token in old.sent or old is not current or old.owner.clock()>=record['until']or old.e.generation!=record['generation']):return True
   old.live()
   if record['action']is not None and record['action']not in getattr(old.e,'_career_action_installed',{}):raise ValueError('影子伤害反馈缺少实际原Store完成凭据')
   if connection is not old.connection:raise ValueError('影子攻击反馈连接不符')
   from native_local_server import wire
   connection.sendall(wire(packet));old.sent[token]=(connection,packet,old.write,old.owner.clock());return True
  if token.startswith('cs-fusion-profile:'):
   if token in old.sent:return True
   if(c.npcs.scene!=old.scope[2]or getattr(c,'session_nonce',None)!=old.nonce or c.active[0].entry_skills is not old.e):return True
   if connection is not old.connection:raise ValueError('原融合影子清理连接不符')
   from native_local_server import wire
   connection.sendall(wire(packet));old.sent[token]=(connection,packet,old.write,old.owner.clock());return True
  if old is not current:return True
  try:old.live()
  except(ValueError,IndexError,AttributeError):return True
  token=old.history[packet]
  if token.startswith('cs-attack:'):
   source,until,chain,index=old.attacks[token]
   current=old.base().get('chain')
   if token in old.sent or old.owner.clock()>=until or not current or current['token']!=chain or current.get('owner')not in('shadow','done')or current.get('owner')=='done'and index!=4:return True
   if source not in getattr(old.e,'_career_action_installed',{}):raise ValueError('Actual shadow stage Store receipt required')
   if connection is not old.connection:raise ValueError('CS stage bound connection required')
   from native_local_server import wire
   connection.sendall(wire(packet));old.sent[token]=(connection,packet,old.write,old.owner.clock());return True
  b=old.base();out=b.get('outbox')
  if not out or out['token']!=old.history[packet]or out['packet']!=packet.hex()or old.owner.clock()>=out['until']:return True
  if out['token']in old.sent:return True
  if connection is not old.connection:raise ValueError('CS original bound connection required')
  from native_local_server import wire
  connection.sendall(wire(packet));old.write+=1;old.sent[out['token']]=(connection,packet,old.write,old.owner.clock());return True
 return False

def lease(e,scope,now):
 owner=getattr(e,'_career_cast_owner',None);s=get(owner,e)if owner is not None else None
 if s is None:return None
 try:
  s.live();row=s.base().get('row')
  if s.scope!=tuple(scope)or not row or row['phase']!='active'or not row['transport_confirmed']or now>=row['until']:return None
  if e.pending and now<e.pending.get('next_at',now):return None
  return 'actual_cs_shadow',dict(until=row['until'],actor=row['actor'],policy=POLICY)
 except(ValueError,AttributeError,IndexError):return None

def replaces_guard(e,context):
 if not(enabled(e)and context.get('root')==ROOT and lease(e,tuple(context['scope']),e.clock())is not None):return False
 # Current retained fullroot does have the exact260007 blocking frame.
 # Let existing Sequence._filters verify/remove that frame against typedlease.
 fn=e.row(ROOT)['functions']['NeedsStatusFunc']
 if fn.get('frames'):return False
 return fn.get('offline_omitted_unknown')is True

def motion_actions(owner,e,phase,actions):
 if not enabled(e)or phase['root']!=ROOT:return actions
 s=get(owner,e);b=s.base()if s is not None else{};r=b.get('returning')
 if not r:return actions
 if(phase['flow'],phase['generation'])!=(r['flow'],r['generation']):raise ValueError('CS return motion original generation mismatch')
 out=[]
 for a in actions:
  if a.get('kind')=='position_return':
   if _pos(a['position'])!=_pos(r['position']):raise ValueError('CS return destination differs from owned source')
   out.append(dict(a,kind='movement',mode='return_anchor',cs_shadow_token=r['token']))
  else:out.append(a)
 return out

def owned_anchor(a,action,position):
 if not enabled(a.controller)or a.root!=ROOT:return False
 s=get(a.owner,a.controller);b=s.base()if s is not None else{};r=b.get('returning');row=b.get('row')
 from native_career_motion_owner import _hash as motion_hash
 receipt='motion:'+motion_hash((a.scope,a.root,a.flow,a.generation,a.ordinal,action))
 committed=receipt in(a.controller.state or{}).get('status',{}).get('career_motion_receipts',())
 if(not r or not row or not row['transport_confirmed']or s.owner.clock()>=row['until']and not committed
  or action.get('cs_shadow_token')!=r['token']or( a.flow,a.generation)!=(r['flow'],r['generation'])
  or _pos(position)!=_pos(r['position'])):raise ValueError('CS typed original actor return anchor required')
 return True

def motion_behavior(a):
 if not enabled(a.controller)or a.root!=ROOT:return None
 s=get(a.owner,a.controller);r=s.base().get('returning')if s else None
 if not r:return None
 if(a.flow,a.generation)!=(r['flow'],r['generation']):raise ValueError('CS exact original return motion required')
 behavior=a.controller.row(RUSH)['behaviorID']
 if behavior!=RUSH or RUSH not in a.controller.profile.get('skills',()):raise ValueError('Existing learned same-career CS return behavior required')
 return behavior

def next_due(e,now):
 owner=getattr(e,'_career_cast_owner',None);s=get(owner,e)if owner is not None else None
 if s is None:return None
 b=s.base();row=b.get('row')
 if not row or row['phase']=='missing':return None
 r=b.get('chain')
 chain_due=r['next']if r and r.get('owner')=='shadow'else row['until']
 return min(now+.25,row['until'])if row['phase']in('ground','transport')else min(row['until'],chain_due)
