"""Pure selected-target world-mob combat adapter; no packets, AI or persistence.

The caller supplies ORIGINAL joined NPC properties and current physical XYZ,
and calls only after native Skills accepted a cast. The existing opt-in dungeon
arithmetic is reused as offline arithmetic, never as the official server rule.
Area/fan/cone targeting and unselected nearest-mob conveniences are not inferred.
"""
from collections.abc import Mapping
import copy,math
from dataclasses import replace
from native_dungeon_damage import (POLICY,DamageRejected,Combatant,npc_from_content,
                                   quote_player_attack)

MAX_VISIBLE=512
class WorldCombatRejected(ValueError):
    def __init__(self,code):self.code=code;super().__init__(code)

def _int(v,name,lo=0,hi=2**64-1):
    if type(v) is not int or not lo<=v<=hi:raise WorldCombatRejected('invalid_'+name)
    return v

def _context(context):
    if not isinstance(context,Mapping):raise WorldCombatRejected('invalid_context')
    mid=_int(context.get('map_id'),'map_id',1,2**32-1)
    scene=context.get('scene')
    if not isinstance(scene,str) or not 0<len(scene)<=128:raise WorldCombatRejected('invalid_scene')
    owner=_int(context.get('owner'),'owner',1)
    if ((owner>>48)&15)!=1:raise WorldCombatRejected('invalid_owner_kind')
    return dict(map_id=mid,scene=scene,owner=owner)

def _pool(value,name,*,minimum=1):
    if not isinstance(value,(tuple,list)) or len(value)!=2:raise WorldCombatRejected('invalid_'+name)
    maximum=_int(value[1],name+'_maximum',minimum,2**31-1)
    return (_int(value[0],name,0,maximum),maximum)

def _mob(row,context,*,generation,service_actor_ids):
    if not isinstance(row,Mapping):raise WorldCombatRejected('invalid_mob')
    actor=_int(row.get('actor'),'mob_actor',1)
    if ((actor>>48)&15)!=2:raise WorldCombatRejected('invalid_mob_kind')
    if row.get('map_id')!=context['map_id'] or row.get('scene')!=context['scene']:
        raise WorldCombatRejected('stale_mob_scene')
    _int(row.get('generation'),'spawn_generation',1)
    if row['generation']!=generation:raise WorldCombatRejected('stale_spawn_generation')
    if actor in service_actor_ids or row.get('service') is not False:
        raise WorldCombatRejected('service_or_unclassified_npc')
    if row.get('enemy') is not True:raise WorldCombatRejected('target_not_hostile')
    if row.get('visible') is not True:raise WorldCombatRejected('target_not_visible')
    if row.get('alive') is not True:raise WorldCombatRejected('target_dead')
    attrs=row.get('original_definition',{}).get('attributes')
    if not isinstance(attrs,Mapping):raise WorldCombatRejected('original_npc_properties_required')
    try:template=int(attrs.get('nTmplID',row.get('original_definition',{}).get('attribute_template_id',0)))
    except (ValueError,TypeError):raise WorldCombatRejected('invalid_npc_attribute_template') from None
    if template:raise WorldCombatRejected('unresolved_npc_attribute_template')
    try:
        original_id=int(attrs['dwNpcID']);maximum=int(attrs['nMAX_HP']);level=int(attrs['nLevel'])
        dingli_max=int(attrs.get('nMAX_DINGLI',0))
    except (KeyError,ValueError,TypeError):raise WorldCombatRejected('original_npc_pools_unavailable') from None
    if original_id!=row.get('template_id'):raise WorldCombatRejected('npc_definition_identity_mismatch')
    # Combat classification must be the owner's audited placement policy.
    # ET_NORMAL alone is insufficient: original vendors also use this type.
    hp=_pool(row.get('hp'),'hp');dp=_pool(row.get('dingli',(0,0)),'dingli',minimum=0)
    if hp[1]!=maximum or dp[1]!=dingli_max or level<1:
        raise WorldCombatRejected('npc_original_pool_mismatch')
    if hp[0]==0:raise WorldCombatRejected('target_dead')
    if 'physical_position' not in row:raise WorldCombatRejected('physical_position_required')
    npc = npc_from_content(row,actor,hp=hp,dingli=dp,position=row['physical_position'],
        cannot_block_until=row.get('cannot_block_until',0.))
    guards = row.get('league_base_guards', 0)
    formation = row.get('league_defense_buff', 0)
    if guards or formation:
        multiplier = (3 - guards) / 3
        if formation:
            from family_league_siege import SHIELD_BUFF, SHIELD_HP_MULTIPLIER
            from family_league_towers import DEFENSE_HP_MULTIPLIER
            multiplier *= SHIELD_HP_MULTIPLIER if formation == SHIELD_BUFF else DEFENSE_HP_MULTIPLIER
        npc = replace(npc, hp_damage_multiplier=multiplier, dingli_locked=guards == 3)
    if row.get('league_damage_bonus'):
        npc = replace(npc, damage_bonus_from_actor=row['league_damage_bonus'])
    return npc

