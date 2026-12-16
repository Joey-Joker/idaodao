"""Actual combat-owner targets for description-bound effects.

Public mobs retain their existing spawn generation. Private bosses use the
current registered object identity as a local lifetime token, not a claimed
original native generation. Service NPCs never become attack targets. This
helper reads the existing owner; it creates no actor, damage or target grant.
"""
from dataclasses import dataclass,replace
import copy,math

_SEAL=object()


def point(value):
    if (type(value)not in(tuple,list)or len(value)!=4 or type(value[3])is not int
        or not 0<=value[3]<128 or any(type(x)not in(int,float)or not math.isfinite(x)for x in value[:3])):
        raise ValueError('Fresh physical target position/layer required')
    return tuple(value)


@dataclass(frozen=True)
class Registry:
    seal:object
    owner:object
    controller:object
    scope:tuple
    private:bool
    service_ids:frozenset
    remote_geometry:bool=False
    remote_mixed:bool=False
    remote_all:bool=False


@dataclass(frozen=True)
class Target:
    registry:object
    actor:int
    node:object
    generation:int
    before:dict
    physical:tuple
    wire:tuple


def bind(owner,controller,context):
    scope=context.get('scope')
    if (type(scope)is not tuple or len(scope)!=4 or scope[0]!=controller.actor
        or owner.mall.actor!=controller.actor or owner.c.active[0].entry_skills is not controller
        or owner.c.profile is not controller.profile or not owner.c.scene_ready
        or owner.c.npcs.scene!=scope[2]):raise ValueError('Career target owner unavailable')
    private=bool(scope[3])
    if private:
        ctx=getattr(owner,'context',None)
        if not owner.active()or not ctx or (ctx['map_id'],ctx['id'])!=(scope[1],scope[3]):
            raise ValueError('Career private scope changed')
    elif not owner.active()or (owner.map_id,owner.scene)!=(scope[1],scope[2]):
        raise ValueError('Career public scope changed')
    services=getattr(owner.c.npcs,'by_actor',{})if private else owner.c.npcs.by_actor
    return Registry(_SEAL,owner,controller,scope,private,frozenset(services),context.get('_remote_image_geometry')is True,
                    context.get('_remote_image_include_local')is True,context.get('_remote_image_all')is True)


def _rows(registry):
    if type(registry)is not Registry or registry.seal is not _SEAL:raise ValueError('Sealed career registry required')
    current=bind(registry.owner,registry.controller,dict(scope=registry.scope))
    if current.service_ids!=registry.service_ids:raise ValueError('Career service registry changed')
    if registry.private:
        boss=registry.owner.boss
        return ((boss['actor'],boss),)if boss else ()
    return tuple(registry.owner.state['mobs'].items())


def _target(registry,actor,node):
    if(type(actor)is not int or actor==registry.scope[0]or actor in registry.service_ids
       or type(node)is not dict or node.get('actor')!=actor):return None
    if registry.private:
        if node.get('visible',True)is not True or node.get('service',False)is not False or node.get('enemy',True)is not True:return None
        physical=point(node['physical']);wire=point(node['wire']);generation=id(node)
    else:
        if (actor not in registry.owner.visible or node.get('visible')is not True
            or node.get('enemy')is not True or node.get('service')is not False
            or node.get('alive')is not True or node.get('map_id')!=registry.scope[1]
            or node.get('scene')!=registry.scope[2]):return None
        physical=point(node['physical_position']);wire=point(node['wire_position']);generation=node.get('generation')
    hp=node.get('hp')
    if type(hp)not in(tuple,list)or len(hp)!=2 or any(type(x)is not int for x in hp)or not 0<hp[0]<=hp[1]:return None
    if type(generation)is not int or generation<=0:raise ValueError('Career target lifetime token unavailable')
    return Target(registry,actor,node,generation,node,physical,wire)


def selected(registry,actor):
    if type(actor)is not int or actor<=0:raise ValueError('Explicit owned target required')
    rows=dict(_rows(registry))
    if actor>>48==0x1f:
        from native_career_image_remote import target as remote_image_target
        remote=remote_image_target(registry,actor)
        if remote is not None:return remote
    target=_target(registry,actor,rows.get(actor))
    if target is None:raise ValueError('Career target is not a current living hostile')
    return replace(target,before=copy.deepcopy(target.node))


def within(registry,origin,radius_cm):
    origin=point(origin)
    if type(radius_cm)not in(int,float)or not math.isfinite(radius_cm)or not 0<=radius_cm<=10000:
        raise ValueError('Bounded career effect radius required')
    rows=_rows(registry);result=[]
    if registry.remote_geometry:
        from native_career_image_remote import geometry_target,geometry_targets
        candidates=geometry_targets(registry)if registry.remote_all else(geometry_target(registry),)
        result.extend(t for t in candidates if t and t.physical[3]==origin[3]and math.dist(t.physical[:3],origin[:3])<=radius_cm)
        if not registry.remote_mixed:return tuple(result)
    for actor,node in rows:
        target=_target(registry,actor,node)
        if target and target.physical[3]==origin[3]and math.dist(target.physical[:3],origin[:3])<=radius_cm:
            result.append(replace(target,before=copy.deepcopy(target.node)))
    if len(result)>255:raise ValueError('Career effect target bound exceeded')
    return tuple(result)


def validate(target):
    from native_career_image_remote import RemoteTarget,validate as validate_remote
    if type(target)is RemoteTarget:
        _rows(target.registry)
        return validate_remote(target.selection)
    if type(target)is not Target:raise ValueError('Career target snapshot required')
    rows=dict(_rows(target.registry));current=_target(target.registry,target.actor,rows.get(target.actor))
    if(current is None or current.node is not target.node or current.generation!=target.generation
       or current.node!=target.before):raise ValueError('Career target HP/position/lifetime changed')
    return True
