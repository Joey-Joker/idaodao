"""Unactivated, explicit-duration LOCAL music-gain candidate; no runtime hooks.

Original Buff Persist numbers/IDs and actual learned talent levels are used.
Activation/level association and600000/1800000ms TTL are declared local policy,
not recovered original server TTL. No packets, power restores or file writes.
"""
from dataclasses import dataclass,field
import copy,hashlib,json,re
import identity_music as music
import identity_music_effects as effects
import identity_performance as performance

POLICY='offline-music-original-flat-self-completion-v1'
DURATIONS=(600000,1800000)
MAX_COMPLETIONS=4096
TOKEN=re.compile(r'id_[0-9a-f]{64}')
HEX=re.compile(r'[0-9a-f]{64}')
# Explicit actual IDs, NOT group+rank arithmetic or the captured main rank.
SONGS={
 1:dict(identity=1,talent=13,group=340016,ids=(340016,340029,340030,340146,340147,341006,341007)),
 7:dict(identity=2,talent=63,group=340022,ids=(340022,340043,340044,340045,340046,340163,340164,340165)),
 9:dict(identity=1,talent=14,group=340023,ids=(340023,340047,340048,340049,340050)),
}
_SEAL=object()
class LocalGainError(ValueError):pass

def _int(v,lo=0,hi=2**63):
 if type(v)is not int or not lo<=v<hi:raise LocalGainError('local music integer bounds')
 return v
def _actor(v):return _int(v,1,2**64)
def _token(v):
 if type(v)is not str or TOKEN.fullmatch(v)is None:raise LocalGainError('actual identity receipt token required')
 return v
