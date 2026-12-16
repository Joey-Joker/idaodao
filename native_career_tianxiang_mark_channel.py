"""Exact duplicate XiangyiHen channel requests:original3 native phases ownDPS.
Only actual sealed paid Cast+complete native schedule+positive Phase Store
receipt can consume its pure LOCAL periodic restatement. No extra damage.
"""
from dataclasses import dataclass,replace
from native_career_mechanic_state import NAMESPACE,profile_fingerprint
from native_career_target_registry import bind
import native_career_sequence as seq

ROOT=12114001;STAGES=(12114101,12114201,12114301);ATTR='_career_tianxiang_mark_channel';HITS='_career_tianxiang_mark_hits';KEY='career_tianxiang_mark_phase_source';_SEAL=object()
POLICY='original complete3positive native mark phases uniqueDPS;claim duplicate pureLOCALchannel only'
@dataclass(frozen=True)
class CastSource:
 seal:object;entry:object;owner:object;scope:tuple;profile:str;session:object;flow:int;generation:int
 cast:object;cast_hash:str;sequence:object;sequence_hash:str;meaning:str;rows:tuple;token:object;until:float;signature:str
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class HitSource:
 seal:object;key:str;cast:object;phase:object;primary:dict;signature:str
 def __deepcopy__(self,memo):return self

def _stamp(c):return seq._sha((id(c.entry),id(c.owner),c.scope,c.profile,c.session,c.flow,c.generation,id(c.cast),c.cast_hash,id(c.sequence),c.sequence_hash,c.meaning,c.rows,id(c.token),c.until,POLICY))
def _hit_stamp(c):return seq._sha((c.key,id(c.cast),id(c.phase),c.primary))
def _schedule(e,plan):
 from native_career_phase_sources import catalog
 stages=plan.get('stages',())
 if tuple(s['skill']for s in stages)!=STAGES:raise ValueError('Complete original mark3stage required')
 if any(catalog(e,s['row'])[1]!=(s['skill'],)for s in stages):raise ValueError('Original mark3positive sources changed')
 return seq._sha(seq._meaning(plan)),tuple((s['skill'],seq._row_stamp(e,ROOT,s['skill'],s))for s in stages)
def record_cast(prepared,proposal):
 from native_career_cast_bridge import Commit,_SEAL as CAST_SEAL,_payload
 if type(prepared)is not Commit or prepared.seal is not CAST_SEAL:raise ValueError('Actual sealed mark Cast required')
 e=prepared.cast.controller;o=prepared.cast.owner
 if e.profile.get('id')!=7 or e.profile.get('_description_semantics_enabled')is not True or proposal.get('spell')!=ROOT:return
 setattr(e,ATTR,None);setattr(e,HITS,{})
 try:
  s=seq._get(proposal);meaning,rows=_schedule(e,proposal)
  if(type(s)is not seq.Sequence or s.seal is not seq._SEAL or s.controller is not e or seq._payload(s)!=s.payload_sha256
   or s.token not in getattr(e,'_career_sequence_receipts',{})or prepared.action.token not in getattr(e,'_career_action_installed',{})
   or o.store.state is not prepared.store or prepared.cast.payload_sha256!=_payload(prepared.cast)):raise ValueError('Actual mark Cast Store and native schedule receipt required')
  ch=prepared.action.state[NAMESPACE]['7']['statuses']['channel']
  if ch['root']!=ROOT or ch['receipt']!=f'{ROOT}:{proposal["flow"]}:{proposal["generation"]}':raise ValueError('Actual mark channel identity changed')
  c=CastSource(_SEAL,e,o,tuple(proposal['scope']),profile_fingerprint(e.profile),getattr(o.c,'session_nonce',None),proposal['flow'],proposal['generation'],prepared.cast,prepared.cast.payload_sha256,s,s.payload_sha256,meaning,rows,prepared.action.token,ch['end_at'],'')
  setattr(e,ATTR,replace(c,signature=_stamp(c)))
 except(ValueError,KeyError,TypeError)as error:o.emit('career_mark_channel_source_unavailable',error=str(error),executed=False)

