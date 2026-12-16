"""Approved self pet propagation, frozen ticket and one atomic settlement.

Original table eligibility/cost/output resources remain authoritative. Genetics
is the explicitly approved local rule in identity_pet_propagation. A pending
ticket is durably reserved BEFORE drawing; failure cannot expose/re-roll a
different child through a changed native request flow. No process access.
"""
import copy,hashlib,json,math,re
from cultivation_state import validate_json
from identity_core import validate_core
from identity_catalog import IdentityCatalog
import identity_hunting_pet_catalog as pet_resources
import identity_hunting_pet_protocol as wire
import identity_pet_propagation_catalog as definitions
import identity_pet_propagation as rules

KEY='pet_propagation'
MAX_TICKETS=4096
GEN_FIELDS=('rid','type_id','gender','propagate_count','birth_time','frozen_time','status_mask','purity_value')
GEN_KEYS=frozenset(GEN_FIELDS)
RECEIPT=re.compile(r'id_[0-9a-f]{64}')
HASH=re.compile(r'[0-9a-f]{64}')
# Original1EF6E94 error+0x20F84 dispatch, independently native-codec tested.
ERRORS=dict(XYERR_PET_PROPAGATION_MONEY=-135030,XYERR_PET_PROPAGATION_BAG_LEFT=-135029,
 XYERR_PET_PROPAGATION_ADULT=-135028,XYERR_PET_PROPAGATION_COUNT_LIMIT=-135027,
 XYERR_PET_PROPAGATION_MODEL=-135026,XYERR_PET_PROPAGATION_GENDER=-135025,
 XYERR_PET_PROPAGATION_LIMITED=-135036,XYERR_PET_NOT_EXIST=-135009,XYERR_PET_DEAD=-135010)
INVALID_ACTION=-135024
SYS_BUSY=-135023

def _error(error):return ERRORS.get(str(error),INVALID_ACTION)

def _int(value,lo=0,hi=2**63):
 if type(value)is not int or not lo<=value<hi:raise ValueError('pet propagation integer bounds')
 return value

def _token(value):
 if type(value)is not str or RECEIPT.fullmatch(value)is None:raise ValueError('real identity propagation receipt token required')
 return value

