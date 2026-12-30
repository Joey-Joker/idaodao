"""One issued original target set replaces the selected primary attack.

Per-target effects use one ordered career ledger and the original RNG. A
bounded pure replay reconciles description 'actual targets hit' bonuses with
the actual hit rolls. No fees, Store, live owner state or RNG advance occurs
here. A zero target set is a whiff; it cannot fall back to the selected mob.
"""
from dataclasses import dataclass
import copy,time,math
from native_career_phase_sources import can_damage,caster as source_caster
from native_career_mechanic_dispatch import Builder
from native_dungeon_packets import append_damage_feedback,build_unit_powers,build_unit_dead
from native_dungeon_damage import DamageRejected
from native_shenbing_hit import quote_player
from world_mob_combat import _context,_mob,apply_quote
import native_career_area_owner as area
import native_career_phase_bridge as bridge


@dataclass(frozen=True)
class Batch:
    selection:object
    phase:object
    quotes:tuple
    world:object
    feedback:tuple
    primary:object
    attempts:int
    actual_hit_count:int


def quote(owner,e,packet,visual,phase,row,context,state,changes):
    if not bridge.enabled(e,phase)or not can_damage(e,row):return None
    selection=area.select_targets(owner,e,packet,context)
    if selection is None:return None
    private=bool(context['private']);count=len(selection.targets)
    for attempt in range(1,4):
        current=None;builder=None;rng=copy.deepcopy(owner.rng)
        world=None if private else copy.deepcopy(owner.state);quotes=[]
        for target in selection.targets:
            ctx=copy.deepcopy(context);ctx.update(target=target.actor,target_powers={0:tuple(target.before['hp'])},
                distance=math.dist(tuple(context['position'])[:3],target.physical[:3]))
            current=bridge.prepare(owner,e,phase,row,ctx,state,changes,builder=builder,rng=rng,
                fact_overrides=dict(target_count=count,target_player_count=0,player_target_count=0,
                    primary_area_geometry=selection.source_geometry,
                    target_count_origin='actual positive primary hits reconciled with same original RNG;not attempted target count'))
            builder=current.builder
            if private:caster=owner._player(context['position']);npc=owner._npc()
            else:
                sample=owner._sample()
                if sample is None:raise ValueError('Actual area primary fresh position unavailable')
                caster=owner._caster(sample)
                node=world['mobs'][target.actor]
                npc=_mob(node,_context(world),generation=target.generation,service_actor_ids=owner.c.npcs.by_actor)
                npc=e.modify_combatant(npc)
            caster,leaves,_=source_caster(e,caster,row)
            from native_career_image_damage import quote_player as quote_image_primary
            plan=quote_image_primary(current,current.quote_owner,row['id'],caster,npc,root=phase['root'],context=current.facts,
                policy='offline-dungeon-combat-v1',rng=rng,aggregate_combo=False,**bridge.quote_arguments(current))
            receipt=selection.receipt+':primary:'+str(target.actor)
            q=dict(context=dict(owner=e.actor,map_id=context['scope'][1],scene=context['scope'][2])if private else _context(world),
                receipt=receipt,cast_serial=selection.cast.get('serial'),request_flow=phase['flow'],
                target=target.actor,template_id=target.before.get('template_id'),generation=target.generation,
                expected_position=target.physical,damage_plan=plan,
                death_token=f'{context["scope"][2]}:{target.actor}:{target.generation}'if plan['killed']else None)
            quotes.append(q)
            if world is not None:
                if plan.get('actual_fusion_puppet')is True:
                    from native_changsheng_fusion_puppet import apply_source_world
                    world,_=apply_source_world(current,world,q)
                elif plan.get('actual_sister_source')is True:
                    from native_career_sister_combat import apply_source_world
                    world,_=apply_source_world(current,world,q)
                else:world,_=apply_quote(world,q)
            bridge.resolved_hit(current,plan,sequence_complete=phase.get('last')is True)
        actual=sum(q['damage_plan']['damage']>0 for q in quotes)
        if actual==count:break
        count=actual
    else:raise ValueError('Actual primary hit-count description quote did not converge before Store')
    if current is None:
        # Keep one legal resolved whiff, with no fabricated hostile or hit.
        ctx=copy.deepcopy(context);ctx.update(target=None,target_powers={},distance=0)
        current=bridge.prepare(owner,e,phase,row,ctx,state,changes,rng=rng,
            fact_overrides=dict(target_count=0,target_player_count=0,player_target_count=0,
                primary_area_geometry=selection.source_geometry,
                target_count_origin='empty actual issued original target set'))
        bridge.resolved_hit(current,None,sequence_complete=phase.get('last')is True)
    if world is not None:world['receipts']=[*world['receipts'],selection.receipt][-512:]
    damages=[(q['target'],q['damage_plan']['damage'],q['damage_plan']['new_hp'][0],
        int(any(h['critical']for h in q['damage_plan']['hits'])))for q in quotes if q['damage_plan']['damage']]
    actual_caster=quotes[0]['damage_plan']['caster']if quotes else e.actor
    from native_changsheng_fusion_puppet import feedback as fusion_puppet_feedback
    puppet_visual=fusion_puppet_feedback(e,phase,visual,damages,row['id'],quotes)
    changed=puppet_visual if puppet_visual is not None else append_damage_feedback(visual,damages,caster=actual_caster,skill_id=row['id'],request_flow=phase['flow'])if damages else visual
    tails=[]
    if not private:
        for q in quotes:
            plan=q['damage_plan'];tails.append(build_unit_powers(q['target'],hp=plan['new_hp'],dingli=plan['new_dingli']))
            if plan['killed']:tails.append(build_unit_dead(q['target'],timestamp=int(time.time())))
    area.validate(selection)
    return Batch(selection,current,tuple(quotes),world,(changed,*tails),quotes[0]['damage_plan']if private and quotes else None,
        attempt,actual)


def validate(p):
    if type(p)is not Batch:raise ValueError('Actual primary target batch required')
    return area.validate(p.selection)
