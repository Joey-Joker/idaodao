"""Selected original event operands bound to one authenticated Entry phase.

Only actual single-stage PreCast timing is installed here. Multi-stage child
timing is handled by the phase owner, never by iterating potential siblings.
No learning grants, Store, native access, resource mutation or timer exists.
"""
from native_skill_event_modifiers import prepare,require_complete,stage_timing,validate_binding


def has_events(controller,root,skill):
    for sid in dict.fromkeys((root,skill)):
        row=controller.row(sid)
        if any(frame.get('_knack_source')and any(op['operation_name']=='ModifyEventSkill'
            for op in frame.get('operations',()))
            for frame in row.get('functions',{}).get('PreCastFunc',{}).get('frames',())):
            return True
    return False


def stage(controller,root,value,state,context,*,flow,generation,ordinal):
    if not has_events(controller,root,value['skill']):return value
    modifiers=prepare(controller,root,value['skill'],state,context,flow=flow,
                      generation=generation,phase='default:'+str(ordinal))
    require_complete(modifiers)
    out=stage_timing(value,modifiers);out['event_modifiers']=modifiers
    return out


def quote_arguments(controller,phase,context):
    modifiers=phase.get('event_modifiers')
    if modifiers is None:return {}
    validate_binding(modifiers,actor=controller.actor,target=context.get('target')or 0,
        root=phase['root'],skill=phase['skill'],scope=context['scope'],flow=phase['flow'],
        generation=phase['generation'],phase='default:'+str(phase['ordinal']))
    if not modifiers.crit_add and modifiers.damage_factor==1:return {}
    return dict(event_modifiers=modifiers)
