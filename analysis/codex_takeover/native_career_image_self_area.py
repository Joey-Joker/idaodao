"""自己的已交付接玉镜像是独立范围目标，本体HP由原Store顺序共受。

LOCAL同事件先结算真实NPC，再结算独立镜像；继承本体剩余HP/防御，
镜像仅转移HP，定力和控制不反射。原伤害算法、命中随机数与人数保持。
"""
from native_dungeon_damage import damage_row
from dataclasses import dataclass,replace
from contextlib import contextmanager
import copy,struct
from native_career_image_owner import ImageOwner,NS
import native_career_image_damage as original

TOKEN='own_area_image';POLICY='LOCAL actual owned mirror in original area;NPC first then mirror shared HP;no DP/control reflection'


@dataclass(frozen=True)
class OwnedTarget:
    registry:object
    actor:int
    node:object
    generation:int
    before:dict
    physical:tuple
    wire:tuple
    selection:object


def select(owner,e,actor):
    image=getattr(owner.c,'career_image_owner',None)
    if type(image)is not ImageOwner or image.owner is not owner or image.e is not e:return None
    row=(e.state or{}).get(NS,{}).get('entities',{}).get('jieyu')
    if not row or row['actor']!=actor or row['phase']!='active'or e.clock()>=row['until']:return None
    if not image.augment(dict(scope=image.scope),purpose='jieyu').get('image'):return None
    return original.select(image,actor,attacker=e.actor)


def target(registry,actor):
    p=select(registry.owner,registry.controller,actor)
    if p is None:return None
    before=dict(copy.deepcopy(p.target.before),actor=actor,owned_area_image=True)
    active=getattr(registry.controller,'_own_area_projection',None)
    if active and active[0].actor==actor:
        before.update(hp=active[1],dingli=active[2])
    return OwnedTarget(registry,actor,p,p.target.generation,before,tuple(p.image['physical']),tuple(p.image['wire']),p)


def lock_candidates(owner,e,cast):
    if e is None or e.profile.get('_description_semantics_enabled')is not True:return
    image=getattr(owner.c,'career_image_owner',None)
    if type(image)is not ImageOwner or image.owner is not owner or image.e is not e:return
    for value in image.augment(dict(scope=image.scope),purpose='jieyu').get('images',()):
        if value['purpose']!='jieyu':continue
        p=select(owner,e,value['actor'])
        if p is None:continue
        cast['own_image_lock']=(p.actor,p.image['parent_cast'],p.target.actor,p.target.generation)
        if 'generation_map'in cast:cast['generation_map'][p.actor]=p.target.generation


def geometry_targets(registry,cast):
    lock=cast.get('own_image_lock')
    if not lock:return ()
    value=target(registry,lock[0])
    if value is None:return ()
    p=value.selection
    return (value,)if(p.actor,p.image['parent_cast'],p.target.actor,p.target.generation)==lock else()


@contextmanager
def projection(e,t,hp,dp):
    original.validate(t.selection)
    if getattr(e,'_own_area_projection',None)is not None:raise ValueError('Owned mirror area projection already active')
    e._own_area_projection=(t,tuple(hp),tuple(dp))
    try:yield
    finally:e._own_area_projection=None


def context(t,value):
    out=copy.deepcopy(value)
    out.pop(original.TOKEN,None);out.pop('remote_image_token',None)
    out.update(target=t.actor,target_position=t.physical,target_generation=t.generation,target_powers={0:t.before['hp'],3:t.before['dingli']},
               target_is_owned_image=True,target_is_own_area_image=True,own_area_image=t.actor)
    return out


