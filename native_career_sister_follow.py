"""Grounded original sister BC_MOVE7 on existing Tick/Store/socket owners.

Original NPC bIsFollow/nSpeed500 and SisterCfg Walk500 are retained. LOCAL
150cm idle tolerance(100 hands),500cm step and500cm/s server timeline are
explicit reconstruction. Real sendall is command delivery,not native arrival.
No background timer/writer/player event31/save spawn edit is introduced.
"""
from dataclasses import dataclass
import copy,hashlib,math
from native_career_state_patch import _freeze
from native_career_sister_owner import SisterOwner
from native_career_action_read import active,now as action_now
from native_dungeon_packets import _npc_ground_path,build_npc_stop

_SEAL=object();SPEED=500;STEP=500;TOLERANCE=150;HANDS=100;DEADLINE=1.5;DRIFT=60;MAX_STEP=80
POLICY='LOCAL original-follow-enabled sister;grounded500cm/s server timeline after real sendall;not native arrival'
def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()
def _life(entity):return(entity['actor'],entity['generation'],entity['summoned_at'])
def _busy(e):
 now=action_now(e)
 return bool(e.pending and e.pending.get('valid')is True or any(p.get('valid')is True and p.get('generation')==e.generation
  and p.get('kind')=='default'and not p.get('done')and now<p.get('expires',0)for p in e.issued.values()))
def _lerp(path,wire,at):
 sizes=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])];total=sum(sizes);left=max(0,min(total,at))
 for i,size in enumerate(sizes):
  if left<=size or i==len(sizes)-1:
   ratio=left/size if size else 1;pos=tuple(path[i][j]+(path[i+1][j]-path[i][j])*ratio for j in range(3))+(path[i][3],)
   w=tuple(round(wire[i][j]+(wire[i+1][j]-wire[i][j])*ratio)for j in range(3))+(wire[i][3],)
   return pos,w,total
  left-=size
 raise ValueError('Original grounded sister path unavailable')

def _valid_job(job,entity,e,owner,now):
 valid_at=now if job.get('answer')is None else job['answered_at']
 return(job['generation']==e.generation and job['life']==_life(entity)
  and job['start']==tuple(entity['position']) and valid_at<job['deadline']
  and math.dist(owner[:3],job['owner'][:3])<=DRIFT)

def _ground_path(scope,job,answer):
 rows=answer.get('points')if type(answer)is dict else None
 if type(answer)is not dict or answer.get('scene')!=scope[2]or type(rows)not in(list,tuple)or len(rows)!=4:raise ValueError('Actual four-point sister follow terrain required')
 found={r.get('key'):r for r in rows if type(r)is dict};path=[];wire=[];previous=job['start'][2]
 for q in job['points']:
  r=found.get(q['key'])
  if not r or r.get('ok')is not True or any(r.get(k)!=q[k]for k in('x','y','layer')):raise ValueError('Sister follow original terrain identity changed')
  z=r.get('physical_z');wz=r.get('wire_z')
  if any(type(v)not in(int,float)or not math.isfinite(v)for v in(z,wz))or abs(z-previous)>MAX_STEP:raise ValueError('Sister follow terrain step unavailable')
  path.append((q['x'],q['y'],z,q['layer']));wire.append((q['x'],q['y'],round(wz),q['layer']));previous=z
 return path,wire

@dataclass(frozen=True)
class Receipt:
 seal:object;driver:object;connection:object;token:str;packet:bytes;at:float;serial:int

