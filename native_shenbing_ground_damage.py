"""Settle each owned Peacock ground pulse with the existing combat owners."""
import copy
from dataclasses import replace
import math
import time

from native_dungeon_damage import POLICY, _raw_node, quote_player_attack, player_from_profile
from native_dungeon_packets import build_unit_dead, build_unit_powers
from npc_terrain import show_committed_damage
from native_shenbing_ground import _targeted_visual
from world_mob_combat import WorldCombatRejected, _context, _mob, apply_quote


def _in_range(center, position, radius):
    return center[3] == position[3] and math.dist(center[:3], position[:3]) <= radius


def _damage_caster(owner, summon):
    rank = summon['plan']
    selection = dict(distanceMin=0, distanceMax=rank.radius, range=rank.radius)
    node = _raw_node(dict(id=rank.damage_id, words=rank.damage_words, selection=selection))
    caster = player_from_profile(owner.c.profile, owner.mall.actor,
        hp=owner.store.state.powers[0], position=summon['position'])
    entry = getattr(owner.c.active[0], 'entry_skills', None)
    if entry is not None:
        caster = entry.modify_combatant(caster)
    return replace(caster, learned_skills=(rank.damage_id,), branches={}, attack_source_actor=0,
                   skill_catalog={'nodes':{str(rank.damage_id):node}})


def _feedback(summon, plans):
    packets = []
    targets = tuple(plan['target'] for plan in plans if plan['damage'])
    if targets:
        # The pulse's original behavior only has defender-side effects.
        packets.append(_targeted_visual(summon['plan'].damage_id, summon['actor'],
                                        targets, summon['flow'], summon['direction']))
    for plan in plans:
        packets.append(build_unit_powers(plan['target'],hp=plan['new_hp'],dingli=plan['new_dingli']))
        if plan['killed']:
            packets.append(build_unit_dead(plan['target'],timestamp=int(time.time())))
    return packets


def _private(owner, summon, receipt):
    boss = owner.boss
    if not boss or boss['hp'][0] <= 0 or receipt in owner.context['casts']:
        return []
    if owner.intros and owner.intros.blocked(boss['row']['boss_id']):
        return []
    from native_dungeon_conglongyu import Conglongyu
    from native_dungeon_sisters import Sisters
    from native_dungeon_heloumingyue import Heloumingyue
    if type(owner.document_mechanics)in(Conglongyu,Sisters,Heloumingyue):
        return _document_batch(owner,summon,receipt)
    target = owner._npc()
    if not target.visible or not target.enemy:
        return []
    if not _in_range(summon['position'], target.position, summon['plan'].radius):
        return []
    rng = copy.deepcopy(owner.rng)
    plan = quote_player_attack(summon['plan'].damage_id,_damage_caster(owner,summon),target,
                               policy=POLICY,rng=rng,aggregate_combo=False,now=owner.clock())
    proposed = copy.deepcopy(owner.store.state)
    from native_dungeon_combat import begin,advance,validate,installed,finish_targets
    document_combat=begin(owner,proposed)
    instance = proposed.travel['instance']
    if tuple(instance['hp'][str(boss['actor'])]) != plan['expected_hp']:
        return []
    instance['hp'][str(boss['actor'])] = list(plan['new_hp'])
    instance['casts'] = (instance['casts']+[receipt])[-256:]
    if document_combat is not None:advance(document_combat,proposed,receipt,[plan],rng)
    if plan['killed']:
        from native_dungeon_units import final_boss, prepare_death
        final = final_boss(owner)
        prepare_death(owner,proposed,boss,rng)
    packets = _feedback(summon,[plan])
    document_transition=document_combat.seal(proposed)if document_combat is not None else None
    validate(document_transition,proposed)
    owner._commit(proposed)
    owner.rng.setstate(rng.getstate())
    boss.update(hp=plan['new_hp'],dingli=plan['new_dingli'],aggro=True)
    packets.extend(installed(document_transition));packets.extend(finish_targets(document_transition))
    from native_dungeon_jiaowang_combat import installed as install_jiaowang
    packets.extend(install_jiaowang(owner,[plan]))
    if plan['killed']:
        from native_dungeon_jiaowang import Jiaowang
        if type(owner.document_mechanics)is Jiaowang:
            packets.extend(owner.document_mechanics.cleanup())
        owner.next_stage = owner.clock()+3
        owner.emit('dungeon_boss_defeated',instance=owner.instance,stage=owner.index+1,complete=final)
        import native_dungeon_story as dungeon_story
        packets.extend(dungeon_story.on_boss_defeated(owner, boss, final=final, notify_next=True))
    owner.emit('shenbing_ground_damage_committed',instance=owner.instance,target=boss['actor'],
               skill=summon['plan'].damage_id,damage=plan['damage'],pulse=summon['pulse'])
    show_committed_damage(owner.terrain,summon['scope'],[plan])
    return packets


