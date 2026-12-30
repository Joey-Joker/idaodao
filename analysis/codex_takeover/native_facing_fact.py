"""Actor's original direction getter projected from the existing terrain sample.

No native call/read occurs here. The guarded bridge observes logical E0/E4
through the proved actor getter chain, preserving physical D8/DC separately.
The original getter vector is converted with ordinary world-XY atan2; no old
cast/camera angle, packed direction enum, or invented180 degree flip is used.
"""
import math,re
POLICY='original-owned-actor-direction-read-only'
BOUNDARY_ORIGIN='actual_owned_observation_at_action_boundary'


def project(context,sample):
    out=dict(context);fact=sample.get('native_facing')if type(sample)is dict else None
    if fact is None:return out
    scope=context.get('scope')
    if(type(scope)is not tuple or len(scope)!=4 or type(scope[0])is not int
       or type(scope[1])is not int or type(scope[2])is not str
       or re.fullmatch('[0-9a-f]{32}',scope[2])is None
       or(sample.get('actor'),sample.get('map_id'),sample.get('scene'))!=(str(scope[0]),scope[1],scope[2])):
        raise ValueError('Native actor direction sample identity mismatch')
    if type(fact)is not dict or fact.get('policy')!=POLICY:raise ValueError('Native actor direction provenance missing')
    if fact.get('known')is not True:return out
    if((fact.get('getter'),fact.get('component_getter')) not in ((0x1a91640,0x182d6f0),(0x15d8800,0x1689410),(0x165cc90,0x170e8d0),(0x165ce40,0x170ea80))
       or type(fact.get('direction_mode'))is not int or fact['direction_mode']not in(0,1,2)):
        raise ValueError('Native actor direction getter fields changed')
    values=[]
    for key in('vector','physical_vector','unit'):
        v=fact.get(key)
        if type(v)not in(tuple,list)or len(v)!=2 or any(type(x)not in(int,float)or not math.isfinite(x)for x in v):
            raise ValueError('Native actor direction finite vector required')
        values.append(tuple(v))
    vector,physical,unit=values;norm=math.hypot(*vector)
    if not .5<=norm<=1.5 or any(abs(unit[i]-vector[i]/norm)>1e-6 for i in range(2)):
        raise ValueError('Native actor direction normalization changed')
    out['original_native_facing']=unit
    out['original_native_facing_radians']=math.atan2(vector[1],vector[0])
    out['original_native_facing_origin']=POLICY
    return out


def sample_arguments(owner,controller,context):
    from native_career_action_read import get as action_read
    action=action_read(controller,context)
    if action is not None:
        if action.owner is not owner:raise ValueError('Native facing action belongs to another owner')
        if action.observation is None:return {}
        observation=action.observation.facts()
        if not observation['available']:return {}
        facts=observation['values']
        if 'original_native_facing_radians'not in facts:return {}
        return dict(defender_facing=facts['original_native_facing_radians'],facing_origin=BOUNDARY_ORIGIN)
    terrain=getattr(owner,'terrain',None)
    if terrain is None:return {}
    actor,mid,scene,_=context['scope'];sample=terrain.player_sample(scene,actor,mid)
    if sample is None:return {}
    physical=tuple(sample['physical_position'])+(sample['position'][3],)
    if physical!=tuple(context['position']):return {}
    facts=project(context,sample)
    if 'original_native_facing_radians'not in facts:return {}
    return dict(defender_facing=facts['original_native_facing_radians'],facing_origin='actual_current_owned_pose')
