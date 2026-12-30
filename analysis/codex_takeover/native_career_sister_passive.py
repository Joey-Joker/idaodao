"""Exact committed own-sister light100 numeric lease;no generic double buff."""
from dataclasses import replace
import copy,math

POLICY='LOCAL existing Xueyi light100 status20percent external/internal attack10s;owned sister numeric renderer'

def _lease(service,state):
 row=service.ledger(state);entity=row['entity'];ns=(state or{}).get('career_semantics',{}).get('11',{})
 if not entity or row['pending']:return None
 if tuple(ns.get('scope',()))!=service.scope:return None
 s=ns.get('statuses',{}).get('sister_attack10')
 if not s:return None
 if(s.get('actor')!=entity['actor']or type(s.get('until'))not in(int,float)or not math.isfinite(s['until'])
  or s.get('source')not in service.e.profile.get('skills',())or 11141017 not in service.e.profile.get('skills',())):
  raise ValueError('Exact owned original sister light100 lease required')
 if s['until']<=service.owner.clock():return None
 return s

def modify(service,combatant):
 lease=_lease(service,service.e.state)
 if lease is None:return combatant
 entity=service.ledger()['entity']
 if combatant.actor_id!=entity['actor']or combatant.kind!='npc'or combatant.enemy is not False:raise ValueError('Only current owned sister receives light100')
 stats=replace(combatant.stats,external_attack=tuple(v*1.2 for v in combatant.stats.external_attack),
  internal_attack=tuple(v*1.2 for v in combatant.stats.internal_attack))
 return replace(combatant,stats=stats,adapter_notes=(*combatant.adapter_notes,POLICY))

def filter_status_actions(owner,e,actions,state):
 """Common owner may call before primitive render;never multiply again."""
 service=getattr(owner.c,'sister_owner',None)
 if service is None:return list(actions),()
 from native_career_sister_owner import SisterOwner
 if type(service)is not SisterOwner or service.owner is not owner or service.e is not e:raise ValueError('Actual sister passive renderer binding required')
 service._live();lease=_lease(service,state)
 remaining=[];handled=[]
 for a in actions:
  if a.get('feature')=='passive.light100'and a.get('kind')=='status':
   if(not lease or a.get('target')!=service.ledger(state)['entity']['actor']or a.get('status')!='attack_multiplier'
    or a.get('value')!=1.2 or a.get('seconds')!=10 or a.get('source_actor')!=e.actor):raise ValueError('Exact source-owned sister passive status action required')
   handled.append(dict(a,kind='owned_sister_stat_lease',numeric_renderer='native_career_sister_passive.modify',
    duplicate_generic_status_suppressed=True,policy=POLICY))
  else:remaining.append(copy.deepcopy(a))
 return remaining,tuple(handled)