def _document_batch(owner,summon,receipt):
    from native_dungeon_combat import begin,validate,installed
    from native_dungeon_units import rows,stage_hits,install_hits
    proposed=copy.deepcopy(owner.store.state)
    combat=begin(owner,proposed)
    caster=_damage_caster(owner,summon);rng=copy.deepcopy(owner.rng);quotes=[];now=owner.clock()
    for actor,node in rows(owner):
        target=combat.project(owner._npc(node))
        if not target.visible or not target.enemy or not _in_range(summon['position'],target.position,summon['plan'].radius):continue
        plan=quote_player_attack(summon['plan'].damage_id,caster,target,policy=POLICY,rng=rng,aggregate_combo=False,now=now)
        quotes.append(dict(target=actor,damage_plan=plan))
    if not quotes:return []
    # 同一原孔雀脉冲先完整报价，再推进本批结束后的机关门禁。
    stage_hits(owner,proposed,quotes,rng,jiuchi=combat,impact_receipt=receipt)
    instance=proposed.travel['instance'];instance['casts']=(instance['casts']+[receipt])[-256:]
    transition=combat.seal(proposed);validate(transition,proposed)
    plans=[q['damage_plan']for q in quotes];packets=_feedback(summon,plans)
    owner._commit(proposed);owner.rng.setstate(rng.getstate())
    packets.extend(installed(transition));packets.extend(install_hits(owner,quotes))
    for plan in plans:
        owner.emit('shenbing_ground_damage_committed',instance=owner.instance,target=plan['target'],
            skill=summon['plan'].damage_id,damage=plan['damage'],pulse=summon['pulse'])
    show_committed_damage(owner.terrain,summon['scope'],plans)
    return packets


def _public(owner, summon, receipt):
    radius = summon['plan'].radius
    center = summon['position']
    ctx = _context(owner.state)
    targets = []
    for actor in owner.visible:
        mob = owner.state['mobs'].get(actor)
        if not mob or not mob['alive'] or not _in_range(center,mob['physical_position'],radius):
            continue
        try:
            target = _mob(mob,ctx,generation=mob['generation'],service_actor_ids=owner.c.npcs.by_actor)
        except WorldCombatRejected:
            continue
        targets.append(target)
    if not targets:
        return []
    caster = _damage_caster(owner,summon)
    rng = copy.deepcopy(owner.rng)
    state = owner.state
    quotes = []
    now = owner.clock()
    for target in sorted(targets,key=lambda t:(math.dist(t.position[:3],center[:3]),t.actor_id))[:64]:
        actor = target.actor_id
        mob = state['mobs'][actor]
        target_receipt = f'{receipt}:{actor}'
        if target_receipt in state['receipts']:
            continue
        plan = quote_player_attack(summon['plan'].damage_id,caster,target,policy=POLICY,
                                   rng=rng,aggregate_combo=False,now=now)
        quote = dict(context=ctx,receipt=target_receipt,target=actor,template_id=mob['template_id'],
                     generation=mob['generation'],expected_position=tuple(mob['physical_position']),
                     damage_plan=plan,death_token=f"{owner.scene}:{actor}:{mob['generation']}" if plan['killed'] else None)
        state,_ = apply_quote(state,quote)
        quotes.append(quote)
    if not quotes:
        return []
    plans = [q['damage_plan'] for q in quotes]
    packets = _feedback(summon,plans)
    owner._capture_deaths(state)
    packets.extend(owner._install_hit(state,quotes,(summon['plan'].root,summon['flow']),
        {'entry_controller':id(owner)}, {'skill_id':summon['plan'].damage_id}))
    owner.rng.setstate(rng.getstate())
    show_committed_damage(owner.terrain,summon['scope'],plans)
    return packets


def pulse(coordinator, summon):
    actor,map_id,scene,instance = summon['scope']
    if coordinator.active[2].store.state.powers[0][0] <= 0:
        return []
    receipt = f"peacock:{summon['actor']}:{summon['pulse']}"
    if instance:
        owner = coordinator.dungeon
        if owner and owner.active() and (owner.mall.actor,owner.context['map_id'],owner.scene,owner.instance)==summon['scope']:
            return _private(owner,summon,receipt)
    else:
        owner = coordinator.world_mobs
        if owner and owner.active() and (owner.mall.actor,owner.map_id,owner.scene)==(actor,map_id,scene):
            return _public(owner,summon,receipt)
    return []
