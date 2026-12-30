"""Current Jianghu second-form utility contact,without invented HP damage.

Original four prefixes have no HP coefficients. Reuse the existing LOCAL
control-style guaranteed utility contact at actual selected enemy/front500cm;
the pure current contract owns its existing50 Dingli and status amounts.
No original attack roll,native spray radius or recovered callback is claimed.
"""
import math
from native_career_mechanic_state import profile_fingerprint

def contact(p,primary):
 e=p.controller;phase=p.issued
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=3
    or phase['root']!=13112001 or phase['kind']!='default'or phase['skill']!=13112001
    or primary and primary.get('damage',0)>0):return False
 from native_career_phase_bridge import Phase,_SEAL
 if type(p)is not Phase or p.seal is not _SEAL or e.generation!=phase['generation']:raise ValueError('Actual Jianghu utility DEFAULT required')
 rows=[raw for raw,current in e.issued.items()if current is phase and e.authorize(raw)is phase]
 if len(rows)!=1 or phase.get('done'):raise ValueError('One current original Jianghu DEFAULT required')
 root=13112001;key=f'cast:{root}:{phase["flow"]}:{phase["generation"]}'
 status=p.builder.state.get('career_semantics',{}).get('3',{}).get('statuses',{}).get(key)
 if not status or status.get('branch')!='spray'or e.clock()>=status['until']:return False
 cast=p.owner.casts.get((root,phase['flow']))
 if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
    or cast.get('entry_generation')!=phase['generation']or p.profile_sha256!=profile_fingerprint(e.profile)):
  raise ValueError('Actual paid Jianghu second-input source required')
 actor=p.facts.get('target')
 if not actor:return False
 from native_career_target_registry import bind,selected
 registry=bind(p.owner,e,p.facts);t=selected(registry,actor);position=p.facts['position']
 if not registry.private and cast['generation_map'].get(actor)!=t.generation:return False
 direction=cast['request']['caster_direction'];dx=t.physical[0]-position[0];dy=t.physical[1]-position[1]
 return bool(t.physical[3]==position[3]and math.dist(position[:3],t.physical[:3])<=500
  and dx*math.cos(direction)+dy*math.sin(direction)>=-1e-9)
