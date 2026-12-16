"""原范围技能的本地敌人和选中队友镜像共用一次实际命中事件。

LOCAL：原伤害时刻的目标集/命中随机结果确定人数倍率。本地HP及远端
已防御伤害请求同Store提交；远端本体按原代次消费请求，不重复暴击防御。
"""
from native_dungeon_damage import damage_row, damage_events
from dataclasses import replace
import copy,time,math
from contextlib import contextmanager
from native_career_image_remote import RemoteTarget,facts as remote_facts
from native_career_image_owner import _hash
import native_career_phase_bridge as bridge
from native_career_phase_sources import caster as source_caster,can_damage
from native_career_image_self_area import OwnedTarget

POLICY='LOCAL original impact target-set and hit-count;local HP plus remote defended quote in one attacker Store'
KEY='remote_image_area_receipts'


@contextmanager
def geometry(e,phase):
    if getattr(e,'_remote_image_geometry_phase',None)is not None:raise ValueError('Remote mixed geometry already resolving')
    e._remote_image_geometry_phase=phase
    try:yield
    finally:e._remote_image_geometry_phase=None


def local_context(context,target):
    out=copy.deepcopy(context)
    for key in('remote_image_token','target_is_owned_image','target_is_remote_image','remote_image_policy','career_image_selection','client_selected_image'):
        out.pop(key,None)
    out.update(target=target.actor,target_generation=target.generation,target_position=target.physical,
               target_powers={0:tuple(target.before['hp']),3:tuple(target.before['dingli'])},
               distance=math.dist(context['position'][:3],target.physical[:3]),
               distance_cm=math.dist(context['position'][:3],target.physical[:3]))
    return out


def rebase(plan,hp,*,hp_floor=0):
    """原实际命中已算完；接收方只按当前同代HP扣既定伤害，不再抽签。"""
    out=copy.deepcopy(plan);remaining=hp[0];total=0
    for hit in out['hits']:
        amount=min(max(0,remaining-hp_floor),hit['damage']);remaining-=amount;total+=amount
        hit.update(damage=amount,new_hp=remaining)
    out.update(expected_hp=tuple(hp),new_hp=(remaining,hp[1]),damage=total,killed=remaining==0)
    out['feedback'].update(event37=damage_events(out['target'],out['hits']),
        power_sync=dict(actor=out['target'],powers={0:out['new_hp']}),unit_dead_actor=out['target']if out['killed']else None)
    return out


def acknowledged_plan(p,ack):
    if p.offer.get('transfer_kind')not in('mixed_area','sister_coattack'):
        if ack['plan']!=p.result:raise ValueError('Receiver ACK changed original damage plan')
    elif ack['plan']!=rebase(p.result,ack['plan']['expected_hp'],hp_floor=ack['hp_floor']):
        raise ValueError('Mixed area receiver changed original fixed impact result')
    return copy.deepcopy(ack['plan'])