def _json(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def _quote_json(q):
 q=copy.deepcopy(q);q['packets']=[p.hex()for p in q['packets']];return _json(q)
def _quote_restore(value):
 q=json.loads(value);q['packets']=[bytes.fromhex(p)for p in q['packets']];return q
def _command(command):
 if command.get('action')=='music_play':return dict(action='music_play',music_id=command['music_id'])
 if command.get('action')=='music_prelude':return dict(action='music_prelude',count=command['count'],inputs_hex=command['inputs'].hex())
 raise LocalGainError('original score start command required')
def _grade(core,song_id):
 if type(song_id)is not int or song_id not in SONGS:raise LocalGainError('only original songs1/7/9 are local gain candidates')
 if song_id not in performance.capabilities(core)['music_ids']:raise LocalGainError('original score not actually learned')
 cfg=SONGS[song_id];records=[r for r in core['identities']if r['identity_state']==2 and r['identity_id']==cfg['identity']]
 if len(records)!=1:raise LocalGainError('actual selected music identity required')
 nodes=[n for n in records[0]['talents']if n['talent_id']==cfg['talent']]
 if len(nodes)>1:raise LocalGainError('duplicate original strengthening talent')
 level=nodes[0]['talent_level']if nodes else 0
 _int(level,0,len(cfg['ids']));bid=cfg['ids'][level];row=effects.buff(bid)
 if row['group']!=cfg['group']or row['level']!=level+1:raise LocalGainError('actual Buff level association inconsistent')
 return cfg,level,bid

@dataclass(frozen=True)
class _Started:
 seal:object=field(repr=False)
 actor:int;scene:str;song_id:int;strengthening_level:int;buff_id:int
 start_receipt:str;started_monotonic_ms:int;quote_json:str=field(repr=False)
 command_json:str=field(repr=False);core_json:str=field(repr=False);effect_sha:str

@dataclass(frozen=True)
class _Completed:
 seal:object=field(repr=False);producer:object=field(repr=False)
 started:_Started=field(repr=False);completed_at_ms:int;completion_receipt:str

class CompletionProducer:
 """One original Music session; caller cancels on the real Music cancellation.

 begin runs at real quote_start using current core BEFORE saving the start.
 complete runs only after original quote_complete has succeeded, before its
 atomic transaction. It also checks the actual durable music_start receipt.
 Do not call this from a client completion message or serialized dictionaries.
 """
 def __init__(self):self._active=None;self._completed=None
 def cancel(self):self._active=None;self._completed=None
 def begin(self,context,start_quote,command,*,start_receipt,started_monotonic_ms):
  if self._active is not None:raise LocalGainError('one candidate score session at a time')
  _token(start_receipt);_int(started_monotonic_ms)
  scope,_,_=music._solo(context);sid=int(start_quote['song']['ID']);cfg,level,bid=_grade(context['core'],sid)
  expected=music.quote_start(context,start_quote['expected_rows'],command,start_quote['started_at'])
  if expected!=start_quote:raise LocalGainError('original score start quote differs')
  self._active=_Started(_SEAL,scope['actor'],scope['scene'],sid,level,bid,start_receipt,
   started_monotonic_ms,_quote_json(start_quote),_json(_command(command)),_json(context['core']),effects.source_sha())
  return self._active
 def complete(self,context,identity,completion_quote,*,completion_receipt,now_ms,monotonic_ms):
  start=self._active
  if type(start)is not _Started or start.seal is not _SEAL:raise LocalGainError('no actual active candidate score')
  _token(completion_receipt);_int(now_ms);_int(monotonic_ms)
  if identity['core']!=context['core']:raise LocalGainError('current authoritative core differs')
  if effects.source_sha()!=start.effect_sha:raise LocalGainError('original music Buff source changed')
  scope,_,_=music._solo(context)
  if(scope['actor'],scope['scene'])!=(start.actor,start.scene):raise LocalGainError('candidate actor/scene changed')
  if start.song_id not in performance.capabilities(context['core'])['music_ids']:raise LocalGainError('score no longer owned at completion')
  history=identity.get('history',{}).get(start.start_receipt)
  q=_quote_restore(start.quote_json)
  if(not history or history.get('operation')!='music_start'or history.get('command')!=json.loads(start.command_json)or
     history.get('response')!=[p.hex()for p in q['packets']]):raise LocalGainError('actual durable original music_start receipt required')
  if monotonic_ms<start.started_monotonic_ms:raise LocalGainError('candidate monotonic clock reversed')
  expected=music.quote_complete(context,identity['activities']['music'],q,now_ms//1000,
    (monotonic_ms-start.started_monotonic_ms)/1000)
  if expected!=completion_quote:raise LocalGainError('original completed score quote differs')
  if self._completed is not None:
   if self._completed.completion_receipt!=completion_receipt:raise LocalGainError('completion receipt changed')
   return self._completed # First completion time stays frozen across IO retry.
  self._completed=_Completed(_SEAL,self,start,now_ms,completion_receipt)
  return self._completed
 def acknowledge(self,proof):
  if self._completed is not proof:raise LocalGainError('foreign candidate completion acknowledgement')
  self.cancel()

def initial_state(actor):
 return dict(version=1,policy_id=POLICY,actor=_actor(actor),last_wall_ms=0,leases={},completed={})

EVENT_KEYS=frozenset(('actor','source_actor','song_id','strengthening_identity_id','strengthening_talent_id',
 'strengthening_level','buff_id','group_id','effect_level','instance_id','start_receipt','completion_receipt',
 'completed_at_ms','duration_ms','expires_at_ms','effect_source_sha256','core_at_start_sha256','issued'))

def validate_state(value,*,actor):
 actor=_actor(actor)
 if value=={}:return initial_state(actor)
 if(type(value)is not dict or set(value)!=set(initial_state(actor))or value['version']!=1 or
    type(value['version'])is not int or value['policy_id']!=POLICY or type(value['actor'])is not int or value['actor']!=actor):raise LocalGainError('local music role state shape')
 _int(value['last_wall_ms'])
 if type(value['leases'])is not dict or type(value['completed'])is not dict or len(value['completed'])>MAX_COMPLETIONS:raise LocalGainError('local music lease/receipt bounds')
 definitions=effects.catalog()['buffs'];stamp=effects.source_sha();completion_receipts=set()
 for key,event in value['completed'].items():
  _token(key)
  if type(event)is not dict or set(event)!=EVENT_KEYS:raise LocalGainError('local music completion record fields')
  sid=event['song_id']
  if type(sid)is not int or sid not in SONGS:raise LocalGainError('local music receipt song')
  cfg=SONGS[sid];level=_int(event['strengthening_level'],0,len(cfg['ids']));bid=cfg['ids'][level];row=definitions[str(bid)]
  for field_name in('actor','source_actor'):
   if type(event[field_name])is not int or event[field_name]!=actor:raise LocalGainError('foreign role music completion')
  if(event['buff_id']!=bid or event['group_id']!=cfg['group']or event['effect_level']!=row['level']or
     event['strengthening_identity_id']!=cfg['identity']or event['strengthening_talent_id']!=cfg['talent']):raise LocalGainError('local music frozen talent/Buff mapping mismatch')
  for field_name in('buff_id','group_id','effect_level','strengthening_identity_id','strengthening_talent_id'):_int(event[field_name],1,2**31)
  _int(event['instance_id'],1,2**32);_int(event['completed_at_ms']);_int(event['expires_at_ms'])
  if event['completed_at_ms']>value['last_wall_ms']:raise LocalGainError('local music completion exceeds saved wall clock')
  if(type(event['duration_ms'])is not int or event['duration_ms']not in DURATIONS or
     event['expires_at_ms']!=event['completed_at_ms']+event['duration_ms']):raise LocalGainError('explicit local duration/deadline mismatch')
  if event['start_receipt']!=key:raise LocalGainError('local music completion key changed')
  _token(event['completion_receipt'])
  if event['completion_receipt']in completion_receipts:raise LocalGainError('duplicate local music completion receipt')
  completion_receipts.add(event['completion_receipt'])
  if type(event['issued'])is not bool or event['effect_source_sha256']!=stamp or type(event['core_at_start_sha256'])is not str or HEX.fullmatch(event['core_at_start_sha256'])is None:raise LocalGainError('local music source/issue provenance')
 active_instances=set()
 for group,key in value['leases'].items():
  if type(group)is not str or group not in('340016','340022','340023')or key not in value['completed']:raise LocalGainError('orphan local music lease')
  event=value['completed'][key]
  if str(event['group_id'])!=group or not event['issued']or event['instance_id']in active_instances:raise LocalGainError('local music lease group/instance collision')
  active_instances.add(event['instance_id'])
 if '340022'in value['leases']and'340023'in value['leases']:raise LocalGainError('water/battle music mutual exclusion')
 return copy.deepcopy(value)

def advance(value,*,actor,now_ms):
 """Absolute wall deadlines; login/resume never changes an existing expiry."""
 _int(now_ms);state=validate_state(value,actor=actor);out=copy.deepcopy(state);removed=[]
 reversed_clock=now_ms<state['last_wall_ms']
 for group,key in list(out['leases'].items()):
  event=out['completed'][key]
  if reversed_clock or event['expires_at_ms']<=now_ms:
   removed.append(copy.deepcopy(event));del out['leases'][group]
 if removed:out['last_wall_ms']=max(state['last_wall_ms'],now_ms)
 return dict(expected_state=copy.deepcopy(value),state_after=out,removed_leases=removed,
   clock_reversed=reversed_clock,official_ttl_recovered=False,candidate_only=True,packets=[],grants=[],power_delta={})

def _proof(proof):
 if type(proof)is not _Completed or proof.seal is not _SEAL or type(proof.started)is not _Started or proof.started.seal is not _SEAL:raise LocalGainError('sealed server completion proof required; client notices are not proof')
 return proof.started

def quote_gain(value,proof,*,duration_ms,now_ms,instance_id):
 """Pure store-shaped quote, never activated or persisted by this module.

    Required duration has NO default. instance_id comes from the trusted host
    allocator. A receipt is permanently consumed even if its deadline passed
    before first commit; retry cannot rebase it onto a fresh time or duration.
    """
 if type(duration_ms)is not int or duration_ms not in DURATIONS:raise LocalGainError('explicit600000/1800000ms local duration required')
 _int(now_ms);_int(instance_id,1,2**32);start=_proof(proof)
 advanced=advance(value,actor=start.actor,now_ms=now_ms);state=advanced['state_after']
 if advanced['clock_reversed']:raise LocalGainError('local music wall clock reversed')
 token=start.start_receipt
 if token in state['completed']:
  return dict(advanced,replayed=True,added_leases=[],policy_id=POLICY,reason='completed_receipt_never_renews_or_resurrects')
 if any(event['completion_receipt']==proof.completion_receipt for event in state['completed'].values()):raise LocalGainError('local music completion receipt collides with another start')
 if proof.producer._completed is not proof or proof.producer._active is not start:raise LocalGainError('candidate session canceled or proof not current')
 if now_ms<proof.completed_at_ms:raise LocalGainError('completion time is in the future')
 if len(state['completed'])>=MAX_COMPLETIONS:raise LocalGainError('local music completion ledger full; no receipt eviction')
 if effects.source_sha()!=start.effect_sha:raise LocalGainError('original Buff source changed after performance')
 cfg=SONGS[start.song_id];expires=proof.completed_at_ms+duration_ms;_int(expires)
 related={cfg['group']}
 if cfg['group']in(340022,340023):related.update((340022,340023))
 superseded=any(event['group_id']in related and event['completed_at_ms']>=proof.completed_at_ms for event in state['completed'].values())
 issue=expires>now_ms and not superseded
 event=dict(actor=start.actor,source_actor=start.actor,song_id=start.song_id,
  strengthening_identity_id=cfg['identity'],strengthening_talent_id=cfg['talent'],strengthening_level=start.strengthening_level,
  buff_id=start.buff_id,group_id=cfg['group'],effect_level=start.strengthening_level+1,
  instance_id=instance_id,start_receipt=token,completion_receipt=proof.completion_receipt,
  completed_at_ms=proof.completed_at_ms,duration_ms=duration_ms,expires_at_ms=expires,
  effect_source_sha256=start.effect_sha,core_at_start_sha256=hashlib.sha256(start.core_json.encode()).hexdigest(),issued=issue)
 removed=list(advanced['removed_leases']);added=[]
 if issue:
  for group,key in list(state['leases'].items()):
   if int(group)in related:removed.append(copy.deepcopy(state['completed'][key]));del state['leases'][group]
  if instance_id in{state['completed'][key]['instance_id']for key in state['leases'].values()}:raise LocalGainError('host Buff instance collides with another active music lease')
  state['leases'][str(cfg['group'])]=token;added=[copy.deepcopy(event)]
 state['completed'][token]=event;state['last_wall_ms']=now_ms;validate_state(state,actor=start.actor)
 return dict(expected_state=copy.deepcopy(value),state_after=state,removed_leases=removed,added_leases=added,
  replayed=False,policy_id=POLICY,official_ttl_recovered=False,candidate_only=True,packets=[],grants=[],power_delta={},
  reason='local_flat_gain_candidate'if issue else('older_completion_suppressed'if superseded else'completion_already_expired'))

def for_scene(value,*,actor,scene,now_ms):
 """Resume the saved role lease with remaining time, never a new duration."""
 plan=advance(value,actor=actor,now_ms=now_ms);state=plan['state_after'];leases=[];remaining={}
 for key in state['leases'].values():
  event=state['completed'][key]
  leases.append(dict(buff_id=event['buff_id'],source_actor=actor,instance_id=event['instance_id'],
   expires_at_ms=event['expires_at_ms'],actor=actor,scene=scene))
  remaining[key]=event['expires_at_ms']-now_ms
 source_plan=effects.sources(leases,actor=actor,scene=scene,now_ms=now_ms)
 return dict(plan,presentation_leases=leases,remaining_ms=remaining,sources=source_plan['sources'],policy_id=POLICY)
