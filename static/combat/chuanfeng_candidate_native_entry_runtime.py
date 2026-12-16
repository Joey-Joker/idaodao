"""Socket-owner adapter for explicitly reconstructed career entry families.

Only original leaf coefficients enter the existing damage calculator. Entry
and phase Store proposals commit before owned transient statuses advance.
No hidden child is learned, no arbitrary client child becomes an authority.
"""
import copy,hashlib,math,struct,time
from dataclasses import replace
from native_entry_skills import POLICY,CONTROL,fields,damaging,healing
from native_dungeon_damage import quote_player_attack,catalog_from_profile,DamageRejected
from native_dungeon_packets import append_damage_feedback,build_unit_powers,build_unit_dead,build_npc_stop
from native_skill_cooldowns import binding as cd_binding,build_skill_cooldown
from skill_support import build_cast_failure
import dungeon_journal

def controller(r):
    active=getattr(r.c,'active',())or[]
    return getattr(active[0],'entry_skills',None)if active else None
def _snapshot(r,request):
    e=controller(r)
    if e is None or e.actor!=r.mall.actor or r.c.profile['id']!=e.profile['id']or not r.c.scene_ready:raise ValueError('entry_role_scene_unavailable')
    if not request.get('observe_only')and not e.handles(request['spell']):raise ValueError('entry_not_learned')
    if r.store.state.powers[0][0]<=0:raise ValueError('player_dead')
    private=r.active();ctx=r.context if private else None
    if r.context and not private:raise ValueError('entry_instance_loading')
    location=r.store.state.travel.get('location')or{}
    mid=ctx['map_id']if ctx else location.get('map_id');scene=r.c.npcs.scene
    if not mid:raise ValueError('entry_map_unavailable')
    native=r.terrain.player_sample(scene,r.mall.actor,mid)if r.terrain else None
    if not native:raise ValueError('fresh_native_position_unavailable')
    b=r.boss if private else None;target=b['actor']if b and b['hp'][0]>0 else None
    if r.intros and b and r.intros.blocked(b['row']['boss_id']):raise ValueError('boss_introduction')
    if request.get('target')and target and request['target']!=target:raise ValueError('foreign_selected_target')
    powers=copy.deepcopy(r.effect.powers);powers.update(r.store.state.powers)
    physical=tuple(native['physical_position'])+(native['position'][3],)
    context=dict(scope=(r.mall.actor,mid,scene,ctx['id']if ctx else 0),powers=powers,target=target,target_is_player=False,target_is_boss=bool(b),
        distance=math.dist(physical[:3],b['physical'][:3])if target else 0,position=physical,
        battle=bool(b and b.get('aggro')),private=private)
    if e.common and e.common_entries:context['equipment']=e.common.equipment_snapshot(r.store.state)
    context['native_status']=copy.deepcopy(native.get('native_status',{}))
    facts=getattr(r.c,'skill_facts',None)
    if facts is not None:
        context['native_grounded']=facts.grounded(context['scope'],native)
        if hasattr(facts,'height'):context['native_height']=facts.height(context['scope'],native)
    return context
def _metadata(e,spell):
    row=e.row(spell);cd=row.get('cdLength',0);mp=row.get('costMP',0)
    if type(cd)not in(int,float)or not math.isfinite(cd)or cd<0:raise ValueError('Original cooldown invalid')
    if type(mp)is not int or mp<0:raise ValueError('Original MP cost invalid')
    return mp,int(min(2**31-1,cd))
