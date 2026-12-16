"""Exact duplicate TX spin Tick schedule claims;native stages own all damage.

Original root121080 has seven native stages,six positive leaves. The pure
LOCAL3second channel's generic periodic request must not create more damage.
Only an actual paid sealed complete Cast schedule plus committed typed real
ground umbrella anchor can claim it. No quote/Store/RNG/HP/timer/child grant.
"""
from dataclasses import dataclass,replace
from native_career_mechanic_state import NAMESPACE,profile_fingerprint
import native_career_sequence as sequence

ROOT=12108001;STAGES=(12108101,12108201,12108301,12108401,12108501,12108601,12108701)
POSITIVE=(12108101,12108201,12108401,12108501,12108601,12108701)
ATTR='_career_umbrella_channel';POLICY='original complete7stage6positive spin is unique damage owner;claim duplicate LOCAL channel ticks only'
_SEAL=object()
@dataclass(frozen=True)
class Source:
 seal:object;owner:object;entry:object;scope:tuple;profile:str;session:object;flow:int;generation:int
 cast:object;cast_payload:str;action_token:object;seq:object;seq_payload:str;meaning:str;rows:tuple;until:float;signature:str
 def __deepcopy__(self,memo):return self

def _signature(p):return sequence._sha(dict(owner=id(p.owner),entry=id(p.entry),scope=p.scope,profile=p.profile,session=p.session,
 flow=p.flow,generation=p.generation,cast=id(p.cast),cast_payload=p.cast_payload,action=id(p.action_token),seq=id(p.seq),
 seq_payload=p.seq_payload,meaning=p.meaning,rows=p.rows,until=p.until,policy=POLICY))
def _schedule(e,plan):
 stages=plan.get('stages',())
 if tuple(s['skill']for s in stages)!=STAGES:raise ValueError('Complete original umbrella seven-stage schedule required')
 from native_career_phase_sources import catalog
 positive=[]
 for st in stages:
  if st['skill']not in e.row(ROOT)['subSkills']['values']:raise ValueError('Original spin parent-child closure changed')
  _,leaves,_=catalog(e,st['row'])
  if leaves:
   if tuple(leaves)!=(st['skill'],):raise ValueError('Original umbrella phase positive source changed')
   positive.append(st['skill'])
 if tuple(positive)!=POSITIVE:raise ValueError('Original umbrella six positive native sources required')
 return sequence._sha(sequence._meaning(plan)),tuple((s['skill'],sequence._row_stamp(e,ROOT,s['skill'],s))for s in stages)

def _source(prepared,proposal):
 from native_career_cast_bridge import _payload as cast_payload
 e=prepared.cast.controller;owner=prepared.cast.owner;seq=sequence._get(proposal)
 if(type(seq)is not sequence.Sequence or seq.seal is not sequence._SEAL or seq.controller is not e
  or seq.token not in getattr(e,'_career_sequence_receipts',{})or sequence._payload(seq)!=seq.payload_sha256
  or prepared.action.token not in getattr(e,'_career_action_installed',{})or owner.store.state is not prepared.store
  or cast_payload(prepared.cast)!=prepared.cast.payload_sha256):raise ValueError('Actual paid umbrella original Cast Store/sequence receipt missing')
 meaning,rows=_schedule(e,proposal);statuses=prepared.action.state.get(NAMESPACE,{}).get('7',{}).get('statuses',{});ch=statuses.get('channel')
 if not ch or ch['root']!=ROOT or ch['receipt']!=f'{ROOT}:{proposal["flow"]}:{proposal["generation"]}':raise ValueError('Actual own spin channel Cast state required')
 p=Source(_SEAL,owner,e,tuple(proposal['scope']),profile_fingerprint(e.profile),getattr(owner.c,'session_nonce',None),proposal['flow'],proposal['generation'],
  prepared.cast,prepared.cast.payload_sha256,prepared.action.token,seq,seq.payload_sha256,meaning,rows,ch['end_at'],'')
 return replace(p,signature=_signature(p))

