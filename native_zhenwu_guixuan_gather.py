"""Actual Qisha Guixuan hits gather to their own logical energy center.

The existing target-motion owner supplies terrain, one Store and NPC Move.
This is a described logical volume;no projectile/entity or arrival is claimed.
"""
from dataclasses import dataclass
from collections import OrderedDict
import hashlib,copy
from native_career_mechanic_state import profile_fingerprint

_SEAL=object();ATTR='_guixuan_actual_gather_caps'
POLICY='LOCAL current Guixuan Qisha gather to source-owned energy center v1'
@dataclass(frozen=True)
class Gather:
 seal:object;phase:object;raw:bytes;target:object;center:tuple;profile:str;key:str;area:object=None

def ground_group(scope,flow,generation,ordinal):
 return hashlib.sha256(repr((scope,18112101,flow,generation,ordinal)).encode()).hexdigest()[:16]

def before_next_wave(e,pending,now):
 """Keep a late committed gather ahead of the next energy contact."""
 from native_career_target_motion_bridge import ATTR as MOTION_BRIDGES
 plan=pending['plan'];source=plan.get('_career_cast')
 if source is None:return ()
 bridge=getattr(e,MOTION_BRIDGES,{}).get(id(source.owner))
 if bridge is None:return ()
 key=(18112101,plan['flow'],e.generation)
 end_at=max((lease['end_at'] for lease in bridge.service.active.values()
             if (lease['root'],lease['flow'],lease['generation'])==key),default=None)
 if end_at is None:return ()
 if end_at>now:
  pending['next_at']=end_at
  return None
 # Normal skill polling is ahead of the NPC tick. Publish the completed pose
 # and its Stop before selecting targets for the next energy wave.
 return bridge.service.poll()

def prefetch_ground(terrain,area,tickets):
 """Start read-only ground queries while the authenticated target set is priced."""
 geometry=area.source_geometry
 if geometry.get('shape')!='LOCAL_Guixuan_logical_energy_round' or geometry.get('moving')is not True:return
 from native_career_target_motion import MAX_TARGETS,ground_points
 if not 2<=len(area.targets)<=MAX_TARGETS:return
 phase=area.phase;scope=area.context['scope'];center=geometry['center']
 group=ground_group(scope,phase['flow'],phase['generation'],phase['ordinal'])
 now=area.owner.clock()
 for target in area.targets:
  node=target.before
  if node.get('control_immune')is True or node.get('super_armor')is True or node.get('superarmor')is True or now<node.get('super_armor_until',0):continue
  origin=target.physical;delta=(center[0]-origin[0],center[1]-origin[1])
  points=ground_points(origin,delta,group,target.actor)
  ticket=terrain.request(scope[2],scope[0],scope[1],points,round(target.wire[2]),gather_group=group)
  if ticket is not None:tickets.append(ticket)

def _paid_area(p,raw):
 from native_career_area_owner import select_targets,validate
 cast=p.owner.casts[p.issued['root'],p.issued['flow']]
 context=dict(p.facts,locked_selected_target=cast['entry_scope']['boss'])
 area=select_targets(p.owner,p.controller,raw,context)
 validate(area)
 return area


def capture(p,primary,*,area=None):
 e=p.controller
 if(e.profile['id']!=0 or p.issued['root']!=18112101 or p.issued['skill']!=18112201
    or 18112200 not in e.profile.get('_knack_deco_groups',())or not primary or not any(hit['hit'] for hit in primary['hits'])):return
 from native_career_phase_bridge import Phase,_SEAL as PHASE_SEAL
 if type(p)is not Phase or p.seal is not PHASE_SEAL:raise ValueError('Actual landed Guixuan Phase required')
 raw=[raw for raw,phase in e.issued.items()if phase is p.issued]
 if len(raw)!=1:raise ValueError('One original Guixuan DEFAULT required')
 if area is None:area=_paid_area(p,raw[0])
 else:
  from native_career_area_owner import TargetSet,_SEAL as AREA_SEAL
  if(type(area)is not TargetSet or area.seal is not AREA_SEAL or area.owner is not p.owner
     or area.controller is not e or area.phase is not p.issued or area.packet!=raw[0]):raise ValueError('Actual primary Guixuan area required')
 if(area.source_geometry.get('shape')!='LOCAL_Guixuan_logical_energy_round'or area.source_geometry.get('moving')is not True):raise ValueError('Actual moving Guixuan source volume required')
 targets=[t for t in area.targets if t.actor==p.facts.get('target')]
 if len(targets)!=1:raise ValueError('Actual landed target outside its own energy volume')
 key=hashlib.sha256(repr((p.scope,p.issued['flow'],p.issued['generation'],p.issued['ordinal'],targets[0].actor)).encode()).hexdigest()
 cap=Gather(_SEAL,p,raw[0],targets[0],tuple(area.source_geometry['center']),profile_fingerprint(e.profile),key,area)
 rows=getattr(e,ATTR,None)
 if rows is None:rows=OrderedDict();setattr(e,ATTR,rows)
 rows[key]=cap
 while len(rows)>128:rows.popitem(last=False)
 p.builder.actions.append(dict(kind='target_displacement_request',mode='pull_to_effect_center',target=targets[0].actor,
  source_root=18112101,_guixuan_gather_key=key,maximum_range_cm=10000,policy=POLICY))

def center(authority,action,*,areas=None):
 if action.get('mode')!='pull_to_effect_center':return None
 from native_career_target_motion import EffectAuthority,_SEAL as MOTION_SEAL,target_identity
 if type(authority)is not EffectAuthority or authority.seal is not MOTION_SEAL:raise ValueError('Sealed actual Guixuan effect motion required')
 e=authority.controller;cap=getattr(e,ATTR,{}).get(action.get('_guixuan_gather_key'));p=getattr(cap,'phase',None)
 if e.profile['id']!=0 or authority.root!=18112101:return None
 if(type(cap)is not Gather or cap.seal is not _SEAL or p.controller is not e or p.owner is not authority.owner
    or p.scope!=authority.scope or cap.profile!=profile_fingerprint(e.profile)or p.generation!=e.generation
    or e.authorize(cap.raw)is not p.issued or p.issued.get('done')or p.issued['kind']!='default'
    or authority.root!=18112101 or authority.flow!=p.issued['flow']or authority.generation!=p.issued['generation']
    or action.get('target')!=cap.target.actor or action not in authority.actions):raise ValueError('Original landed Guixuan gather source expired/changed')
 if areas is None:area=_paid_area(p,cap.raw)
 else:
  area=areas.get(id(cap.area))
  if area is None:
   from native_career_area_owner import validate
   validate(cap.area);area=cap.area;areas[id(area)]=area
 if tuple(area.source_geometry['center'])!=cap.center or not any(t.actor==cap.target.actor and t.generation==cap.target.generation and target_identity(t)is target_identity(cap.target)and t.before==cap.target.before for t in area.targets):raise ValueError('Actual Guixuan energy/target source changed')
 return cap.center