def request_target(request):
    """Use an explicit selected RID, or native RID union1/5; never nearest."""
    if not isinstance(request,Mapping):raise WorldCombatRejected('invalid_request')
    selected=_int(request.get('selected_target_id',0),'selected_target')
    if selected:return selected
    if request.get('target_type') in (1,5):
        raw=request.get('target_raw')
        if not isinstance(raw,str) or len(raw)!=16:raise WorldCombatRejected('invalid_target_union')
        try:selected=int(raw,16)
        except ValueError:raise WorldCombatRejected('invalid_target_union') from None
        if selected:return selected
    raise WorldCombatRejected('explicit_world_mob_target_required')

def quote_selected_cast(context,caster,request,mobs,*,accepted_spell,cast_serial,
                        target_generation,receipts=(),service_actor_ids=(),
                        policy=POLICY,rng=None,catalog_data=None,event_modifiers=None,career_modifiers=None,now=None):
    """One accepted entry casts once at its locked target generation.

    cast_serial is an owner-issued monotonic accepted-cast identity within scene;
    NEVER issue a new serial to a retransmitted request/second animation packet.
    target_generation is captured with selection at preflight, not at delayed hit.
    MP/CD/precast resources and wire feedback validation remain with the owner.
    Other visible mobs are independent candidates, not implicit area targets.
    """
    ctx=_context(context);_int(cast_serial,'cast_serial',1)
    _int(target_generation,'target_generation',1);_int(accepted_spell,'accepted_spell',1,2**32-1)
    if not isinstance(caster,Combatant) or caster.kind!='player' or caster.actor_id!=ctx['owner']:
        raise WorldCombatRejected('caster_context_mismatch')
    if not isinstance(request,Mapping):raise WorldCombatRejected('invalid_request')
    if not isinstance(mobs,Mapping) or len(mobs)>MAX_VISIBLE:raise WorldCombatRejected('invalid_visible_mobs')
    skill=_int(request.get('spell_id'),'skill_id',1,2**32-1)
    flow=_int(request.get('request_flow'),'request_flow',0,65535)
    receipt=f"{ctx['scene']}:{ctx['owner']}:{cast_serial}"
    if receipt in receipts:raise WorldCombatRejected('duplicate_cast')
    target=request_target(request)
    if target in mobs and str(target) in mobs:raise WorldCombatRejected('duplicate_mob_key')
    row=mobs.get(target,mobs.get(str(target)))
    if row is None:raise WorldCombatRejected('target_not_in_current_world_mobs')
    if row.get('actor')!=target:raise WorldCombatRejected('mob_actor_key_mismatch')
    npc=_mob(row,ctx,generation=target_generation,service_actor_ids=set(service_actor_ids))
    # Never aggregate variant-vector siblings merely because they exist. An
    # accepted branch, and exact unconditional CastSkill delegation, may resolve.
    plan=quote_player_attack(skill,caster,npc,policy=policy,rng=rng,catalog_data=catalog_data,
                             resolved_spell=accepted_spell if accepted_spell!=skill else None,
                             aggregate_combo=False,event_modifiers=event_modifiers,career_modifiers=career_modifiers,now=now)
    return dict(context=ctx,receipt=receipt,cast_serial=cast_serial,request_flow=flow,
                target=target,template_id=row['template_id'],generation=target_generation,
                expected_position=tuple(row['physical_position']),damage_plan=plan,
                death_token=f"{ctx['scene']}:{target}:{target_generation}" if plan['killed'] else None,
                geometry_policy='explicit-selected-mob-original-scalar-reach-v1',
                resources_consumed=False,rewards=None)

