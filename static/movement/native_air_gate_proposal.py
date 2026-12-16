"""Pure projection of existing guarded on-foot Air facts;not installed.

Original native IsAir is flags bit18 OR actor163E OR actor3674. Height and
an issued motion duration are not equivalent. Unknown/linked samples reject;
no process read,authority grant,packet,marker or original row change occurs.
"""
import copy,re
POLICY='original-owned-air-fields-read-only'


def original_air(sample,scope):
    if type(scope)is not tuple or len(scope)!=4:raise ValueError('Exact owned scope required')
    actor,map_id,scene,instance=scope
    if(type(actor)is not int or type(map_id)is not int or type(scene)is not str
       or re.fullmatch('[0-9a-f]{32}',scene)is None):raise ValueError('Exact production scope shape')
    if not isinstance(sample,dict)or any(sample.get(k)!=v for k,v in [('actor',str(actor)),('map_id',map_id),('scene',scene)]):
        raise ValueError('Foreign native Air sample')
    fact=sample.get('native_air')
    if not isinstance(fact,dict)or fact.get('policy')!=POLICY:raise ValueError('Original Air reader provenance missing')
    if fact.get('known')is not True or type(fact.get('value'))is not bool:
        raise ValueError('Original Air is unknown;do not infer from height/time')
    flags,forced,extra=(fact.get(k)for k in('flags','forced','extra'))
    if(type(flags)is not int or not 0<=flags<2**32 or type(forced)is not int or not 0<=forced<=255
       or type(extra)is not int or not -2**31<=extra<2**31):raise ValueError('Original raw Air fields missing')
    value=bool(flags&0x40000 or forced or extra)
    if value!=fact['value']:raise ValueError('Raw Air predicate disagrees with supplied value')
    return value


def project_context(context,sample):
    result=copy.deepcopy(context);result['original_native_is_air']=original_air(sample,context['scope'])
    return result


def predicate(context,subject,actor):
    if subject=='EventTarget' and context.get('target')not in(None,0,actor):
        raise ValueError('Foreign target Air is not caster Air')
    if subject not in('EventSource','EventTarget'):raise ValueError('Unobserved original Air subject')
    value=context.get('original_native_is_air')
    if type(value)is not bool:raise ValueError('Fresh original Air fact required')
    return value
