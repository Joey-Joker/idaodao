"""Bind original selected PreCast operands on the legacy normal skill route.

Preview occurs after learned/request validation, before the accepted reading
phase. The existing combat owner remains responsible for MP/CD, target spawn
and receipt CAS. A preview never authorizes a client child or writes resources.
"""
from dataclasses import dataclass,replace
from collections import OrderedDict
from native_career_mechanic_state import profile_fingerprint
import native_skill_event_modifiers as events


@dataclass(frozen=True)
class Preview:
    modifiers:object
    profile_sha256:str
    controller:object
    controller_generation:int


def preview(skills,root,flow,target):
    value=events.preview_normal(skills,root,flow,target,phase='normal-precast',
        generation=skills.entry_skills.generation if skills.entry_skills else 0)
    if value is None:return None
    events.require_complete(value)
    result=Preview(value,profile_fingerprint(skills.profile),skills.entry_skills,
                   skills.entry_skills.generation)
    pending=getattr(skills,'normal_event_previews',None)
    if pending is None:pending=OrderedDict();skills.normal_event_previews=pending
    pending[(root,flow)]=result
    while len(pending)>256:pending.popitem(last=False)
    return value


def arguments(owner,key,cast,skill,target):
    skills=owner.c.active[0]
    value=getattr(skills,'normal_event_previews',{}).get(key)
    if value is None:return {}
    e=skills.entry_skills;mod=value.modifiers
    if (e is not value.controller or e.generation!=value.controller_generation
        or profile_fingerprint(owner.c.profile)!=value.profile_sha256
        or key!=(cast['request']['spell_id'],cast['request']['request_flow'])
        or key!=(mod.identity.root,mod.identity.flow)):
        raise ValueError('Normal event PreCast owner/profile/flow changed')
    # Current authenticated owner snapshot revalidates role/scene/instance and
    # the cast's locked target generation. Conditions keep their actual
    # pre-cost snapshot rather than re-reading already-spent source resources.
    context=e.authority('snapshot',dict(spell=key[0],flow=key[1],target=target,observe_only=True))
    if context['scope']!=mod.identity.scope or (context.get('target')or 0)!=mod.identity.target:
        raise ValueError('Normal event target/scope changed')
    if not events._reachable(e,key[0],skill):raise ValueError('Normal event phase outside original closure')
    if not mod.crit_add and mod.damage_factor==1:return {}
    actual=replace(mod,identity=replace(mod.identity,skill=skill,phase='normal-default:'+str(skill)))
    events.validate_binding(actual,actor=e.actor,target=target,root=key[0],skill=skill,
        scope=context['scope'],flow=key[1],generation=e.generation,phase='normal-default:'+str(skill))
    return dict(event_modifiers=actual)