def _json(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def initial_state(actor):return dict(version=1,actor=_int(actor,1,2**64),tickets={})

def _parents(owned,male,female):
 rows=[]
 for rid in(male,female):
  row=owned.get(str(rid))
  if type(row)is not dict:raise ValueError('XYERR_PET_NOT_EXIST')
  result={k:copy.deepcopy(row[k])for k in GEN_FIELDS}
  # Only bit5 affects original frozen-age arithmetic. Favourite/follow/name
  # changes must not create a fresh genetic ticket for the same generation.
  result['status_mask']&=32
  rows.append(result)
 return rows

def _generation(actor,parents):
 return hashlib.sha256(_json(dict(actor=actor,parents=parents,policy=rules.POLICY)).encode()).hexdigest()

def _same_parent_generation(left,right):
 # 跟随启停会改变年龄锚点；旧票据仍按完整原快照校验 hash 和输出。
 return all(a[field]==b[field]for a,b in zip(left,right)
  for field in('rid','type_id','gender','propagate_count','purity_value'))

TICKET_KEYS=frozenset(('actor','parents','token','created_at','status','completed_at','completion_receipt',
 'outputs','policy','source_sha256','pet_source_sha256'))

def validate_state(value,*,actor=None):
 validate_json(value)
 if type(value)is not dict or set(value)!={'version','actor','tickets'}or type(value['version'])is not int or value['version']!=1:raise ValueError('pet propagation state schema')
 owner=_int(value['actor'],1,2**64)
 if actor is not None and(type(actor)is not int or actor!=owner):raise ValueError('foreign pet propagation actor')
 if type(value['tickets'])is not dict or len(value['tickets'])>MAX_TICKETS:raise ValueError('pet propagation ticket capacity')
 for generation,row in value['tickets'].items():
  if type(generation)is not str or HASH.fullmatch(generation)is None or type(row)is not dict or set(row)!=TICKET_KEYS:raise ValueError('pet propagation ticket fields')
  if type(row['actor'])is not int or row['actor']!=owner or row['policy']!=rules.POLICY:raise ValueError('pet propagation ticket actor/policy')
  _token(row['token']);_int(row['created_at'],0,2**31);_int(row['completed_at'],0,2**31)
  if row['source_sha256']!=definitions.SOURCE_SHA256 or row['pet_source_sha256']!=pet_resources.SOURCE_SHA:raise ValueError('original pet propagation source changed')
  parents=row['parents']
  if type(parents)is not list or len(parents)!=2:raise ValueError('pet propagation parent pair')
  for p,gender in zip(parents,(0,1)):
   if type(p)is not dict or set(p)!=GEN_KEYS:raise ValueError('pet propagation parent generation fields')
   _int(p['rid'],1,2**64);_int(p['type_id'],1,2**31);_int(p['propagate_count'],0,2**31)
   for field in('birth_time','frozen_time','purity_value'):_int(p[field],0,2**31)
   if type(p['gender'])is not int or p['gender']!=gender or type(p['status_mask'])is not int or p['status_mask']not in(0,32):raise ValueError('pet propagation parent generation gender/status')
  if parents[0]['rid']==parents[1]['rid']or _generation(owner,parents)!=generation:raise ValueError('pet propagation generation hash')
  owned={str(p['rid']):p for p in parents}
  # Check the original qualification at ticket reservation. No RNG executes
  # while validating a pending reservation that has not yet reached disk.
  definitions.qualify_pair(owned,parents[0]['rid'],parents[1]['rid'],now=row['created_at'],self_propagation=True,free_bag_slots=2,silver_balance=2**63-1)
  if row['status']=='pending':
   if row['completed_at']!=0 or row['completion_receipt']!=''or row['outputs']!=[]:raise ValueError('pending pet propagation settlement fields')
  elif row['status']=='complete':
   _token(row['completion_receipt'])
   if row['completed_at']<row['created_at']:raise ValueError('pet propagation settlement clock reversed')
   expected=rules.quote_breed(owned,parents[0]['rid'],parents[1]['rid'],now=row['created_at'],self_propagation=True,
    free_bag_slots=2,silver_balance=2**63-1,token=row['token'],actor=owner)
   if row['outputs']!=expected['outputs']:raise ValueError('pet propagation frozen offspring changed')
  elif row['status']=='cancelled':
   _token(row['completion_receipt'])
   if not row['completed_at']or row['completed_at']<row['created_at']or row['outputs']!=[]:raise ValueError('cancelled pet propagation settlement fields')
  else:raise ValueError('pet propagation ticket status')
 return copy.deepcopy(value)

def require_self_propagation(core,catalog=None):
 """Read actual selected hunter26/1 and its original capability, never C63."""
 c=catalog or IdentityCatalog();validate_core(core,c)
 selected=[r for r in core.get('identities',[])if r['identity_id']==7 and r['identity_state']==2]
 if len(selected)!=1 or not any(n['talent_id']==26 and n['talent_level']>=1 for n in selected[0]['talents']):raise ValueError('XYERR_PET_PROPAGATION_LIMITED')
 original=c.talent(7,26,1)
 if not any(e['type']=='ITAE_SELF_PROPATATION'for e in c.effects(original)):raise ValueError('original hunter26 self-propagation capability missing')
 return True

class Propagation:
 def __init__(self,pets):self.pets=pets;self.h=pets.h;self.c=pets.c
 @property
 def state(self):return validate_state(self.h.state['activities'].get(KEY,initial_state(self.h.mall.actor)),actor=self.h.mall.actor)
 def _now(self):
  value=self.h.clock()
  if type(value)not in(int,float)or not math.isfinite(value)or not 0<=value<2**31:raise ValueError('pet propagation server epoch bounds')
  return int(value)
 def _free_slots(self):
  state=self.h.mall.store.state;capacity=_int(state.bag_slots,1,definitions.MAX_ORDINARY_SLOTS+1)
  occupied={i.position for i in state.items if i.container==2 and 0<=i.position<capacity}
  return capacity-len(occupied) # Excludes extra300 food/task area and tools.
 def _identity(self,state):
  new=copy.deepcopy(self.h.state);new['activities'][KEY]=validate_state(state,actor=self.h.mall.actor);return new
 def cancel_pending(self,state,generations,operation,inner,now):
  receipt=self.h.tx.token(operation,inner)
  for generation in generations:
   state['tickets'][generation].update(status='cancelled',completed_at=now,completion_receipt=receipt,outputs=[])
  return validate_state(state,actor=self.h.mall.actor)
 def cancel_invalid_pending(self):
  state=self.state;owned=self.pets.state['owned']
  generations=sorted(key for key,row in state['tickets'].items()if row['status']=='pending'and any(
   str(parent['rid'])not in owned or owned[str(parent['rid'])]['propagate_count']!=parent['propagate_count']
   for parent in row['parents']))
  if not generations:return []
  now=self._now();operation='pet_propagate_cancel'
  command=dict(action='cancel_invalid_pet_propagation',generations=generations,at=now);inner=_json(command).encode()
  state=self.cancel_pending(state,generations,operation,inner,now)
  return self.h._commit(operation,command,inner,self.h._plan(self._identity(state),response=[]))
 def _replay(self):
  # Outputs/born are visual notifications, never replay old append/popups.
  return [wire.prop_reply(),wire.pet_bag(self.pets.state['owned'].values()),*self.h.mall.snapshot_packets()]
 def handle_request(self,mid,inner):
  if mid!=0x48db or len(inner)<29 or inner[28]!=6:return None
  if int.from_bytes(inner[16:24],'big')!=self.h.mall.actor:return []
  try:command=wire.decode_request(inner,self.h.mall.actor)
  except(ValueError,TypeError,KeyError)as error:
   self.h.emit('identity_pet_propagation_rejected',reason=str(error),phase='protocol');return [wire.prop_reply(error=INVALID_ACTION)]
  if command.get('action')!='propagate_pets':return None
  try:
   self.pets._scope();now=self._now()
   old=self.h.tx.previous('pet_propagate',command,inner)
   if old is not None:return self._replay()
   state=self.state;request_token=self.h.tx.token('pet_propagate',inner)
   if any(row['status']=='complete'and row['token']==request_token for row in state['tickets'].values()):return self._replay()
   if any(row['status']=='cancelled'and row['token']==request_token for row in state['tickets'].values()):raise ValueError('pet propagation ticket cancelled')
   capability=require_self_propagation(self.h.state['core'],self.h.catalog)
   pets=self.pets.state;owned=pets['owned'];male=command['male_rid'];female=command['female_rid']
   free=self._free_slots();silver=self.h.mall.store.state.wallets.get('silver',0)
   definitions.qualify_pair(owned,male,female,now=now,self_propagation=capability,free_bag_slots=free,silver_balance=silver)
   parents=_parents(owned,male,female);generation=_generation(self.h.mall.actor,parents)
   ticket=state['tickets'].get(generation)
   if any(row['status']=='cancelled'and _same_parent_generation(parents,row['parents'])for row in state['tickets'].values()):raise ValueError('pet propagation ticket cancelled')
   pending=[(key,row)for key,row in state['tickets'].items()
    if row['status']=='pending'and _same_parent_generation(parents,row['parents'])]
   if len(pending)>1:raise ValueError('ambiguous pending pet propagation generation')
   if pending:generation,ticket=pending[0]
   if ticket is None:
    if any(row['status']=='pending'and any(parent['rid']in(male,female)for parent in row['parents'])for row in state['tickets'].values()):raise ValueError('pet parents reserved by pending propagation')
    if len(state['tickets'])>=MAX_TICKETS:raise ValueError('pet propagation ticket ledger full')
    ticket=dict(actor=self.h.mall.actor,parents=parents,token=self.h.tx.token('pet_propagate',inner),created_at=now,
      status='pending',completed_at=0,completion_receipt='',outputs=[],policy=rules.POLICY,
      source_sha256=definitions.SOURCE_SHA256,pet_source_sha256=pet_resources.SOURCE_SHA)
    state['tickets'][generation]=ticket
    # Only qualification ran so far. Persist the real request's seed before
    # quote_breed performs any draw or exposes an offspring result.
    self.h._commit('pet_propagate_ticket',dict(generation=generation,request_token=ticket['token']),inner,
      self.h._plan(self._identity(state),response=[]))
    state=self.state;ticket=state['tickets'].get(generation)
    if ticket is None:raise ValueError('pet propagation reservation did not commit')
   if ticket['status']=='complete':return self._replay()
   if now<ticket['created_at']:raise ValueError('pet propagation server clock reversed')
   # Re-read trusted state after reservation; no saved client bool, price,
   # inventory capacity or old parent object is settlement authority.
   self.pets._scope();require_self_propagation(self.h.state['core'],self.h.catalog)
   pets=self.pets.state;owned=pets['owned']
   if not _same_parent_generation(_parents(owned,male,female),ticket['parents']):raise ValueError('pet parent generation changed after ticket reservation')
   q=rules.quote_breed(owned,male,female,now=now,self_propagation=True,free_bag_slots=self._free_slots(),
     silver_balance=self.h.mall.store.state.wallets.get('silver',0),token=ticket['token'],actor=self.h.mall.actor)
   if q['expected_owned']!=owned:raise ValueError('pet propagation parent quote stale')
   pets['owned']=q['owned_after'];ticket['status']='complete';ticket['completed_at']=now
   ticket['completion_receipt']=self.h.tx.token('pet_propagate',inner);ticket['outputs']=copy.deepcopy(q['outputs'])
   new=self._identity(state);new['activities']['pets']=self.pets._identity(pets)['activities']['pets']
   packets=[wire.prop_reply(),wire.prop_outputs(q['outputs']),wire.pet_bag(pets['owned'].values())]
   out=self.h._commit('pet_propagate',command,inner,self.h._plan(new,costs=q['costs'],pet_cages=q['cage_grants'],response=packets))
   self.h.emit('identity_pet_propagated',generation=generation,parents=[str(male),str(female)],outputs=q['outputs'],
    policy=q['policy'],original_genetics_recovered=False,original_probability_units_recovered=False)
   return out
  except OSError as error:
   self.h.emit('identity_pet_propagation_io_failure',reason=str(error));return [wire.prop_reply(error=SYS_BUSY)]
  except(ValueError,TypeError,KeyError)as error:
   self.h.emit('identity_pet_propagation_rejected',reason=str(error),phase='qualification_or_settlement')
   return [wire.prop_reply(error=_error(error))]