def filter_actions(owner,e,facts,actions):
    actor=facts.get(TOKEN)
    if actor is None:return None
    p=select(owner,e,actor)
    if p is None:raise ValueError('Actual owned area mirror retired')
    kinds={'control','control_request','target_status','target_status_request','target_status_change','target_debuff','debuff',
        'target_stat','target_stat_modifier','stat_lease','status','pull_target','target_displacement_request',
        'add_buff_request','clear_buff_request','dingli_damage_request','followup_damage','counter_attack',
        'owned_periodic_damage','owned_after_defense','owned_reflected_damage','soul_damage','internal_injury','delegate_mechanic'}
    accepted=[];deferred=[]
    for a in copy.deepcopy(actions):
        if a['kind']in kinds and a.get('target','self')in(actor,'hit','selected','area','nearby','EventTarget',None):
            deferred.append(dict(a,executed=False,reason='Own area mirror shares HP only;control/motion/additional source needs image owner'))
        else:accepted.append(a)
    return accepted,tuple(deferred)


def quote(owner,e,phase,row,base,t,hp,dp,state,changes,builder,rng,facts):
    from native_career_phase_sources import caster as source_caster
    import native_career_phase_bridge as bridge
    from world_mob_combat import _mob,_context
    p=t.selection
    with projection(e,t,hp,dp):
        c=context(t,base)
        current=bridge.prepare(owner,e,phase,row,c,state,changes,builder=builder,rng=rng,fact_overrides=facts)
        if base['private']:caster=owner._player(base['position']);npc=owner._npc(p.target.node)
        else:
            caster=owner._caster(owner._sample())
            npc=e.modify_combatant(_mob(p.target.before,_context(owner.state),generation=p.target.generation,service_actor_ids=owner.c.npcs.by_actor))
        npc=replace(npc,hp=hp[0],max_hp=hp[1],dingli=dp[0],max_dingli=dp[1],position=t.physical,rear_dingli_facing=None)
        caster,_,_=source_caster(e,caster,row);opts=bridge.quote_arguments(current)
        if opts.get('career_modifiers')is not None:opts['career_modifiers']=replace(opts['career_modifiers'],target=p.target.actor)
        if opts.get('event_modifiers')is not None:
            event=opts['event_modifiers'];opts['event_modifiers']=replace(event,identity=replace(event.identity,target=p.target.actor))
        numeric=replace(current,facts=dict(current.facts,target=p.target.actor))
        plan=bridge.quote_player(numeric,numeric.quote_owner,row['id'],caster,npc,root=phase['root'],context=numeric.facts,
            policy='offline-dungeon-combat-v1',rng=rng,aggregate_combo=False,owned_image=p,**opts)
        from native_career_image_transfer import _adapt_drinking
        plan=copy.deepcopy(plan);plan.update(target=t.actor,new_dingli=tuple(dp),dingli_damage=0,dingli_broken=False,
                                             actual_own_area_image=True,owned_subject=p.target.actor)
        hits=tuple(numeric.drinking_hits);current.drinking_hits.clear()
        import native_career_drinking_owner as drinking
        for h in hits:
            adapted=_adapt_drinking(h,t.actor);adapted=replace(adapted,result=copy.deepcopy(plan),signature='')
            current.drinking_hits.append(replace(adapted,signature=drinking._hit_hash(adapted)))
        start=len(current.builder.actions);bridge.resolved_hit(current,plan,sequence_complete=phase.get('last')is True)
        routed,deferred=filter_actions(owner,e,current.facts,current.builder.actions[start:])
        current.builder.actions[start:]=[*routed,*[dict(a,kind='own_image_effect_unexecuted')for a in deferred]]
        return current,plan


def prepare_image(commit,targets,quotes):
    if not targets:return commit
    image=targets[0].selection.owner;source=commit.action
    initial=commit.image
    state,b=image._base(initial.state if initial is not None else source.state)
    row=b['entities']['jieyu'];subject=row['subject'];private=bool(image.scope[3])
    if private:
        from native_dungeon_combat import retired_hp
        retired=retired_hp(source,commit.store)
        hp=tuple(retired[subject]if subject in retired else commit.store.travel['instance']['hp'][str(subject)])
    else:hp=tuple(source.after_world_state['mobs'][subject]['hp'])
    row.update(hp=hp,damage_hp_policy=POLICY)
    if hp[0]==0:row['phase']='cleanup'
    receipt='own-area:'+str(commit.phase.issued['root'])+':'+str(commit.phase.generation)+':'+str(commit.phase.issued['ordinal'])
    if receipt in b.get('damage_receipts',()):raise ValueError('Owned mirror area source already consumed')
    b['damage_receipts']=[*b.get('damage_receipts',()),receipt][-256:]
    from native_item_effects import build_power_sync
    packets=(*(initial.packets if initial is not None else()),build_power_sync(row['actor'],{0:hp}))
    changed=image._plan('area_hp',b,state,source=source,draft=commit.store,
        targets=[*(initial.targets if initial is not None else()),targets[0].selection.target],
        jobs=initial.jobs if initial is not None else(),packets=packets,
        handled=[dict(kind='owned_mirror_area_hp',source_root=commit.phase.issued['root'],target=subject,image=row['actor'],hp=hp,policy=POLICY)])
    image.validate_store_draft(changed,commit.store)
    return replace(commit,image=changed)


