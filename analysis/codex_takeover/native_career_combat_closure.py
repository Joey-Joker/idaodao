"""Exact ShenDao description hold consumer on the sealed Entry schedule.

LOCAL missing animation-rate policy modifies original server phase holds only;
The paid Canghai stance supplies the original timing authority.
"""
import copy,hashlib,json,math
from native_career_mechanic_state import profile_fingerprint

LANGZI=19107001;YINGJI=19170201;DUAN=19120001
MARKER='_current_shendao_description_hold'
POLICY='LOCAL current-description server hold schedule;native animation speed protocol unrecovered;originalGCD retained'

def _hash(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def _own(state):return (state or{}).get('career_semantics',{}).get('8',{})
def _number(value):
 if type(value)not in(int,float)or not math.isfinite(value)or not 0<=value<=60:raise ValueError('Bounded actual original stage hold required')
 return value

def _admit(e,plan,context):
 o=getattr(e,'_career_cast_owner',None);root=plan['spell'];flow=plan['flow'];scope=tuple(context['scope'])
 cast=None if o is None else o.casts.get((root,flow))
 if(o is None or o.c.active[0].entry_skills is not e or o.c.profile is not e.profile or o.mall.actor!=e.actor
  or not cast or cast.get('charged')is not False or cast['request']['spell_id']!=root
  or cast['request']['request_flow']!=flow or scope!=plan['scope']or scope[0]!=e.actor
  or plan['generation']!=e.generation+1 or root not in e.profile['skills']or context['powers'][0][0]<=0):
  raise ValueError('Actual current uncharged ShenDao hold Cast required')
 return o

def _selected(e,group):return group in e.profile.get('_knack_deco_groups',())

def _canghai_source(e,owner,state,scope):
 from native_shendao_fusion import paid_canghai
 fused=paid_canghai(e,owner,state,scope)
 if fused is not None:return fused
 own=_own(state);stance=own.get('statuses',{}).get('canghai')
 if(not stance or own.get('scope')!=list(scope)or not e.clock()<stance.get('until',0)
  or stance.get('until')!=stance.get('started',-1000)+15):raise ValueError('Actual current15s Canghai stance required')
 found=[]
 for(root,flow),cast in owner.casts.items():
  if(root!=19030001 or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)):continue
  generation=cast.get('entry_generation');binding=cast.get('entry_scope')or{}
  if tuple(binding.get(k)for k in('actor','map_id','scene','instance'))!=scope:continue
  meta=own.get('statuses',{}).get(f'cast:{root}:{flow}:{generation}')
  if not meta or meta.get('branch')not in('charge','early_activation'):continue
  # created is the real request arrival;the pure charge timer is quoted by
  # the same synchronous socket dispatch shortly afterwards. The250ms bound
  # is an explicit LOCAL ingestion tolerance,not a recovered server delay.
  expected=cast['created']+(1 if meta['branch']=='charge'else 0)
  if abs(expected-stance['started'])<=.25:found.append((flow,generation))
 if not found:raise ValueError('Original paid Canghai charge source required for schedule hold')
 # A real Wuqu second press just before the first charge deadline can match
 # both times inside the ingestion tolerance. Its later paid generation is
 # the explicit early-activation cause,not two simultaneously stacked stances.
 newest=max(generation for flow,generation in found);found=[v for v in found if v[1]==newest]
 if len(found)!=1:raise ValueError('One latest original paid Canghai activation required')
 return stance,found[0]

def adapt(e,plan,context,actions):
 """Sequence.prepare before seal;no live namespace/pool/CD/serial mutation."""
 root=plan['spell']
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==8 and root in(LANGZI,YINGJI)):return plan
 owner=_admit(e,plan,context);out=copy.deepcopy(plan);scope=tuple(context['scope'])
 
 hold_actions=[a for a in actions if a.get('kind')=='action_hold_adjustment']
 claimed=[];factors=[];origins=[]
 # These are the two exact current stance requests. LANGZI's pure candidate
 # currently repeats an identical declaration;coalesce rather than square .7.
 current=[a for a in hold_actions if a.get('source_root')==root and a.get('skill')==root
  and a.get('multiplier')==.7 and a.get('original_gcd_not_bypassed')is True]
 if current:
  # Activation can be settled by this very original Cast after its paid
  # charge expires,so inspect the candidate plus its genuine earlier fee.
  stance,source=_canghai_source(e,owner,out['state'],scope)
  if len({_hash(a)for a in current})!=1:raise ValueError('Conflicting original stance hold declarations')
  factors.append(.7);claimed.extend(_hash(a)for a in current)
  origins.append(dict(kind='own_canghai_stance',source_root=stance['source'],source_flow=source[0],source_generation=source[1],until=stance['until']))
 if not factors and not claimed:return out
 factor=math.prod(factors)
 for ordinal,stage in enumerate(out['stages'],1):
  before=_number(stage['hold']);after=before*factor
  if MARKER in stage:raise ValueError('Description hold projection must be applied only once before seal')
  stage['hold']=after
  stage[MARKER]=dict(root=root,flow=plan['flow'],generation=plan['generation'],scope=list(scope),
   profile=profile_fingerprint(e.profile),ordinal=ordinal,before=before,after=after,multiplier=factor,
   policy=POLICY,origins=copy.deepcopy(origins),claimed_action_hashes=list(claimed),
   original_delay_ms=stage['delay'],original_gcd_changed=False,native_animation_rate_verified=False)
 return out

def route(e,proposal,actions,*,context=None):
 """Filter only exact actions already owned by the actual sealed projection."""
 if context is not None:actions=whole_cast_guard(e,proposal,context,actions)
 from native_career_sequence import validate,_get
 seq=_get(proposal)
 if seq is None:return actions
 validate(e,proposal)
 stages=proposal['stages'];markers=[s.get(MARKER)for s in stages if s.get(MARKER)is not None]
 if not markers:return actions
 if len(markers)!=len(stages):raise ValueError('Incomplete actual description hold schedule')
 claimed=set()
 for n,(stage,meta)in enumerate(zip(stages,markers),1):
  if(meta.get('policy')!=POLICY or meta.get('profile')!=profile_fingerprint(e.profile)
   or meta.get('root')!=proposal['spell']or meta.get('flow')!=proposal['flow']or meta.get('generation')!=proposal['generation']
   or meta.get('scope')!=list(proposal['scope'])or meta.get('ordinal')!=n
   or _number(stage['hold'])!=meta['after']or stage['delay']!=meta['original_delay_ms']
   or meta['after']!=meta['before']*meta['multiplier']or meta['original_gcd_changed']is not False):
   raise ValueError('Sealed actual hold projection changed before Store')
  claimed.update(meta['claimed_action_hashes'])
 return [a for a in actions if not(a.get('kind')=='action_hold_adjustment'and _hash(a)in claimed)]

def whole_cast_guard(e,proposal,context,actions):
 """Apply whole-cast guards from the accepted schedule."""
 from native_xueyi_description_source import whole_cast_guard as xueyi_whole_guard
 xueyi=xueyi_whole_guard(e,proposal,context,actions)
 if xueyi is not None:return xueyi
 from native_yihua_description_source import whole_cast_guard as yihua_whole_guard
 yihua=yihua_whole_guard(e,proposal,context,actions)
 if yihua is not None:return yihua
 return actions