def apply_quote(state,quote):
    """Pure compare-and-set; returns detached state and at-most-once death token.

    Owner must atomically commit returned state/receipt alongside any rewards,
    then emit prevalidated wire feedback. This function never rolls loot.
    """
    return _apply_quote_to_draft(copy.deepcopy(state),quote)

def _apply_quote_to_draft(state,quote):
    ctx=_context(state)
    if ctx!=quote.get('context'):raise WorldCombatRejected('stale_quote_scene')
    receipt=quote['receipt'];receipts=state.get('receipts',[])
    if receipt in receipts:raise WorldCombatRejected('duplicate_cast')
    mobs=state.get('mobs',{});target=quote['target'];key=target if target in mobs else str(target)
    row=mobs.get(key)
    if row is None or row.get('actor')!=target:raise WorldCombatRejected('target_not_in_current_world_mobs')
    if row.get('generation')!=quote['generation']:raise WorldCombatRejected('stale_spawn_generation')
    if row.get('template_id')!=quote['template_id'] or tuple(row.get('physical_position',()))!=quote['expected_position']:
        raise WorldCombatRejected('stale_target_snapshot')
    if row.get('map_id')!=ctx['map_id'] or row.get('scene')!=ctx['scene']:raise WorldCombatRejected('stale_mob_scene')
    if row.get('service') is not False or row.get('enemy') is not True or row.get('visible') is not True:
        raise WorldCombatRejected('mob_no_longer_attackable')
    plan=quote['damage_plan']
    if plan.get('target')!=target or plan.get('caster')!=ctx['owner'] or plan.get('policy')!=POLICY:
        raise WorldCombatRejected('damage_quote_identity_mismatch')
    hp=_pool(row.get('hp'),'hp');dp=_pool(row.get('dingli',(0,0)),'dingli',minimum=0)
    if row.get('alive') is not True or hp[0]<=0:raise WorldCombatRejected('target_dead')
    if hp!=tuple(plan['expected_hp']) or dp!=tuple(plan['expected_dingli']):raise WorldCombatRejected('stale_target_pools')
    newhp=_pool(plan['new_hp'],'hp');newdp=_pool(plan['new_dingli'],'dingli',minimum=0)
    if newhp[1]!=hp[1] or newdp[1]!=dp[1] or newhp[0]>hp[0] or newdp[0]>dp[0]:raise WorldCombatRejected('invalid_damage_transition')
    token=quote['death_token'];deaths=state.get('deaths',[])
    expected=f"{ctx['scene']}:{target}:{quote['generation']}" if newhp[0]==0 else None
    if token!=expected or token in deaths:raise WorldCombatRejected('invalid_or_duplicate_death')
    mob=state['mobs'][key]
    mob['hp']=newhp;mob['dingli']=newdp;mob['alive']=newhp[0]>0
    state['receipts']=[*receipts,receipt];state['deaths']=[*deaths,*([token] if token else [])]
    return state,([token] if token else [])

def respawn_snapshot(mob,*,new_actor,new_generation,now,respawn_at):
    """Pure explicit offline respawn after caller-chosen deadline; no official AI.

    New RID and generation isolate old animation/hit events. Caller emits native
    leave/death lifecycle then spawn; this function only creates a fresh snapshot.
    """
    for value in (now,respawn_at):
        if type(value) not in (int,float) or not math.isfinite(value) or value<0:raise WorldCombatRejected('invalid_respawn_clock')
    if now<respawn_at:raise WorldCombatRejected('respawn_not_due')
    if mob.get('alive') is not False or _pool(mob.get('hp'),'hp')[0]!=0:raise WorldCombatRejected('respawn_requires_dead_mob')
    _int(new_actor,'mob_actor',1);_int(new_generation,'spawn_generation',1)
    if ((new_actor>>48)&15)!=2 or new_actor==mob['actor'] or new_generation<=mob['generation']:
        raise WorldCombatRejected('respawn_identity_must_advance')
    result=copy.deepcopy(mob);hp=_pool(mob['hp'],'hp');dp=_pool(mob.get('dingli',(0,0)),'dingli',minimum=0)
    result.update(actor=new_actor,generation=new_generation,hp=(hp[1],hp[1]),dingli=(dp[1],dp[1]),alive=True)
    return result

