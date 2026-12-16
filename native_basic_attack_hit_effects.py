"""Prepared, owner-bound Shaolin basic-hit cooldown reductions.

Original tooltip: actual NPC hits reduce YiNianPuTi by2/2/3 seconds. The
caller already owns damage/Store settlement. This helper never quotes a hit,
writes a Store, creates a Buff, starts a CD or discovers another authority.
All packet encoding precedes HP settlement; post-commit changes one existing
deadline by compare-and-set and returns only the pre-encoded packet.
"""
from dataclasses import dataclass
import math
from native_dungeon_damage import skill_metadata
from native_skill_cooldowns import binding,build_skill_cooldown

ROOT=11001001
COOLDOWN_SKILL=11003101
REDUCTION_MS={11001101:2000,11001201:2000,11001301:3000}
_SEAL=object()

@dataclass
class _Job:
    seal:object
    host:object
    controller:object
    phase:dict
    cast:dict
    mall:object
    store:object
    scope:tuple
    target:int
    new_hp:tuple
    key:int
    old_deadline:float
    new_deadline:float
    packet:bytes
    zero_packet:bytes
    prepared_at:float
    used:bool=False

def _controller(host):
    active=getattr(host.c,'active',())
    return getattr(active[0],'entry_skills',None)if len(active)>=3 else None

def _owned(host,e,phase,cast,scope,target):
    if (e is None or host.c.active[0].profile['id']!=6 or host.c.profile['id']!=6 or e.profile['id']!=6 or
        e.actor!=host.mall.actor or scope[0]!=e.actor or e.scope!=scope or phase.get('generation')!=e.generation or
        phase.get('kind')!='default'or phase.get('root')!=ROOT or phase.get('skill')not in REDUCTION_MS or
        not any(p is phase for p in e.issued.values())or not e.handles(ROOT)or
        host.casts.get((ROOT,phase.get('flow')))is not cast or cast.get('entry_controller')!=id(e)or
        cast.get('entry_generation')!=phase['generation']or not host.c.scene_ready or host.c.npcs.scene!=scope[2]):return False
    actual=cast.get('entry_scope',{})
    return all(actual.get(k)==v for k,v in zip(('actor','map_id','scene','instance','boss'),(*scope,target)))

def _target_hp(host,scope,target,cast):
    if not host.active()or host.store.state.powers[0][0]<=0:return None
    if scope[3]:
        ctx=host.context;b=host.boss
        if (not ctx or(ctx.get('id'),ctx.get('map_id'))!=(scope[3],scope[1])or not b or b['actor']!=target):return None
        hp=tuple(b['hp'])
        if tuple(ctx.get('hp',{}).get(str(target),()))!=hp:return None
        return hp
    if host.scene!=scope[2]or host.map_id!=scope[1]:return None
    mob=host.state.get('mobs',{}).get(target)
    if (not mob or mob.get('actor')!=target or mob.get('scene')!=scope[2]or mob.get('map_id')!=scope[1]or
        mob.get('generation')!=cast.get('generation')or mob.get('enemy')is not True or mob.get('service')is not False or
        target not in host.visible or target in host.c.npcs.by_actor):return None
    return tuple(mob['hp'])