def prepare(owner,e,raw,phase,row,context,remote,state,changes,visual,rng_before,worker,packets,*,automatic=False,motion=None):
    if not can_damage(e,row):return None
    import native_career_area_owner as area
    from world_mob_combat import _mob,_context,apply_quote
    from native_career_image_transfer import _quote,Pending,_SEAL,_signature,OUT
    from native_career_mechanic_state import profile_fingerprint
    from native_career_image_damage import TOKEN,resolve
    if TOKEN in context:
        if(row['selection']['method'],row['selection']['modelType'])==(0,1):return None
        own=resolve(owner,e,context);context=copy.deepcopy(context);context.pop(TOKEN)
        context.update(locked_selected_target=own.target.actor,target=own.actor)
    mixed_context=dict(context,_remote_image_geometry=True,_remote_image_include_local=True,_remote_image_all=True)
    from native_career_sister_image_coattack import guard_targets,guard_pending
    with geometry(e,phase):
        selection=area.select_targets(owner,e,raw,mixed_context)
        sisters=guard_targets(owner,e,phase,context)
    if selection is None:return None
    locals_=[t for t in selection.targets if type(t)not in(RemoteTarget,OwnedTarget)]
    owned_targets=[t for t in selection.targets if type(t)is OwnedTarget]
    remote_targets=[t for t in selection.targets if type(t)is RemoteTarget]
    if not sisters and(automatic and not(remote_targets or owned_targets)or not automatic and not(locals_ or owned_targets)and len(remote_targets)<=1):return None
    receipt=selection.receipt
    if receipt in (e.state or{}).get('status',{}).get(KEY,()):raise ValueError('Original mixed area local stage already committed')
    count=len(selection.targets);last=None
    for attempt in range(3):
        rng=copy.deepcopy(owner.rng);rng.setstate(rng_before)
        last=None;builder=None;quotes=[];own_quotes=[];remote_quotes=[];world=None if context['private']else copy.deepcopy(owner.state)
        facts=dict(target_count=count,target_player_count=0,player_target_count=0,primary_area_geometry=selection.source_geometry,
                   target_count_origin=POLICY)
        for t in locals_:
            ctx=local_context(context,t)
            last=bridge.prepare(owner,e,phase,row,ctx,state,changes,builder=builder,rng=rng,fact_overrides=facts)
            builder=last.builder
            if context['private']:caster=owner._player(context['position']);npc=owner._npc(t.node)
            else:
                caster=owner._caster(owner._sample())
                npc=e.modify_combatant(_mob(world['mobs'][t.actor],_context(world),generation=t.generation,service_actor_ids=owner.c.npcs.by_actor))
            caster,_,_=source_caster(e,caster,row)
            plan=bridge.quote_player(last,last.quote_owner,row['id'],caster,npc,root=phase['root'],context=last.facts,
                policy='offline-dungeon-combat-v1',rng=rng,aggregate_combo=False,**bridge.quote_arguments(last))
            q=dict(context=dict(owner=e.actor,map_id=context['scope'][1],scene=context['scope'][2])if context['private']else _context(world),
                receipt=receipt+':local:'+str(t.actor),cast_serial=selection.cast.get('serial'),request_flow=phase['flow'],
                target=t.actor,template_id=t.before.get('template_id'),generation=t.generation,expected_position=t.physical,
                damage_plan=plan,death_token=f'{context["scope"][2]}:{t.actor}:{t.generation}'if plan['killed']else None)
            quotes.append(q)
            if world is not None:
                if plan.get('actual_sister_source'):
                    from native_career_sister_combat import apply_source_world
                    world,_=apply_source_world(last,world,q)
                else:world,_=apply_quote(world,q)
            bridge.resolved_hit(last,plan,sequence_complete=phase.get('last')is True)
        for t in owned_targets:
            subject=t.selection.target;prior=next((q['damage_plan']for q in reversed(quotes)if q['target']==subject.actor),None)
            hp=tuple(prior['new_hp']if prior else subject.before['hp']);dp=tuple(prior['new_dingli']if prior else subject.before['dingli'])
            if hp[0]<=0:continue
            from native_career_image_self_area import quote as own_quote
            current,plan=own_quote(owner,e,phase,row,context,t,hp,dp,state,changes,builder,rng,facts)
            builder=current.builder
            if last is None:last=current
            # 只改变共享HP，subject仍为原登记NPC；显示和命中收益保留独立镜像RID。
            pool=copy.deepcopy(plan);pool['target']=subject.actor
            q=dict(context=dict(owner=e.actor,map_id=context['scope'][1],scene=context['scope'][2])if context['private']else _context(world),
                receipt=receipt+':own:'+str(t.actor),cast_serial=selection.cast.get('serial'),request_flow=phase['flow'],
                target=subject.actor,template_id=subject.before.get('template_id'),generation=subject.generation,
                expected_position=subject.physical,damage_plan=pool,
                death_token=f'{context["scope"][2]}:{subject.actor}:{subject.generation}'if plan['killed']else None,
                own_area_image=t.actor)
            quotes.append(q);own_quotes.append((t,current,plan))
            if world is not None:world,_=apply_quote(world,q)
        if last is None:
            empty=copy.deepcopy(context);empty.update(target=None,target_powers={},distance=0,distance_cm=0)
            for name in('remote_image_token','target_is_owned_image','target_is_remote_image','target_position','target_generation'):
                empty.pop(name,None)
            last=bridge.prepare(owner,e,phase,row,empty,state,changes,rng=rng,fact_overrides=facts)
            builder=last.builder
        for remote_hit in remote_targets:
            # 远端只预先计算，不提前触发远端hit；其收益仍由真实源Store回执确认。
            remote_builder=copy.copy(builder)
            for name in('source','state','context','original','powers','actions','events','modifiers'):
                setattr(remote_builder,name,copy.deepcopy(getattr(builder,name)))
            remote=remote_hit.selection;remote_context=remote_facts(remote,context)
            remote_plan,drinking,_=_quote(owner,e,phase,row,remote_context,remote,state,changes,rng=rng,
                                        fact_overrides=facts,builder=remote_builder)
            remote_quotes.append((remote,remote_plan,drinking))
        actual=sum(any(hit['hit']for hit in q['damage_plan']['hits'])for q in quotes)
        actual+=sum(any(hit['hit']for hit in plan['hits'])for _,plan,_ in remote_quotes)
        if actual==count:break
        count=actual
    else:raise ValueError('Original mixed area hit-count did not converge')
    pendings=[]
    for remote,remote_plan,drinking in remote_quotes:
        from native_career_sister_image import validate_result as validate_sister_result
        validate_sister_result(e,phase,remote_plan)
        source=remote.offer
        key='remote-area:'+_hash((e.actor,owner.c.session_nonce,remote.key,receipt))
        offer=dict(key=key,transfer_kind='mixed_area',area_facts=facts,attacker=e.actor,attacker_scope=context['scope'],
            attacker_generation=id(e),attacker_profile=profile_fingerprint(e.profile),source_lease=source['source_lease'],
            source_scope=source['source_scope'],source_generation=source['source_generation'],image=source['actor'],
            image_identity=source['identity'],subject=source['subject'],subject_generation=source['subject_generation'],
            subject_identity=source['subject_identity'],combat_revision=source['combat_revision'],source_root=source['source_root'],
            root=phase['root'],skill=row['id'],flow=phase['flow'],generation=phase['generation'],ordinal=phase['ordinal'],
            expected_hp=tuple(remote_plan['expected_hp']),new_hp=tuple(remote_plan['new_hp']),damage=remote_plan['damage'],
            plan=copy.deepcopy(remote_plan),origin=tuple(context['position']),created=e.clock(),
            until=min(source['until'],phase['expires']),policy=POLICY)
        pending=Pending(_SEAL,owner,e,phase,raw,remote,row,remote_plan,drinking,offer,'')
        pending=replace(pending,signature=_signature(pending))
        pendings.append(pending)
        last.builder.state.setdefault('status',{}).setdefault(OUT,{})[key]=offer
        from native_career_sister_image_coattack import companions
        for child in companions(pending):
            pendings.append(child)
            last.builder.state['status'][OUT][child.offer['key']]=child.offer
    for target in sisters:
        pending=guard_pending(last,row,target,receipt)
        if pending is not None:
            pendings.append(pending)
            last.builder.state.setdefault('status',{}).setdefault(OUT,{})[pending.offer['key']]=pending.offer
    status=last.builder.state.setdefault('status',{});status[KEY]=[*status.get(KEY,()),receipt][-256:]
    draft=copy.deepcopy(owner.store.state);dead=[]
    for index,pair in changes.items():
        if index in(0,1,4):draft.powers[index]=tuple(pair)
    if context['private']:
        import dungeon_journal
        ins=draft.travel['instance']
        for q in quotes:
            plan=q['damage_plan'];actor=q['target']
            if tuple(ins['hp'][str(actor)])!=tuple(plan['expected_hp']):raise ValueError('Original mixed local HP CAS changed')
            ins['hp'][str(actor)]=list(plan['new_hp'])
            if plan['killed']:
                from native_dungeon_units import target,prepare_death
                prepare_death(owner,draft,target(owner,actor),rng);dead.append(actor)
        ins['casts']=[*ins['casts'],receipt][-256:]
    else:world['receipts']=[*world['receipts'],receipt][-512:]
    prepared=bridge.finish(last,state,last.facts,quotes[-1]['damage_plan']if quotes else None,changes,draft,world_draft=world,
        allocator_start=worker.serial,primary_deaths=tuple(dead),resolved=True,primary_quotes=tuple(quotes),motion=motion)
    from native_career_image_self_area import prepare_image
    prepared=prepare_image(prepared,owned_targets,own_quotes)
    with geometry(e,phase):area.validate(selection)
    from native_dungeon_packets import append_damage_feedback,build_unit_powers,build_unit_dead
    feedback_caster=e.actor
    if quotes and quotes[0]['damage_plan'].get('actual_sister_source'):
        from native_career_sister_combat import source_visual
        visual=source_visual(owner,e,phase,visual,last.facts);feedback_caster=quotes[0]['damage_plan']['caster']
    damages=[damage_row(q['target'],q['damage_plan'])
             for q in quotes if q['damage_plan']['damage']]
    if own_quotes:
        from native_career_image_self_area import feedback as own_feedback
        feedback=own_feedback(visual,quotes,owned_targets,actor=e.actor,skill=row['id'],flow=phase['flow'])
    else:feedback=append_damage_feedback(visual,damages,caster=feedback_caster,skill_id=row['id'],request_flow=phase['flow'])if damages else visual
    remote_visual=visual
    if any(p.result.get('actual_remote_sister')for p in pendings):
        from native_career_sister_image import visual as sister_visual
        remote_visual=sister_visual(e,phase,remote_facts(pendings[0].selection,context),visual)
    if context['private']:owner._commit(prepared.store)
    else:owner.store._commit(prepared.store)
    result=bridge.installed(prepared);e.state=result['state']
    from native_career_image_subject_rebind import prepare_world_install,after_world_install
    rebind=None
    if context['private']and quotes:
        from native_dungeon_units import install_hits
        packets.extend(install_hits(owner,quotes,derived=result['quotes'],effects=prepared.action))
        packets.extend(build_unit_dead(actor,timestamp=int(time.time()))for actor in dead)
    elif not context['private']:
        rebind=prepare_world_install(owner,e,result['world'],source=prepared)
        if quotes or result['quotes']:
            from native_career_image_self_area import install_quotes
            packets.extend(owner._install_hit(result['world'],[*install_quotes(quotes),*result['quotes']],(phase['root'],phase['flow']),
                           dict(selection.cast,entry_controller=id(e)),dict(skill_id=row['id']))or[])
        else:owner.state=result['world']
        for q in quotes:
            packets.append(build_unit_powers(q['target'],hp=owner.state['mobs'][q['target']]['hp'],dingli=owner.state['mobs'][q['target']]['dingli']))
            if q['damage_plan']['killed']:packets.append(build_unit_dead(q['target'],timestamp=int(time.time())))
    after_world_install(rebind)
    owner.c.active[1].bag.effect_handler.powers.update(prepared.changes)
    if prepared.changes:packets.append(build_unit_powers(e.actor,powers=prepared.changes))
    packets.extend(result['packets'])
    if pendings:
        e._remote_image_pending=pendings[0];e._remote_image_queue=tuple(pendings[1:])
        e._remote_image_retry=dict(raw=raw,rng_before=rng_before,visual=remote_visual)
        owner.c.team.refresh_effects()
    else:
        phase['done']=True
        if phase['last']:selection.cast['hit']=True
    from native_dungeon_mechanics import action_committed as document_action_committed
    packets.extend(document_action_committed(owner))
    if selection.action_read is not None:
        if pendings:selection.action_read.record_mixed_area(phase,receipt)
        else:selection.action_read.record_phase(phase,receipt)
    owner.emit('remote_image_area_committed',root=phase['root'],skill=row['id'],flow=phase['flow'],
        local_targets=[q['target']for q in quotes],local_damage=[q['damage_plan']['damage']for q in quotes],
        hit_count=count,remote_requested=bool(pendings),remote_targets=[p.offer['image']for p in pendings],policy=POLICY)
    if own_quotes:owner.emit('own_image_area_committed',root=phase['root'],flow=phase['flow'],image_damage=[p['damage']for _,_,p in own_quotes],
                            images=[t.actor for t,_,_ in own_quotes],hit_count=count)
    return [feedback,*packets]