def quote_target_batch(context,caster,request,mobs,*,selection,cast_serial,receipts=(),
                       service_actor_ids=(),policy=POLICY,rng=None,catalog_data=None,now=None):
    """Quote one source-backed area selection with a single cast receipt.

    Selection is from world_mob_targeting.resolve_targets, after original entry
    acceptance/landing authorization. Area selection never turns every mob in a
    scalar radius into a hit. Resources remain owned/charged once upstream.
    """
    from world_mob_targeting import POLICY as GEOMETRY_POLICY,FEIQUE_DAMAGE
    ctx=_context(context);_int(cast_serial,'cast_serial',1)
    receipt=f"{ctx['scene']}:{ctx['owner']}:{cast_serial}"
    if receipt in receipts:raise WorldCombatRejected('duplicate_cast')
    if not isinstance(selection,Mapping) or selection.get('policy')!=GEOMETRY_POLICY:
        raise WorldCombatRejected('invalid_area_selection_policy')
    if selection.get('reason') is not None or selection.get('damage_skill') is None:
        raise WorldCombatRejected('area_damage_phase_not_accepted')
    if selection.get('entry_skill')!=request.get('spell_id'):raise WorldCombatRejected('area_entry_mismatch')
    if tuple(selection.get('geometry',{}).get('origin',()))!=tuple(caster.position):
        raise WorldCombatRejected('stale_area_origin')
    targets=selection.get('targets')
    if not isinstance(targets,list) or len(targets)>255:raise WorldCombatRejected('invalid_area_target_count')
    selected=set();quotes=[]
    for target in targets:
        actor=target['actor']
        if actor in selected:raise WorldCombatRejected('duplicate_area_target')
        selected.add(actor);row=mobs.get(actor,mobs.get(str(actor)))
        if row is None or tuple(row.get('physical_position',()))!=tuple(target['expected_position']):
            raise WorldCombatRejected('stale_area_target')
        rewritten=dict(request,spell_id=selection['quote_skill'],selected_target_id=actor)
        permitted=caster
        # Native script children are not learned hotbar entries. This specific
        # child is allowed only by the targeting module's accepted landing gate.
        if selection['quote_skill']==FEIQUE_DAMAGE:
            permitted=replace(caster,learned_skills=tuple(set(caster.learned_skills)|{FEIQUE_DAMAGE}))
        q=quote_selected_cast(ctx,permitted,rewritten,mobs,accepted_spell=selection['damage_skill'],
          cast_serial=cast_serial,target_generation=target['generation'],receipts=receipts,
          service_actor_ids=service_actor_ids,policy=policy,rng=rng,catalog_data=catalog_data,now=now)
        quotes.append(q)
    return dict(context=ctx,receipt=receipt,quotes=quotes,selection=copy.deepcopy(selection),
                resources_consumed=False,rewards=None)

def apply_batch_quote(state,batch):
    """Pure all-target CAS: one stale target rejects the entire proposed batch."""
    if _context(state)!=batch.get('context'):raise WorldCombatRejected('stale_quote_scene')
    receipt=batch['receipt'];base=list(state.get('receipts',[]))
    if receipt in base:raise WorldCombatRejected('duplicate_cast')
    rows=batch.get('quotes')
    if not isinstance(rows,list) or len(rows)>255:raise WorldCombatRejected('invalid_area_target_count')
    seen=set();out=copy.deepcopy(state);deaths=[]
    for q in rows:
        if q.get('context')!=batch['context'] or q.get('receipt')!=receipt:raise WorldCombatRejected('area_quote_identity_mismatch')
        if q['target'] in seen:raise WorldCombatRejected('duplicate_area_target')
        seen.add(q['target']);out['receipts']=list(base)
        out,new=_apply_quote_to_draft(out,q);deaths.extend(new)
    out['receipts']=[*base,receipt]
    return out,deaths