def prepare(host,phase,row,context,damage_plan):
    """Encode an exact existing-CD reduction before the caller commits HP.

    None is normal for another root/career, a whiff or no running CD. Missing
    captured aliases/actual total metadata are explicit errors, never guesses.
    """
    if host.c.profile.get('_description_semantics_enabled')is True:return None
    if(host.c.profile.get('id')!=6 or phase.get('root')!=ROOT or phase.get('skill')not in REDUCTION_MS or
       row.get('id')!=phase.get('skill')or not isinstance(damage_plan,dict)or
       type(damage_plan.get('damage'))is not int or damage_plan['damage']<=0):return None
    if phase.get('valid')is not True or phase.get('done'):return None
    scope=context.get('scope');target=context.get('target')
    if (type(scope)is not tuple or len(scope)!=4 or type(target)is not int or target>>48!=2 or
        context.get('target_is_player')is True):return None
    e=_controller(host);cast=host.casts.get((ROOT,phase.get('flow')))
    if not cast or not _owned(host,e,phase,cast,scope,target):raise ValueError('Unowned Shaolin basic hit CD effect')
    before=tuple(damage_plan.get('expected_hp',()));after=tuple(damage_plan.get('new_hp',()))
    hits=damage_plan.get('hits',())
    if (damage_plan.get('caster')!=e.actor or damage_plan.get('target')!=target or
        damage_plan.get('skill_id')!=row['id']or damage_plan.get('resolved_spell')not in(None,row['id'])or
        len(hits)!=1 or hits[0].get('skill_id')!=row['id']or hits[0].get('hit')is not True or
        hits[0].get('damage')!=damage_plan['damage']or
        len(before)!=2 or len(after)!=2 or any(type(v)is not int for v in(*before,*after))or
        before[1]!=after[1]or not 0<=after[0]<before[0]<=before[1]or
        before[0]-after[0]!=damage_plan['damage']or _target_hp(host,scope,target,cast)!=before):
        raise ValueError('Uncommitted actual NPC hit required for Shaolin CD effect')
    original=binding(COOLDOWN_SKILL)
    if original is None:raise ValueError('Original YiNianPuTi cooldown binding unavailable')
    key=host._cd_key(COOLDOWN_SKILL)if scope[3]else original['cd_id']
    if key!=original['cd_id']:raise ValueError('YiNianPuTi authority cooldown key differs from original binding')
    old=host.cooldowns.get(key);now=host.clock()
    if old is None:return None
    if type(old)not in(int,float)or not math.isfinite(old)or type(now)not in(int,float)or not math.isfinite(now):
        raise ValueError('Finite owned cooldown deadline required')
    if old<=now:return None
    meta=skill_metadata(COOLDOWN_SKILL,host.c.profile);total=meta['cooldown_ms']
    if not meta['cooldown_known']or type(total)is not int or not 0<total<2**32:
        raise ValueError('Actual YiNianPuTi cooldown total unavailable')
    remaining=round((old-now)*1000)
    if not 0<=remaining<=total:raise ValueError('Active YiNianPuTi deadline exceeds its known actual total')
    deadline=max(now,old-REDUCTION_MS[row['id']]/1000)
    packet=build_skill_cooldown(original,total_ms=total,remaining_ms=round((deadline-now)*1000))
    zero_packet=build_skill_cooldown(original,total_ms=total,remaining_ms=0)
    return _Job(_SEAL,host,e,phase,cast,host.mall,host.store,scope,target,after,key,old,deadline,packet,zero_packet,now)

def committed(host,job):
    """After phase.done and installed target HP, apply one deadline CAS.

    A killing hit may legitimately have invalidated phase.valid via cancel().
    Identity-owned wrappers retain responsibility for their outer rollback.
    """
    if type(job)is not _Job or job.seal is not _SEAL or job.host is not host or job.used:return []
    job.used=True;e=_controller(host);phase=job.phase
    if(host.mall is not job.mall or host.store is not job.store or e is not job.controller or
       not _owned(host,e,phase,job.cast,job.scope,job.target)or phase.get('done')is not True or
       _target_hp(host,job.scope,job.target,job.cast)!=job.new_hp or host.cooldowns.get(job.key)!=job.old_deadline):return []
    now=host.clock()
    if type(now)not in(int,float)or not math.isfinite(now)or now<job.prepared_at:return []
    host.cooldowns[job.key]=job.new_deadline
    # A slow durable HP commit must not revive an already elapsed display.
    # Both alternatives were encoded and validated before that commit.
    return [job.zero_packet if now>=job.new_deadline else job.packet]