def _cast(e,facts):
 c=getattr(e,ATTR,None)
 if(type(c)is not CastSource or c.seal is not _SEAL or c.entry is not e or c.signature!=_stamp(c)
  or c.profile!=profile_fingerprint(e.profile)or e.scope!=c.scope or tuple(facts['scope'])!=c.scope or e.generation!=c.generation
  or c.owner.c.profile is not e.profile or c.owner.c.active[0].entry_skills is not e or getattr(c.owner.c,'session_nonce',None)!=c.session
  or e.clock()>c.until or c.token not in getattr(e,'_career_action_installed',{})or c.sequence.token not in getattr(e,'_career_sequence_receipts',{})):raise ValueError('Actual mark channel source lifetime changed')
 from native_career_cast_bridge import _payload
 if c.cast.payload_sha256!=c.cast_hash or _payload(c.cast)!=c.cast_hash or seq._payload(c.sequence)!=c.sequence_hash:raise ValueError('Sealed original mark source changed')
 if not e.pending or seq._get(e.pending['plan'])is not c.sequence or _schedule(e,e.pending['plan'])!=(c.meaning,c.rows):raise ValueError('Original still-owned mark schedule changed')
 cast=c.owner.casts.get((ROOT,c.flow))
 if not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=c.generation:raise ValueError('Actual mark paid lifetime changed')
 bind(c.owner,e,facts);return c

def capture(p,primary):
 if p is None or p.controller.profile.get('id')!=7 or p.issued['root']!=ROOT or not primary or primary.get('damage',0)<=0:return
 from native_career_phase_bridge import Phase,_SEAL as PHASE_SEAL
 if type(p)is not Phase or p.seal is not PHASE_SEAL:raise ValueError('Actual original mark Phase required')
 e=p.controller;c=_cast(e,p.facts)
 if(primary.get('caster')!=e.actor or primary.get('target')!=p.facts['target']or p.issued['skill']not in STAGES):raise ValueError('Actual mark primary identity changed')
 key='mark-hit:'+seq._sha((id(c),id(p),p.issued['ordinal'],primary));h=HitSource(_SEAL,key,c,p,dict(primary),'');h=replace(h,signature=_hit_stamp(h))
 rows=getattr(e,HITS);rows[key]=(h,None)
 while len(rows)>128:rows.pop(next(iter(rows)))
 p.builder.state.setdefault('status',{}).setdefault(KEY,{})[str(p.facts['target'])]=key

def installed(commit):
 if commit is None or commit.phase.controller.profile.get('id')!=7 or commit.phase.issued['root']!=ROOT:return
 from native_career_phase_bridge import Commit,_SEAL as PHASE_SEAL
 from native_career_action_owner import _fingerprint
 if type(commit)is not Commit or commit.seal is not PHASE_SEAL:raise ValueError('Actual installed mark Phase required')
 p=commit.phase;e=p.controller;a=commit.action;rows=getattr(e,HITS,{})
 if a.token not in getattr(e,'_career_action_installed',{})or p.owner.store.state is not commit.store or a.payload_sha256!=_fingerprint(a):raise ValueError('Actual sameStore mark ActionOwner required')
 for key in a.state.get('status',{}).get(KEY,{}).values():
  pair=rows.get(key)
  if pair is None or pair[0].phase is not p:continue
  h=pair[0]
  if h.signature!=_hit_stamp(h):raise ValueError('Actual mark hit receipt changed')
  target=h.primary['target']
  if p.facts['private']:
   hp=a.store_patch_base.travel.get('instance',{}).get('hp',{}).get(str(target))
   if tuple(hp or())!=tuple(h.primary['new_hp']):raise ValueError('Actual mark primary HP absent in sameStore')
  else:
   node=(a.after_world_state or{}).get('mobs',{}).get(target)
   if not node or node['generation']!=p.facts['target_generation']or node['hp'][0]>h.primary['new_hp'][0]:raise ValueError('Actual mark primary World Store absent')
  rows[key]=(h,a.token)

def claim(e,action,facts):
 if(e.profile.get('id')!=7 or e.profile.get('_description_semantics_enabled')is not True or action.get('source_root')!=ROOT
  or action.get('kind')!='periodic_area_damage'or action.get('coefficient_from_root')!=ROOT or action.get('additional_hits')!=1
  or action.get('trigger_recursive')is not False or action.get('trigger_root')!=0 or action.get('replace_existing_periodic_schedule')is not True
  or action.get('require_trusted_registry')is not True or facts.get('root')!=0 or facts.get('phase')!='tick'):return False
 try:
  c=_cast(e,facts);ch=e.state[NAMESPACE]['7']['statuses']['channel']
  if ch['root']!=ROOT or ch['receipt']!=f'{ROOT}:{c.flow}:{c.generation}'or ch['end_at']!=c.until or not ch['next_tick']<=facts['now']<=ch['end_at']:return False
  for h,token in getattr(e,HITS,{}).values():
   if(h.cast is c and h.signature==_hit_stamp(h)and token in getattr(e,'_career_action_installed',{})):return True
 except(ValueError,KeyError,TypeError):return False
 return False