def shared_quote(selection,target,context,row,state,changes,rng,count,quotes):
    """团长已为共享首领预约唯一的写入。镜像独立命中，只把防御后的伤害接到同一气血池。"""
    from native_career_image_transfer import _quote
    from native_longshou_party_combat import entry_target
    remote=target.selection
    offer=remote.offer
    subject=entry_target(selection.owner,offer['subject'])
    prior=next((q['damage_plan']for q in quotes if q['target']==subject.actor),None)
    hp=tuple(prior['new_hp']if prior else subject.before['hp'])
    dp=tuple(prior['new_dingli']if prior else subject.before['dingli'])
    if hp[0]<=0:return None
    facts=dict(target_count=count,target_player_count=0,player_target_count=0,
               primary_area_geometry=selection.source_geometry,target_count_origin=POLICY)
    plan,_,_=_quote(selection.owner,selection.controller,selection.phase,row,remote_facts(remote,context),
                    remote,state,changes,rng=rng,fact_overrides=facts)
    plan=rebase(plan,hp,hp_floor=offer['combat']['hp_floor'])
    plan.update(target=subject.actor,expected_dingli=dp,new_dingli=dp,dingli_damage=0,dingli_broken=False,hp_only=True)
    return dict(target=subject.actor,generation=subject.generation,shared_image=target.actor,
                receipt=selection.receipt+':image:'+str(target.actor),damage_plan=plan)


def automatic(owner,e,raw,phase,row,context,state,changes,visual,worker,packets,*,motion=None):
    cast=owner.casts.get((phase['root'],phase['flow']))
    if not cast or not(cast.get('remote_image_locks')or cast.get('own_image_lock'))or not can_damage(e,row):return None
    return prepare(owner,e,raw,phase,row,context,None,state,changes,visual,owner.rng.getstate(),worker,packets,
                   automatic=True,motion=motion)
