"""Async owned main-thread identity context; no attach or process access here."""
import copy,math,re,time,uuid,hashlib,struct
from pathlib import Path
from identity_ui_compat_clock import game_hour

class IdentityContextBridge:
 def __init__(self,terrain,*,timeout=2.0,freshness=1.0,wall_clock=time.time):
  if not 0<freshness<=timeout<=5:raise ValueError('Identity context time bounds')
  self.t=terrain;self.timeout=timeout;self.freshness=freshness;self.wall_clock=wall_clock
  self.context=None;self.sender=None;self.pending={};self.results={}
 def _context(self,scene,actor,map_id):
  fields=self.t._context(scene,actor,map_id)
  if (int(fields['actor'])>>48)&15!=1:raise ValueError('Identity context player RID')
  return fields
 def _prune(self,now):
  for token,p in list(self.pending.items()):
   if now>=p['_deadline']:
    self.results[token]=(now,self._failure(p,'identity_context_timeout'));del self.pending[token]
  self.results={k:v for k,v in self.results.items()if 0<=now-v[0]<=5}
  while len(self.results)>32:self.results.pop(next(iter(self.results)))
 @staticmethod
 def _failure(p,reason):
  out={k:p[k]for k in('token','scene','actor','map_id')}|dict(kind='identity_context_result',ok=False,reason=reason)
  if 'atlas_id'in p:out.update(atlas_id=p['atlas_id'],condition_pairs=copy.deepcopy(p['condition_pairs']))
  return out
 def request(self,scene,actor,map_id,*,atlas_id=None,condition_pairs=None):
  fields=self._context(scene,actor,map_id);token=uuid.uuid4().hex;atlas_fields={}
  if atlas_id is not None:
   from identity_performance_atlas import atlas
   row=atlas(atlas_id)
   if row['map_id']!=map_id:raise ValueError('Identity Atlas map scope')
   expected=[[r['id'],r['param']]for r in row['conditions']if r['id']]
   if len(expected)>4 or condition_pairs is not None and condition_pairs!=expected:raise ValueError('Identity original Atlas condition pairs')
   atlas_fields=dict(atlas_id=atlas_id,condition_pairs=expected)
  elif condition_pairs is not None:raise ValueError('Atlas ID required for condition scope')
  if atlas_id is None:
   from achievement_catalog import exploration_areas
   areas=exploration_areas(map_id)
   if areas:atlas_fields['achievement_areas']=areas
  with self.t.context_send_lock:
   with self.t.lock:
    now=self.t.clock();self._prune(now)
    if self.t.context!=fields or self.t.sender is None:return None
    sender=self.t.sender
    if self.context!=fields or self.sender is not sender:self.pending.clear();self.results.clear()
    if len(self.pending)>=16:return None
    self.context=dict(fields);self.sender=sender
    payload=dict(fields,token=token,**atlas_fields);self.pending[token]=dict(payload,_started=now,_deadline=now+self.timeout,_sender=sender)
   try:
    sender(dict(type='identity_context_scope',payload=dict(fields)))
    sender(dict(type='identity_context_command',payload=payload))
   except Exception:
    with self.t.lock:self.pending.pop(token,None)
    return None
  return token
 def revoke(self):
  with self.t.context_send_lock:
   with self.t.lock:
    had=self.context is not None;sender=self.sender;self.context=None;self.sender=None;self.pending.clear();self.results.clear()
   if had and sender is not None:
    try:sender(dict(type='identity_context_scope',payload=None))
    except Exception:pass
 def receive(self,value):
  if type(value)is not dict or value.get('kind')!='identity_context_result':return False
  with self.t.lock:
   now=self.t.clock();self._prune(now);p=self.pending.get(value.get('token'))
   if p is None or self.context!=self.t.context or p['_sender']is not self.t.sender or not 0<=now-p['_started']<self.timeout:return False
   if any(type(value.get(k))is not type(p[k])or value[k]!=p[k]for k in('scene','actor','map_id'))or type(value.get('ok'))is not bool:return False
   event={k:copy.deepcopy(value[k])for k in('kind','token','scene','actor','map_id','ok')}
   if 'atlas_id'in p:
    if value.get('atlas_id')!=p['atlas_id']or value.get('condition_pairs')!=p['condition_pairs']:return False
    event.update(atlas_id=p['atlas_id'],condition_pairs=copy.deepcopy(p['condition_pairs']))
   if not value['ok']:
    reason=value.get('reason')
    if type(reason)is not str or not 1<=len(reason)<=200:return False
    event['reason']=reason
   else:
    if 'achievement_areas'in p:
     if value.get('achievement_areas')!=p['achievement_areas']:return False
     reached=value.get('reached_areas')
     if reached is not None and (type(reached)is not list or any(type(a)is not int or a not in p['achievement_areas'] for a in reached)or len(set(reached))!=len(reached)):return False
     event['reached_areas']=copy.deepcopy(reached)
    pos,physical,factor=value.get('position'),value.get('physical_position'),value.get('z_factor')
    if type(pos)is not list or len(pos)!=4 or any(type(v)is not int or not -2**31<=v<2**31 for v in pos)or pos[3]!=0:return False
    if type(physical)is not list or len(physical)!=3 or any(type(v)not in(int,float)or not math.isfinite(v)or abs(v)>2**31-1 for v in physical):return False
    if type(factor)is not int or factor not in(1,2)or pos[:3]!=[math.trunc(physical[0]),math.trunc(physical[1]),math.trunc(physical[2]/factor)]:return False
    region=value.get('region_id');sample=value.get('sampled_at_ms');epoch=value.get('wall_epoch')
    if type(region)is not int or not 0<=region<=255 or type(sample)is not int or type(epoch)is not int or epoch!=sample//1000:return False
    if not -0.1<=self.wall_clock()-sample/1000<=self.freshness:return False
    definitions=[]
    if 'atlas_id'in p:
     rows=value.get('condition_definitions');wanted={c[0]for c in p['condition_pairs']}
     if type(rows)is not list or len(rows)!=len(wanted):return False
     seen=set()
     for row in rows:
      if type(row)is not dict or type(row.get('id'))is not int or row.get('id')not in wanted or row['id']in seen:return False
      try:raw=bytes.fromhex(row['raw'])
      except (ValueError,TypeError,KeyError):return False
      if type(row.get('condition_type'))is not int or type(row.get('parameters'))is not list or len(row['parameters'])!=3 or any(type(v)is not int for v in row['parameters']):return False
      if len(raw)!=28 or struct.unpack_from('<i',raw)[0]!=row['id']or list(struct.unpack_from('<4i',raw,12))!=[row['condition_type']]+row['parameters']:return False
      seen.add(row['id']);definitions.append(dict(id=row['id'],condition_type=row['condition_type'],parameters=copy.deepcopy(row['parameters']),raw=row['raw'],raw_sha256=hashlib.sha256(raw).hexdigest()))
    try:hour=game_hour(value.get('clock_snapshot'),epoch)
    except (ValueError,KeyError,TypeError,OverflowError):return False
    event.update(position=copy.deepcopy(pos),sampled_position=copy.deepcopy(pos[:3]),physical_position=copy.deepcopy(physical),z_factor=factor,
      region_id=region,game_hour=hour,condition_definitions=definitions,clock_snapshot=copy.deepcopy(value['clock_snapshot']),sampled_at=epoch,sampled_at_ms=sample)
   del self.pending[value['token']];self.results[value['token']]=(now,event)
  return True
 def take(self,token):
  if type(token)is not str or not re.fullmatch('[a-f0-9]{32}',token):return None
  with self.t.lock:
   now=self.t.clock();self._prune(now);found=self.results.pop(token,None)
   if found is None:return None
   received,event=found
   if self.context!=self.t.context or self.sender is not self.t.sender:return None
   if event['ok']and(not 0<=now-received<=self.freshness or not -0.1<=self.wall_clock()-event['sampled_at_ms']/1000<=self.freshness):return self._failure(event,'identity_context_stale')
   return copy.deepcopy(event)

def build_hook():return Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