def authority(r,action,proposal):
    world=getattr(r.c,'world_mobs',None)
    if r.context is None and world is not None and world.active():
        from native_entry_world import authority as world_authority
        return world_authority(world,action,proposal)
    e=controller(r)
    if action=='snapshot':return _snapshot(r,proposal)
    if action!='commit'or e is None:raise ValueError('Invalid entry authority action')
    sid=proposal['spell'];flow=proposal['flow'];key=(sid,flow)
    context=_snapshot(r,dict(spell=sid,flow=flow,target=0))
    if context['scope']!=proposal['scope']:raise ValueError('Entry scope changed before commit')
    for index in proposal['costs']:
        if tuple(context['powers'].get(index,()))!=tuple(proposal['expected_powers'].get(index,())):raise ValueError('Entry resource changed before commit')
    # Revalidate current resource pairs,MP/CD and expected controller version.
    mp,cd=_metadata(e,sid);now=r.clock()
    if now<r.cooldowns.get(r._cd_key(sid),0):raise ValueError('cooldown')
    old=e.pending
    if old and old['plan']['spell']==sid and now<old['next_at']:
        from native_roll_completion import completed_single_roll
        if not completed_single_roll(e,r):raise ValueError('offline_action_hold')
    cast=r.casts.get(key)
    if cast and(cast['accepted']or cast['charged']):raise ValueError('entry_flow_already_accepted')
    if not cast:
        cast=dict(request=dict(selected_target_id=0,target_raw='',target_type=3,caster_direction=proposal['direction']),charged=False,hit=False,accepted=False)
        r.casts[key]=cast
    prefix=hashlib.sha256(repr((proposal['scope'],sid,flow,proposal['generation'])).encode()).hexdigest()
    receipt='entry:'+prefix+':cost';private=context['private']
    if private and receipt in r.context['casts']:raise ValueError('entry_cost_receipt_duplicate')
    proposed=copy.deepcopy(r.store.state);changes=copy.deepcopy(proposal['costs'])
    current,maximum=proposed.powers[1]
    # Compiled Mana costs and original costMP share a single proposal.
    current=changes.get(1,(current,maximum))[0]
    if current<mp:raise ValueError('insufficient_mp')
    if mp:changes[1]=(current-mp,maximum)
    for index,pair in changes.items():
        if index in(0,1,4):proposed.powers[index]=tuple(pair)
    if private:proposed.travel['instance']['casts']=(proposed.travel['instance']['casts']+[receipt])[-256:]
    packets=[build_unit_powers(r.mall.actor,powers=changes)]if changes else[]
    binding=cd_binding(sid)
    if cd and binding:packets.append(build_skill_cooldown(binding,total_ms=cd))
    resets=[]
    for reset in proposal.get('common_cooldown_resets',[]):
        if(sid!=1105013 or r.c.profile['id']!=3 or reset.get('skill_group')!=13121001
            or reset.get('operation')!='Replace'or type(reset.get('value'))is not int or reset['value']!=0
            or reset.get('source_skill')!=1105013):raise ValueError('Unproved original Common cooldown reset')
        target_binding=cd_binding(13121001);resets.append((13121001,target_binding))
        if target_binding:packets.append(build_skill_cooldown(target_binding,total_ms=0,remaining_ms=0))
    try:
        if private or any(index in(0,1,4)for index in changes):r._commit(proposed)
    except (ValueError,OSError):r.casts.pop(key,None);raise
    # Custom0 is an existing non-saved career pool. Virtual named atoms and
    # buffs are scene transient;none is silently assigned a guessed wire ID.
    r.effect.powers.update(changes);r._cancel_followups('career_entry',except_key=key)
    scope=dict(actor=r.mall.actor,scene=context['scope'][2],map_id=context['scope'][1],instance=context['scope'][3],boss=context['target'])
    cast.update(accepted=True,charged=True,hit=False,entry_controller=id(e),entry_generation=proposal['generation'],entry_scope=scope,
        entry_prefix=prefix,instance=r.instance,scene=r.scene)
    r.cooldowns[r._cd_key(sid)]=now+cd/1000
    if binding and cd:r.active_cd_bindings[binding['cd_id']]=binding
    for group,target_binding in resets:
        r.cooldowns.pop(r._cd_key(group),None)
        if target_binding:r.active_cd_bindings.pop(target_binding['cd_id'],None)
    r.emit('career_entry_cost_committed',spell=sid,flow=flow,policy=POLICY,changes=changes,receipt=receipt if private else None)
    return dict(scope),packets

def owns_visual(r,packet):
    e=controller(r)
    return bool(e and len(packet)>=24 and int.from_bytes(packet[4:8],'big')==0x15f and int.from_bytes(packet[16:24],'big')==e.actor and packet in e.issued)
