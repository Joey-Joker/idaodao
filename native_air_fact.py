"""Project the existing guarded on-foot IsAir fields; never infer target Air.

The terrain owner supplies a fresh, actor/map/scene-qualified sample. Original
IsAir is flags bit18 OR actor163E OR actor3674. Unknown linked samples remain
unknown. No process reads, native calls or additional permissions occur here.
"""
import math,re

POLICY='original-owned-air-fields-read-only'


def project(context,sample):
    out=dict(context)
    fact=sample.get('native_air')if isinstance(sample,dict)else None
    if fact is None:return out
    scope=context.get('scope')
    if not isinstance(scope,tuple)or len(scope)!=4:raise ValueError('Owned Air scope required')
    actor,mid,scene,_=scope
    if (type(actor)is not int or type(mid)is not int or type(scene)is not str
        or re.fullmatch('[0-9a-f]{32}',scene)is None
        or sample.get('actor')!=str(actor)or sample.get('map_id')!=mid or sample.get('scene')!=scene):
        raise ValueError('Native Air sample identity mismatch')
    if type(fact)is not dict or fact.get('policy')!=POLICY:raise ValueError('Native Air provenance missing')
    if fact.get('known')is not True:return out
    flags,forced,extra=(fact.get(k)for k in('flags','forced','extra'))
    if(type(flags)is not int or not 0<=flags<2**32 or type(forced)is not int or not 0<=forced<256
       or type(extra)is not int or not -2**31<=extra<2**31 or type(fact.get('value'))is not bool):
        raise ValueError('Native Air fields invalid')
    value=bool(flags&0x40000 or forced or extra)
    if fact['value']!=value:raise ValueError('Native Air predicate mismatch')
    out['original_native_is_air']=value
    history=sample.get('_owned_air_history',{})
    out['native_air_landing_sequence']=history.get('landing_sequence',0)
    if value and 'takeoff_at' in history:out['native_air_takeoff_at']=history['takeoff_at']
    motion=fact.get('motion')
    if motion is not None and value:
        factor=sample['z_factor']
        if (type(motion)is not list or len(motion)!=5 or type(motion[0])is not int
            or motion[0] not in (0x40002,0x40003)
            or type(factor)is not int or factor not in (1,2)
            or any(type(v) not in (int,float) or not math.isfinite(v) for v in motion[1:])):
            raise ValueError('Native Air motion fields invalid')
        out['original_native_air_motion']=(*motion,factor)
    return out


def bc_move(context):
    """Encode the observed on-foot rise or descent used by BC_MOVE."""
    motion=context.get('original_native_air_motion')
    if motion is None:return None
    mode,horizontal,vertical,terminal,gravity,z_factor=motion
    rising=mode==0x40002
    magnitudes=horizontal,vertical/(2 if rising else -2),terminal/-2,gravity/-2
    if not all(0<=value<65536 for value in magnitudes):return None
    return z_factor,(4 if rising else 1,*map(int,magnitudes))


def predicate(context,subject,actor):
    if subject not in('EventSource','EventTarget'):raise ValueError('Original Air subject unavailable')
    if subject=='EventTarget'and context.get('target')not in(None,0,actor):
        raise ValueError('Original target Air unavailable')
    value=context.get('original_native_is_air')
    return value if type(value)is bool else None