def record_cast(prepared,proposal):
 from native_career_cast_bridge import Commit,_SEAL as CAST_SEAL
 if type(prepared)is not Commit or prepared.seal is not CAST_SEAL:raise ValueError('Actual sealed umbrella Cast commit required')
 from native_career_umbrella_source import enabled
 e=prepared.cast.controller
 if not enabled(e)or proposal.get('spell')!=ROOT:return False
 # This duplicate-claim receipt adds no gameplay authority. A future changed
 # source cannot throw after a successful original Cast Store;it stays
 # explicitly unsupported and retains the generic deferred request.
 try:p=_source(prepared,proposal)
 except(ValueError,KeyError,TypeError)as error:
  setattr(e,ATTR,None);prepared.cast.owner.emit('career_umbrella_channel_source_unavailable',error=str(error),executed=False);return False
 setattr(e,ATTR,p);return True

def validate(e,facts):
 p=getattr(e,ATTR,None)
 if(type(p)is not Source or p.seal is not _SEAL or p.entry is not e or p.signature!=_signature(p)
  or p.profile!=profile_fingerprint(e.profile)or p.scope!=e.scope or p.scope!=tuple(facts['scope'])or e.generation!=p.generation
  or getattr(p.owner.c,'session_nonce',None)!=p.session or not e.clock()<=p.until
  or p.owner.c.active[0].entry_skills is not e or p.owner.c.profile is not e.profile or p.action_token not in getattr(e,'_career_action_installed',{})
  or p.seq.token not in getattr(e,'_career_sequence_receipts',{})or sequence._payload(p.seq)!=p.seq_payload):raise ValueError('Actual original spin schedule scope/profile/lifetime revoked')
 from native_career_cast_bridge import _payload as cast_payload
 if cast_payload(p.cast)!=p.cast_payload:raise ValueError('Actual sealed spin Cast source changed')
 current=e.pending
 if not current or sequence._get(current['plan'])is not p.seq:raise ValueError('Actual still-owned spin schedule required')
 if _schedule(e,current['plan'])!=(p.meaning,p.rows):raise ValueError('Actual spin schedule/row source changed')
 cast=p.owner.casts.get((ROOT,p.flow))
 if not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=p.generation:raise ValueError('Actual paid spin cast lifetime changed')
 from native_career_target_registry import bind
 bind(p.owner,e,facts)
 from native_career_umbrella_source import _service,_valid,KEY
 token=(e.state or{}).get('status',{}).get(KEY,{}).get(f'spin:{p.flow}:{p.generation}')
 pair=_service(e).committed.get(token)
 if not pair:raise ValueError('Actual committed native-ground umbrella anchor required')
 anchor=_valid(pair[0],e,p.owner)
 if(anchor.root,anchor.flow,anchor.generation)!=(ROOT,p.flow,p.generation):raise ValueError('Actual original spin anchor parent identity changed')
 return p,anchor

def claim(e,action,facts):
 if action.get('source_root')==12114001:
  from native_career_tianxiang_mark_channel import claim as mark_claim
  return mark_claim(e,action,facts)
 if(action.get('kind')!='periodic_area_damage'or action.get('source_root')!=ROOT
  or e.profile.get('id')!=7 or e.profile.get('_description_semantics_enabled')is not True):return False
 if(action.get('coefficient_from_root')!=ROOT or action.get('additional_hits')!=1 or action.get('trigger_recursive')is not False
  or action.get('replace_existing_periodic_schedule')is not True or action.get('require_trusted_registry')is not True
  or action.get('trigger_root')!=0 or facts.get('root')!=0 or facts.get('phase')!='tick'
  or facts.get('flow')!=0 or facts.get('ordinal')!=0 or ROOT not in e.profile.get('skills',())):return False
 try:
  p,anchor=validate(e,facts)
  ch=(e.state or{}).get(NAMESPACE,{}).get('7',{}).get('statuses',{}).get('channel')
  if(not ch or ch['root']!=ROOT or ch['receipt']!=f'{ROOT}:{p.flow}:{p.generation}'or ch['end_at']!=p.until
   or not ch['next_tick']<=facts['now']<=ch['end_at']):return False
 except(ValueError,KeyError,TypeError):return False
 return True