def feedback(visual,quotes,targets,*,actor,skill,flow):
    from native_dungeon_packets import append_damage_feedback,_cast_layout
    from native_items import response
    original_targets,count_at,end,tags=_cast_layout(visual)
    if 37 in tags:raise ValueError('Own mirror area requires original undecorated damage frame')
    target_ids=list(original_targets);events=bytearray();added=0;seen=set()
    owned={t.actor:t for t in targets};original_events=visual[count_at+1:end]
    for q in quotes:
        plan=q['damage_plan']
        if not plan['damage']:continue
        destination=q.get('shared_image',q.get('own_area_image',q['target']))
        if destination in seen:raise ValueError('One original area result per independent target')
        seen.add(destination)
        if 'shared_image' in q:
            from native_career_image_remote import validate as validate_remote
            remote=owned[destination].selection
            validate_remote(remote)
            if q['target']!=remote.offer['subject']:raise ValueError('Shared mirror feedback subject changed')
        elif destination in owned:
            original.validate(owned[destination].selection)
            if q['target']!=owned[destination].selection.target.actor:raise ValueError('Own area feedback subject changed')
        # 每行都经过原NPC codec校验。只把该已验证事件的目标索引改到独立镜像槽。
        encoded=append_damage_feedback(visual,[damage_row(q['target'],plan)],
                                       caster=actor,skill_id=skill,request_flow=flow)
        _,single_count,single_end,_=_cast_layout(encoded)
        addition=bytearray(encoded[single_count+1+len(original_events):single_end])
        if len(addition)not in(21,23)or addition[0]!=37:raise ValueError('Original HP event/kill suffix changed')
        if destination not in target_ids:target_ids.append(destination)
        index=target_ids.index(destination)+2;addition[1]=index
        if len(addition)==23:
            if addition[21]!=13:raise ValueError('Original death event changed')
            addition[22]=index;added+=1
        events.extend(addition);added+=1
    if not added:return visual
    if len(target_ids)>64 or len(tags)+added>255:raise ValueError('Own image area native target/event bound exceeded')
    body=(visual[12:32]+bytes([len(target_ids)])+b''.join(struct.pack('>Q',v)for v in target_ids)
          +visual[33+8*len(original_targets):count_at]+bytes([len(tags)+added])+original_events+events+visual[end:])
    return response(0x15f,body)


def install_quotes(quotes):
    """原World刷新/死亡拥有者对同一本体只安装一次，原两次命中报价仍保留。"""
    grouped=[];by_target={}
    for q in quotes:
        previous=by_target.get(q['target'])
        if 'own_area_image'not in q or previous is None:
            row=copy.deepcopy(q);grouped.append(row);by_target[q['target']]=row;continue
        first=previous['damage_plan'];last=q['damage_plan']
        if tuple(first['new_hp'])!=tuple(last['expected_hp']):raise ValueError('Shared own image HP quote order changed')
        first.update(new_hp=last['new_hp'],new_dingli=last['new_dingli'],damage=first['damage']+last['damage'],killed=last['killed'],
                     incoming_damage=first['incoming_damage']+last['incoming_damage'])
        first['hits'].extend(copy.deepcopy(last['hits']));previous['death_token']=q['death_token']
    return grouped