def accept(r,packet):
    e=controller(r)
    if e is None or not owns_visual(r,packet):return None
    phase=e.authorize(packet)
    if phase is None:return []
    key=(phase['root'],phase['flow']);cast=r.casts.get(key)
    if not cast or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=phase['generation']:return []
    try:context=_snapshot(r,dict(spell=key[0],flow=key[1],target=cast['entry_scope']['boss']or 0))
    except ValueError:e.cancel('scope_unavailable');cast['hit']=True;return []
    actual=dict(actor=e.actor,map_id=context['scope'][1],scene=context['scope'][2],instance=context['scope'][3],boss=context['target'])
    if actual!=cast['entry_scope']:e.cancel('scope_changed');cast['hit']=True;return []
    if phase['kind']!='default':return [packet]
    receipt='entry:'+cast['entry_prefix']+f':{phase["ordinal"]}:{phase["skill"]}'
    if phase.get('done')or context['private']and receipt in r.context['casts']:return []
    context['_chuanfeng_phase_receipt']=receipt
    from native_entry_motion import prepare as prepare_motion,committed as committed_motion
    motion=prepare_motion(r,packet,phase,context)
    if motion and motion.get('pending'):return []
    visual=motion['packet']if motion else packet
    row=e.stage_row(key[0],phase['skill']);state=e.fresh_state(context['scope']);status_packets=[];changes={};reason=None
    reason=e.range_reason(key[0],row,context)
    try:
        if reason is None and phase['skill']!=key[0]:
            e.check(row,state,context);_,changes=e.operations(row,'CostExtraFunc',state,context,status_packets)
            _,extra=e.operations(row,'LogicFunc',state,context,status_packets);changes.update(extra)
    except ValueError as exc:reason=str(exc)
    plan=None;b=r.boss if context['private']else None;reply=visual
    if reason is None and b and damaging(row):
        try:
            caster=r._player(context['position']);data=copy.deepcopy(caster.skill_catalog)
            from native_dungeon_damage import _raw_node
            data['nodes'][str(row['id'])]=_raw_node(row)
            # The exact selected leaf is quoted,never the entry's full graph.
            caster=replace(caster,learned_skills=(*caster.learned_skills,row['id']),skill_catalog=data)
            npc=r._npc()
            if b.get('step'):
                step=b['step'];ratio=max(0,min(1,(r.clock()-step['begin'])/(step['end_at']-step['begin'])))
                npc=replace(npc,position=tuple(step['start'][i]+(step['end'][i]-step['start'][i])*ratio for i in range(3))+(step['start'][3],))
            plan=quote_player_attack(row['id'],caster,npc,policy='offline-dungeon-combat-v1',rng=r.rng,aggregate_combo=False)
            if plan['damage']:reply=append_damage_feedback(visual,[(b['actor'],plan['damage'],plan['new_hp'][0],int(any(h['critical']for h in plan['hits'])))])
        except DamageRejected as exc:reason=exc.code
    proposed=copy.deepcopy(r.store.state)
    if reason:
        state=e.fresh_state(context['scope']);status_packets=[];changes={};plan=None
    else:
        from native_entry_effects import apply
        apply(e,r.c.profile,key[0],row,state,context,plan,status_packets,changes,now=r.clock())
        if motion and motion.get('issued_motion'):
            state['air_until']=r.clock()+motion.get('air_seconds',0)
            if motion.get('air_seconds',0)>0:state['status']['owned_air_geometry']=True
    from native_entry_motion import clear_failed_air_state
    clear_failed_air_state(r,phase,motion,state,status_packets)
    for index,pair in changes.items():
        if index in(0,1,4):proposed.powers[index]=tuple(pair)
    if plan:
        ctx=proposed.travel['instance']
        if ctx['hp'].get(str(b['actor']))!=list(plan['expected_hp']):raise ValueError('Entry phase HP CAS')
        ctx['hp'][str(b['actor'])]=list(plan['new_hp'])
        if plan['killed']:
            ctx['dead'].append(b['actor']);final=r.index==len(r.rows)-1
            if final:ctx['phase']='complete'
            loot=r.reward_provider(ctx['map_id'],b['row']['boss_id'],r.rng);dungeon_journal.death(proposed,r.instance,ctx['map_id'],b['row']['boss_id'],loot,final=final)
    if context['private']:proposed.travel['instance']['casts']=(proposed.travel['instance']['casts']+[receipt])[-256:]
    # Even a whiff gets one phase receipt;retry after a failed commit is safe.
    if context['private']or any(i in(0,1,4)for i in changes):r._commit(proposed)
    e.state=state;r.effect.powers.update(changes);phase['done']=True
    if motion:committed_motion(r,phase,motion)
    result=[reply,*status_packets]
    if b and e.controlled(b['actor']):
        b['aggro']=True
        if b.get('step'):
            step=b['step'];ratio=max(0,min(1,(r.clock()-step['begin'])/(step['end_at']-step['begin'])))
            end=step['wire_end'];start=b['wire'];b['wire']=tuple(round(start[i]+(end[i]-start[i])*ratio)for i in range(3))+(start[3],)
            b['physical']=tuple(step['start'][i]+(step['end'][i]-step['start'][i])*ratio for i in range(3))+(start[3],);b['step']=None
            result.append(build_npc_stop(b['actor'],b['wire'],0.))
        if r.pending_height and r.pending_height['kind']=='move':r.pending_height=None
    if changes:result.append(build_unit_powers(e.actor,powers=changes))
    if plan:
        b['hp']=tuple(plan['new_hp']);b['dingli']=tuple(plan['new_dingli']);b['aggro']=True
        result.append(build_unit_powers(b['actor'],hp=b['hp'],dingli=b['dingli']))
        if r.wudu_tracking:result.extend(r.wudu_tracking.after_hit(key[0],plan))
        r.emit('dungeon_player_hit',instance=r.instance,stage=r.index+1,spell=key[0],resolved=row['id'],damage=plan['damage'],hp=b['hp'],policy=POLICY)
        if plan['killed']:
            result.append(build_unit_dead(b['actor'],timestamp=int(time.time())));r.next_stage=r.clock()+3;e.cancel('boss_defeated');cast['hit']=True
    if phase['last']:cast['hit']=True
    r.emit('career_entry_phase_committed',root=key[0],skill=row['id'],flow=key[1],ordinal=phase['ordinal'],reason=reason,receipt=receipt if context['private']else None,policy=POLICY)
    return result