class Driver:
 def __init__(self,service):
  if type(service)is not SisterOwner:raise ValueError('Actual sister follow owner required')
  self.service=service;self.job=None;self.receipts={};self.serial=0
 def revoke(self):self.job=None;self.receipts.clear()
 def outbox(self):
  s=self.service;s._live(allow_dead=True);row=s.ledger();out=row.get('follow_outbox');entity=row['entity']
  if not out or not entity or row['pending']or tuple(out['life'])!=_life(entity)or(out['generation']!=s.e.generation and not out.get('forced')):return()
  return tuple(bytes.fromhex(v)for v in out['packets'])
 def send_if_owned(self,connection,packet):
  if packet not in self.outbox():return False
  s=self.service
  if connection is not s._connection:raise ValueError('Actual same sister follow connection required')
  out=s.ledger()['follow_outbox']
  for r in self.receipts.values():
   if r.token==out['token']and r.packet==packet:return True
  from native_local_server import wire
  connection.sendall(wire(packet));self.serial+=1
  from native_career_sister_transport import sent as record_sent
  record_sent(s,packet)
  r=Receipt(_SEAL,self,connection,out['token'],packet,s.owner.clock(),self.serial);self.receipts[self.serial]=r
  return True
 def _out(self,row,kind,packets,**kw):
  s=self.service;entity=row['entity'];now=action_now(s.owner)
  token=_hash((s.scope,_life(entity),s.e.generation,kind,now,kw))
  row['follow_outbox']=dict(kind=kind,token=token,life=_life(entity),generation=s.e.generation,
   packets=[p.hex()for p in packets],created_at=now,**kw)
  return token
 def _quote(self,row,event,*,packets=(),state=None,store_draft=None):
  s=self.service;state=copy.deepcopy(s.e.state if state is None else state)
  return s._prepare('follow',event,state,row,packets=packets,store_draft=store_draft,
   applied=[dict(kind='owned_sister_follow',source_root=11141068,policy=POLICY)])
 def _stop(self,row,event,*,state=None,store_draft=None):
  entity=row['entity'];motion=entity.pop('follow_motion',None);direction=entity.get('owned_facing_radians',0.)
  packet=build_npc_stop(entity['actor'],entity['wire'],direction)
  self._out(row,'stop',(packet,));return self._quote(row,event,packets=(packet,),state=state,store_draft=store_draft)
 def prepare_displacement(self,proof,*,store_draft):
  from native_dungeon_jiaowang_motion import validate_grounded,POLICY as DISPLACEMENT_POLICY
  from npc_protocol import build_npc_position_sync
  s=self.service;validate_grounded(s,proof);row=s.ledger();entity=row['entity']
  packet=build_npc_position_sync(entity['actor'],*proof.wire)
  entity.pop('follow_motion',None)
  self._out(row,'blink',(packet,),physical=proof.physical,wire=proof.wire,command=DISPLACEMENT_POLICY,forced=True)
  return self._quote(row,proof.token,packets=(packet,),store_draft=store_draft)
 def prepare_source(self):
  s=self.service;live=s._live();row=s.ledger();entity=row['entity'];now=action_now(s.owner);e=s.e
  if not entity or row['pending']:
   self.revoke();return None
  acknowledgements=row.get('follow_acknowledgements',[])
  for key,r in list(self.receipts.items()):
   if r.token in acknowledgements:self.receipts.pop(key,None)
  out=row.get('follow_outbox')
  if out:
   if not any(r.token==out['token']for r in self.receipts.values())and not out.get('forced')and(out['generation']!=e.generation or _busy(e)):
    self.job=None
   return None
  if entity.get('follow_motion'):return None
  if _busy(e):self.job=None;return None
  owner=live['physical'];start=tuple(entity['position'])
  if owner[3]!=start[3]:self.job=None;return None
  distance=math.dist(owner[:3],start[:3])
  if distance<=(HANDS if row['hands']else TOLERANCE):self.job=None;return None
  if self.job is not None:
   job=self.job
   if not _valid_job(job,entity,e,owner,s.owner.clock()):self.job=None;return None
   if job.get('answer')is None:
    answer=s.owner.terrain.take(job['ticket'])
    if answer is None:return None
    answered_at=s.owner.clock()
    try:path,_=_ground_path(s.scope,job,answer)
    except ValueError:
     self.job=None
     raise
    if tuple(path[-1])==start:self.job=None;return None
    job.update(answer=copy.deepcopy(answer),answered_at=answered_at)
   return None
  travel=min(distance,STEP);end=tuple(start[i]+(owner[i]-start[i])*travel/distance for i in range(3))+(start[3],)
  points=tuple(dict(key=f'sister-follow:{entity["actor"]}:{e.generation}:{now}:{i}',x=round(start[0]+(end[0]-start[0])*i/3),
   y=round(start[1]+(end[1]-start[1])*i/3),layer=start[3])for i in range(4))
  ticket=s.owner.terrain.request(s.scope[2],s.scope[0],s.scope[1],list(points),entity['wire'][2])
  if not ticket:raise ValueError('Original sister follow terrain provider unavailable')
  self.job=dict(generation=e.generation,life=_life(entity),start=start,owner=owner,points=points,ticket=ticket,deadline=s.owner.clock()+DEADLINE,answer=None,answered_at=None)
  return None
 def prepare(self,*,state=None,store_draft=None):
  s=self.service
  if active(s.e)is None:self.prepare_source()
  live=s._live();row=s.ledger();entity=row['entity'];now=action_now(s.owner);e=s.e
  if not entity or row['pending']:return None
  acknowledgements=row.get('follow_acknowledgements',[])
  out=row.get('follow_outbox')
  if out:
   receipt=next((r for r in self.receipts.values()if r.token==out['token']),None)
   if receipt:
    if(receipt.seal is not _SEAL or receipt.driver is not self or receipt.connection is not s._connection
     or receipt.packet.hex()not in out['packets']or tuple(out['life'])!=_life(entity)):raise ValueError('Actual sister follow send receipt required')
    if out['kind']=='blink':
     entity.update(position=tuple(out['physical']),wire=tuple(out['wire']),position_origin=out['command'])
     entity.pop('follow_motion',None)
    elif out['kind']=='move':
     entity['follow_motion']=dict(token=out['token'],generation=out['generation'],at=receipt.at,
      physical=out['physical'],wire=out['wire'],speed=SPEED,policy=POLICY)
    else:entity.pop('follow_motion',None)
    row['follow_acknowledgements']=(acknowledgements+[out['token']])[-32:];row.pop('follow_outbox',None)
    # A new cast may have arrived after real delivery. Start the exact sent
    # timeline,then stop at its current grounded projection in this same tick.
    if entity.get('follow_motion')and(out['generation']!=e.generation or _busy(e)):
     m=entity['follow_motion'];p,w,_=_lerp(m['physical'],m['wire'],SPEED*max(0,now-m['at']));entity.update(position=p,wire=w)
     return self._stop(row,'sent-follow-revoked:'+out['token'],state=state,store_draft=store_draft)
    return self._quote(row,'follow-ack:'+out['token'],state=state,store_draft=store_draft)
   if not out.get('forced')and(out['generation']!=e.generation or _busy(e)):
    # The old command was never sent;forgetting it cannot teleport anything.
    row.pop('follow_outbox',None)
    return self._quote(row,'unsent-follow-cancel:'+out['token'],state=state,store_draft=store_draft)
   return None
  motion=entity.get('follow_motion')
  if motion:
   p,w,total=_lerp(motion['physical'],motion['wire'],SPEED*max(0,now-motion['at']))
   entity.update(position=p,wire=w,position_origin=POLICY)
   if motion['generation']!=e.generation or _busy(e)or SPEED*max(0,now-motion['at'])>=total:
    return self._stop(row,'follow-stop:'+motion['token']+':'+str(now),state=state,store_draft=store_draft)
   if tuple(p)==tuple(s.ledger()['entity']['position']):return None
   return self._quote(row,'follow-progress:'+motion['token']+':'+str(now),state=state,store_draft=store_draft)
  if _busy(e):return None
  owner=live['physical'];start=tuple(entity['position'])
  if owner[3]!=start[3]:return None
  distance=math.dist(owner[:3],start[:3])
  if distance<=(HANDS if row['hands']else TOLERANCE):return None
  job=self.job
  if job is None or not _valid_job(job,entity,e,owner,s.owner.clock())or job.get('answer')is None:return None
  path,wire=_ground_path(s.scope,job,job['answer'])
  if tuple(path[-1])==start:return None
  direction=math.atan2(path[-1][1]-start[1],path[-1][0]-start[0])
  packet=_npc_ground_path(entity['actor'],wire,direction,speed=SPEED)
  entity.update(owned_facing_radians=direction,owned_facing_verified=True,owned_facing_origin='server-authored original sister BC_MOVE7')
  self._out(row,'move',(packet,),physical=path,wire=wire)
  return self._quote(row,'follow-move:'+str(job['ticket']),packets=(packet,),state=state,store_draft=store_draft)
 def installed(self,proposal):
  from native_career_sister_owner import Proposal,_SEAL as OWNER_SEAL,_signature
  s=self.service
  if(type(proposal)is not Proposal or proposal.seal is not OWNER_SEAL or proposal.service is not s
   or proposal.signature!=_signature(proposal)or proposal.token not in s.installed
   or s.owner.store.state is proposal.store_identity or s.owner.store.state!=proposal.after_store_state):
   raise ValueError('Sister follow cleanup requires the original completed Store and installation')
  before=s.ledger(proposal.before_state);after=s.ledger(proposal.state)
  before_entity=before['entity'];entity=after['entity'];job=self.job
  ended=before_entity is not None and(entity is None or _life(entity)!=_life(before_entity))
  if job is not None:
   move_token='sister:'+_hash((s.scope,'follow','follow-move:'+str(job['ticket']),after['revision'],after.get('pending')))
   if proposal.event=='follow'and proposal.token==move_token:
    out=after.get('follow_outbox')
    if(not out or out['kind']!='move'or tuple(out['life'])!=job['life']or out['generation']!=job['generation']
     or before_entity is None or _life(before_entity)!=job['life']or tuple(before_entity['position'])!=job['start']):
     raise ValueError('Installed sister move does not own the retained ground job')
    self.job=None
   elif ended and job['life']==_life(before_entity):self.job=None
  acknowledged=set(after.get('follow_acknowledgements',()))-set(before.get('follow_acknowledgements',()))
  retired=before.get('follow_outbox')if ended else None
  for key,receipt in tuple(self.receipts.items()):
   if receipt.token in acknowledged or retired is not None and receipt.token==retired['token']:
    self.receipts.pop(key)

def driver(service):
 d=getattr(service,'_follow_driver',None)
 if d is None:d=Driver(service);service._follow_driver=d
 if type(d)is not Driver or d.service is not service:raise ValueError('Actual source-owned sister follow driver required')
 return d

def next_due(state,now):
 row=(state or{}).get('career_sister_owner',{});entity=row.get('entity')or{}
 return now+.25 if row.get('follow_outbox')or entity.get('follow_motion')else None
