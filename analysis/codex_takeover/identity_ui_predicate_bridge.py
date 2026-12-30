"""Short-lived authoritative UI predicates on the existing owned script sender."""
import hashlib,json,time

class IdentityPredicateBridge:
 def __init__(self,terrain,*,clock=time.time):self.terrain=terrain;self.clock=clock;self.scope=None;self.revision=None
 def publish(self,scope,capability):
  t=self.terrain
  if t is None:return False
  fields=t._context(scope['scene'],scope['actor'],scope['map_id'])
  if type(capability)is not dict or set(capability)!={'can_add_pet','capacity','owned_count','cage_guids'}:raise ValueError('identity UI predicate fields')
  capacity,owned=capability['capacity'],capability['owned_count'];guids=capability['cage_guids']
  if type(capability['can_add_pet'])is not bool or type(capacity)is not int or not 0<=capacity<=200 or type(owned)is not int or not 0<=owned<=200:raise ValueError('identity UI predicate capacity')
  if type(guids)is not list or len(guids)>464 or len(set(guids))!=len(guids)or any(type(v)is not str or not v.isascii()or not v.isdecimal()or not 0<int(v)<2**64 for v in guids):raise ValueError('identity UI cage GUID scope')
  if capability['can_add_pet']!=(owned<capacity):raise ValueError('identity UI capacity predicate mismatch')
  now=int(self.clock()*1000);body=dict(fields,**capability)
  body['revision']=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':')).encode()).hexdigest()
  body.update(issued_at_ms=now,expires_at_ms=now+2000)
  with t.context_send_lock:
   with t.lock:
    if t.context!=fields or t.sender is None:return False
    sender=t.sender
   try:sender(dict(type='identity_ui_predicates',payload=body))
   except Exception:return False
  self.scope=fields;self.revision=body['revision'];return True
 def revoke(self):
  t=self.terrain
  if self.scope is not None and t is not None:
   with t.context_send_lock:
    with t.lock:sender=t.sender
    if sender:
     try:sender(dict(type='identity_ui_predicates',payload=None))
     except Exception:pass
  self.scope=None;self.revision=None
