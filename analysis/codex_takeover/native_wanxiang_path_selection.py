"""Actual prepared four-ground-point Zong/Dash swept hostile selection.

Original width is missing. Existing500cm area baseline is used as total
width (250cm half-width),explicitly LOCAL. No actor arrival is inferred.
"""
import math

ROOTS=(11160301,11163501)
POLICY='LOCAL actual grounded Wanxiang path sweep;width500cm from existing area baseline;no native collision/arrival claim'

def select_targets(owner,e,packet,context,data):
 phase,row,registry,cast,origin=data
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=13
    or phase['root']not in ROOTS or phase['skill']!=phase['root']):return None
 from native_wanxiang_original_attack_knacks import stationary_phase
 if stationary_phase(e,phase,packet):return None
 from native_career_motion_bridge import Bridge,Prepared,validate
 bridge=getattr(e,'_career_motion_bridge',None)
 if type(bridge)is not Bridge or bridge.owner is not owner:return None
 found=[v['prepared']for v in bridge.rows.values()if v.get('prepared')is not None and v['prepared'].phase is phase and v['prepared'].raw==packet]
 if not found:return None
 if len(found)!=1 or type(found[0])is not Prepared:raise ValueError('One real prepared Wanxiang path required')
 p=found[0];validate(p);job=p.proposal.job
 if job.authority.root!=phase['root']or job.authority.controller is not e or job.authority.owner is not owner:raise ValueError('Actual source path actor/root mismatch')
 start=(*job.begin['physical_position'],job.begin['position'][3]);end=p.proposal.path[-1]
 answer=bridge.service.answers.get(job.ticket)
 if type(answer)is not dict:raise ValueError('Original prepared path physical-ground evidence unavailable')
 points={q.get('key'):q for q in answer['points']};last=points[job.points[-1]['key']]
 end=(end[0],end[1],last['physical_z'],end[3])
 dx=end[0]-start[0];dy=end[1]-start[1];length=math.hypot(dx,dy)
 expected=1800 if phase['root']==11160301 else 1700 if 11413200 in e.profile.get('_knack_deco_groups',())else 1500
 if not abs(length-expected)<=2 or start[3]!=end[3]:raise ValueError('Exact source-bound18m/15m/17m original ground path required')
 from native_career_target_registry import within
 half=250;maximum=row['selection'].get('distanceMax')or row['selection'].get('range')or length+half
 targets=[];excluded=[]
 for t in within(registry,start,min(maximum,length+half)):
  q=t.physical;u=max(0,min(1,((q[0]-start[0])*dx+(q[1]-start[1])*dy)/(length*length)))
  closest=(start[0]+dx*u,start[1]+dy*u,start[2]+(end[2]-start[2])*u)
  if not registry.private and cast['generation_map'].get(t.actor)!=t.generation:excluded.append((t.actor,'not_in_accepted_generation_lock'))
  elif q[3]!=start[3]or math.dist(q[:3],closest)>half:excluded.append((t.actor,'outside_actual_ground_path_LOCAL_halfwidth250'))
  else:targets.append(t)
 if phase['root']==11160301 and targets:
  chosen=context.get('target')
  targets=[next((t for t in targets if t.actor==chosen),min(targets,key=lambda t:math.dist(t.physical[:3],start[:3])))]
 from native_career_description_selection import _result
 return _result(owner,e,packet,context,data,targets,start,
  dict(shape='LOCAL_actual_ground_path_capsule',start=start,end=end,width_cm=500,path_length_cm=length,
   source_motion_payload=p.proposal.payload_sha256,source_ground_job=job.signature,original_scalar_max=maximum,
   official_collision_recovered=False,native_arrival_verified=False),excluded,policy=POLICY)
