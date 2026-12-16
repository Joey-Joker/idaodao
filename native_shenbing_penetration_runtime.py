"""Flying-knife phase adapter for the existing public monster Entry owner.

The owner authenticates its issued phase first, then atomically installs this
detached batch with its other phase effects. Root MP/CD remain charged once by
Entry authority. Geometry is the explicit editable offline policy; each target
uses the original damage calculator and retains its own defense/crit/death CAS.
"""
import copy,time
from dataclasses import replace
from native_shenbing_entry import owned_ids
from native_shenbing_advanced_penetration import (SKILL,DECO,quote_targets,
    load_penetration_policy)
from native_dungeon_damage import quote_player_attack,_raw_node,damage_row
from native_dungeon_packets import append_damage_feedback,build_unit_powers,build_unit_dead
from world_mob_combat import _context,_mob,apply_quote


def handles(entry,root):
    return bool(root==SKILL and DECO in owned_ids(entry.profile)and entry.handles(root)and load_penetration_policy()is not None)


def quote_phase(world,entry,cast,row,context,receipt,packet,*,policy=None,now=None):
    """Return newstate, quotes, feedback; perform no writes or live mutation."""
    if not handles(entry,SKILL)or row.get('id')!=SKILL:
        raise ValueError('Unowned flying-knife penetration phase')
    if(receipt in world.state['receipts']or context['scope']!=(entry.actor,world.map_id,world.scene,0)
       or cast.get('entry_controller')!=id(entry)or not cast.get('charged')):
        raise ValueError('Stale or duplicate flying-knife phase')
    sample=world._sample()
    if sample is None:raise ValueError('fresh_native_position_unavailable')
    caster=world._caster(sample)
    if tuple(caster.position)!=tuple(context['position']):raise ValueError('Flying-knife phase origin changed')
    data=copy.deepcopy(caster.skill_catalog);data['nodes'][str(SKILL)]=_raw_node(row)
    caster=replace(caster,skill_catalog=data)
    selection=quote_targets(world.state,caster,cast['request'],world.state['mobs'],
        accepted_spell=SKILL,cast_serial=cast['serial'],generation_map=cast['generation_map'],
        deco_ids=owned_ids(entry.profile),policy=load_penetration_policy()if policy is None else policy,
        receipts=world.state['receipts'],service_actor_ids=world.c.npcs.by_actor)
    # Visibility must be current in both the retained mob and owner inventory.
    if any(t.actor not in world.visible for t in selection.targets):raise ValueError('Flying-knife target visibility changed')
    state=copy.deepcopy(world.state);quotes=[];damages=[];tail=[];quote_now=world.clock()
    for target in selection.targets:
        mob=world.state['mobs'][target.actor]
        npc=_mob(mob,_context(world.state),generation=target.generation,service_actor_ids=world.c.npcs.by_actor)
        plan=quote_player_attack(SKILL,caster,npc,policy='offline-dungeon-combat-v1',rng=world.rng,aggregate_combo=False,now=quote_now)
        quote=dict(context=_context(world.state),receipt=receipt+':'+str(target.actor),cast_serial=cast['serial'],
            request_flow=cast['request']['request_flow'],target=target.actor,template_id=mob['template_id'],
            generation=target.generation,expected_position=target.expected_position,damage_plan=plan,
            death_token=f"{world.scene}:{target.actor}:{target.generation}"if plan['killed']else None,
            shenbing_geometry=selection.policy.name)
        state,_=apply_quote(state,quote);quotes.append(quote)
        if plan['damage']:
            damages.append(damage_row(target.actor,plan))
        tail.append(build_unit_powers(target.actor,hp=plan['new_hp'],dingli=plan['new_dingli']))
        if plan['killed']:tail.append(build_unit_dead(target.actor,timestamp=int(time.time()if now is None else now)))
    changed=append_damage_feedback(packet,damages,caster=entry.actor,skill_id=SKILL,
        request_flow=cast['request']['request_flow'])if damages else packet
    state['receipts']=[*state['receipts'],receipt][-512:]
    return state,quotes,[changed,*tail]
