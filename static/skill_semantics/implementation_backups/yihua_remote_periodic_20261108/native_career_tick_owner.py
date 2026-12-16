"""One due career tick on the existing Entry poll and combat owner's Store.

No timer, thread, new authority, independent save writer or missed-tick loop.
Resources/effects/quotes are detached until the owner's one successful write.
Unknown periodic coefficients/puppet/return requests remain explicit deferred.
"""
from dataclasses import dataclass,replace
import copy,hashlib,math,time
from native_career_mechanic_dispatch import Builder,module
from native_career_mechanic_state import NAMESPACE,profile_fingerprint
from native_career_mechanic_facts import augment
from native_career_target_registry import bind as bind_registry,within,selected,point
from native_career_state_patch import _freeze
from native_dungeon_packets import build_unit_powers,build_unit_dead
import native_career_action_owner as actions
import native_career_sequence as sequence

POLICY='offline-original-entry-poll-career-tick-v1';_SEAL=object();MIN_INTERVAL=.25

def _hash(value):return hashlib.sha256(repr(_freeze(value)).encode('utf8')).hexdigest()
def _now(e):
    value=e.clock()
    if type(value)not in(int,float)or not math.isfinite(value)or not 0<=value<2**53:
        raise ValueError('Career tick finite monotonic clock required')
    return value

def bind(owner,e,context=None):
    """Called by the original ready owner; never accepts a C2S target grant."""
    if e.profile.get('_description_semantics_enabled')is not True:return False
    if(owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile
       or owner.mall.actor!=e.actor or not owner.c.scene_ready or not owner.active()):
        raise ValueError('Career tick original ready owner required')
    if context is not None:
        bind_registry(owner,e,context)
        if e.scope is not None and e.scope!=context['scope']:raise ValueError('Career tick lifecycle scope reset required')
    e._career_tick_owner=owner
    return True

def _owner(e):
    cast=getattr(e,'_career_cast_owner',None);bound=getattr(e,'_career_tick_owner',None)
    for owner in(cast,bound):
        if(owner is not None and owner.c.active[0].entry_skills is e and owner.c.profile is e.profile
           and owner.mall.actor==e.actor and owner.active()):return owner
    return bound or cast

def can_poll(e):
    if e.profile.get('_description_semantics_enabled')is not True:return False
    owner=_owner(e)
    if owner is None:return False
    if(owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile
       or owner.mall.actor!=e.actor or not owner.c.scene_ready or not owner.active()):return False
    hp=owner.store.state.powers.get(0)
    if type(hp)not in(tuple,list)or len(hp)!=2 or hp[0]<=0:return False
    now=_now(e);last=getattr(e,'_career_tick_cursor',None)
    if not last or last['profile']!=profile_fingerprint(e.profile)or last['scope']!=e.scope:return True
    if now<last['at']:raise ValueError('Career tick owner clock moved backwards')
    if now>=last['at']+MIN_INTERVAL:
        from native_tianxiang_current_source import interruption_due as tianxiang_interruption_due
        if tianxiang_interruption_due(e):return True
        from native_changsheng_current_source import interruption_due as changsheng_interruption_due
        if changsheng_interruption_due(e):return True
        from native_tianxiang_team_source import due as tianxiang_team_due
        if tianxiang_team_due(owner,e,now):return True
        from native_wanxiang_team_source import due as wanxiang_team_due
        if wanxiang_team_due(owner,e,now):return True
        from native_career_image_transfer import due as remote_image_due
        if remote_image_due(owner,e,now):return True
    return now>=last['next_at']

def _active_cast(e):
    if e.pending and e.pending.get('valid')is True:
        p=e.pending['plan'];return p['spell'],p['flow']
    live=[p for p in e.issued.values()if p.get('generation')==e.generation and p.get('valid')is True
          and p.get('kind')=='default'and _now(e)<=p.get('expires',0)]
    return (live[-1]['root'],live[-1]['flow'])if live else(0,0)

def _snapshot(owner,e):
    if getattr(owner,'context',None):
        from native_entry_runtime import _snapshot as snapshot
        return snapshot(owner,dict(spell=0,flow=0,target=0,observe_only=True))
    from native_entry_world import snapshot
    from native_tianxiang_fusion import current as tianxiang_follow
    if e.profile['id']==7 and tianxiang_follow(e.state):return snapshot(owner,dict(spell=0,flow=0,target=0,observe_only=True))
    root,flow=_active_cast(e)
    try:return snapshot(owner,dict(spell=root,flow=flow,target=0,observe_only=True))
    except ValueError:
        # A selected target's death must not stop unrelated resource/lease
        # settlement. It is not replaced with another hostile or a player pool.
        return snapshot(owner,dict(spell=0,flow=0,target=0,observe_only=True))

def _facts(owner,e,context):
    registry=bind_registry(owner,e,context)
    if context.get('original_owned_sister_target')is True:
        context=dict(context,target=None,target_powers={},distance=0)
    if context.get('target') and selected(registry,context['target']).physical[3]!=context['position'][3]:
        # 周期回复及阵法继续结算；另一层的选中目标不参与本层周期事件。
        context=dict(context,target=None)
        context.pop('target_powers',None)
    now=_now(e);facts=augment(owner,e,context,root=0,flow=0,generation=e.generation,
        event_id='tick:'+str(math.floor(now/MIN_INTERVAL)),phase='tick',ordinal=0)
    facts['in_combat']=context.get('battle')if type(context.get('battle'))is bool else None
    facts['fact_origins']['battle']='existing combat owner snapshot; public selected-current-cast lifetime only'
    targets=within(registry,point(facts['position']),10000)
    views={str(t.actor):dict(actor=t.actor,generation=t.generation,target_generation=t.generation,
        alive=True,enemy=True,visible=True,position=t.physical,hp=tuple(t.before['hp']),
        target_is_boss=registry.private,target_is_player=False)for t in targets}
    facts.update(targets=views,owned_nearby_enemies=list(views.values()),owned_enemies_verified=True)
    from native_xueyi_landing_owner import facts as xueyi_landing_facts
    facts=xueyi_landing_facts(e,facts,registry)
    state=e.fresh_state(context['scope'])
    if e.profile['id']==4:
        # The candidate already declares25 per explicit LOCAL2s cadence. The
        # existing gameplay/poll owners contain no competing Jiqiao restorer.
        # Opt-in description semantics is also this local policy's gate.
        facts['jiqiao_restore_owner']='local'
        facts['fact_origins']['jiqiao_restore_owner']='LOCAL existing Tangmen candidate25/2s;one current due tick;not recovered original cadence'
    if e.profile['id']==6:facts['native_angry_stance']=e._buff(state,e.actor,110100,now)
    if e.profile['id']in(7,13):
        facts['native_healing_stance']=e._buff(state,e.actor,121180 if e.profile['id']==7 else 150011,now)
    # Consume only the actual, separately bound puppet owner snapshot; absence
    # stays unknown rather than pretending the owned puppet has disappeared.
    bridge=getattr(owner.c,'puppet_bridge',None)
    if bridge is not None:
        from native_career_puppet_bridge import PuppetBridge
        if type(bridge)is PuppetBridge and bridge.controller is e and bridge.scope==context['scope']:
            facts=bridge.augment(facts)
    from native_career_tangmen_channels import tick_facts as tangmen_tick
    from native_changsheng_primary_balance import facts as changsheng_primary_facts
    facts=changsheng_primary_facts(e,facts)
    from native_tianxiang_current_source import facts as tianxiang_current_facts
    facts=tianxiang_current_facts(e,facts)
    return tangmen_tick(e,facts),registry

def _defer(action,reason):return dict(copy.deepcopy(action),executed=False,reason=reason)

def _route(e,batch,facts,registry):
    """Narrow common aliases; no raw defended amount becomes HP subtraction."""
    routed=[];deferred=[];learned=e.profile.get('skills',())
    for original in batch.actions:
        a=copy.deepcopy(original)
        from native_tangmen_followups import claim as tangmen_followup_claim
        if tangmen_followup_claim(e,a,facts):continue
        from native_career_tangmen_channels import route_action as tangmen_action
        a=tangmen_action(e,a,facts)
        from native_changsheng_primary_balance import claim as changsheng_primary_claim
        if changsheng_primary_claim(e,a,facts):continue
        from native_career_periodic_owner import claim as periodic_claim
        if periodic_claim(e,a,facts):continue
        from native_career_umbrella_channel import claim as umbrella_channel_claim
        if umbrella_channel_claim(e,a,facts):continue
        from native_shaolin_array_owner import claim as shaolin_array_claim
        if shaolin_array_claim(e,a,facts):continue
        from native_taibai_return_owner import claim as taibai_return_claim
        if taibai_return_claim(e,a,facts):continue
        kind=a['kind'];root=a.get('source_root')
        if root not in learned:
            cause=a.get('cause_skill',a.get('original_source_root'))
            if cause in learned:a['source_root']=root=cause
            elif kind=='cooldown_set'and a.get('skill')in learned:a['source_root']=root=a['skill']
            else:
                deferred.append(_defer(a,'Tick action has no explicit learned causal source;not substituted with arbitrary root'))
                continue
        if kind in actions.DAMAGE and a.get('target_generation')is not None:
            try:
                target=selected(registry,a.get('target',facts.get('target')))
                if target.generation!=a['target_generation']:raise ValueError('Periodic bound target generation changed')
            except ValueError as exc:deferred.append(_defer(a,str(exc)));continue
        if kind=='cooldown_set':
            ms=a.get('milliseconds')
            if type(ms)is not int or not 0<=ms<=86400000 or a.get('from_now')is not True:
                deferred.append(_defer(a,'Exact from-now integer milliseconds required for cooldown_set'));continue
            a.update(kind='set_cooldown',total_ms=ms);routed.append(a)
        elif kind=='conditional_stat_buff':
            seconds=a.get('refresh_seconds')
            values={k:v for k,v in a.items()if k in('external_attack_multiplier','internal_attack_multiplier','speed_multiplier','crit_add')}
            if type(seconds)not in(int,float)or not 0<seconds<=60 or not values:
                deferred.append(_defer(a,'Conditional stat refresh requires bounded explicit lifetime and known numeric modifiers'));continue
            a.update(kind='stat_lease',seconds=seconds,target='self',modifiers=values,
                feature='conditional:'+str(a.get('buff_id')),native_buff_emitted=False)
            routed.append(a)
            deferred.append(_defer(original,'Server stat lease materialized;native conditional Buff visual still requires original source-specific owner'))
        elif kind=='periodic_area_damage':
            from native_wanxiang_liuyun import tick_claim as liuyun_schedule_claim
            if liuyun_schedule_claim(e,a,facts):continue
            coef=a.get('coefficient_from_root')
            if coef not in learned:
                deferred.append(_defer(a,'Periodic coefficient must be an explicit learned root;hidden child is not granted by tick'))
                continue
            if a.get('trigger_recursive')is True or a.get('trigger_recursive',False)is not False:
                deferred.append(_defer(a,'Recursive periodic action forbidden'));continue
            origin=a.get('origin');radius=a.get('radius_cm');target=a.get('target')
            try:
                if origin is not None:
                    origin=point(origin)
                    if type(radius)not in(int,float)or not math.isfinite(radius)or not 0<radius<=10000:
                        raise ValueError('Periodic original/local radius unavailable')
                    found=within(registry,origin,radius)
                elif type(target)is int:
                    found=(selected(registry,target),)
                else:raise ValueError('Periodic area origin/radius or exact target unavailable')
            except ValueError as exc:deferred.append(_defer(a,str(exc)));continue
            for t in found:
                routed.append(dict(a,kind='owned_periodic_damage',target=t.actor,target_generation=t.generation,
                    source_root=root,coefficient_from_root=coef,multiplier=a.get('multiplier',1),
                    feature=str(a.get('feature','periodic'))+':'+str(t.actor),
                    periodic_origin='original candidate-owned current tick;single now event;no missed-tick backlog'))
        elif kind in('periodic_damage','periodic_damage_request'):
            deferred.append(_defer(a,'Absolute periodic amount/formula has no quoted original coefficient adapter;no raw HP subtraction'))
        else:routed.append(a)
    return routed,tuple(deferred)

def _next_due(now,state,career,*,e=None):
    # One background tick/second when idle; genuine faster active schedules may
    # request the existing poll at250ms. Never iterate historical deadlines.
    due=[now+1]
    def visit(value):
        if type(value)is dict:
            for key,v in value.items():
                if(key in('next','next_tick','ready_at','at','until','activate_at','due_at')or key.startswith('next_')or key.endswith('_next_restore')):
                    if type(v)in(int,float)and math.isfinite(v)and v>now:due.append(v)
                if type(v)in(dict,list,tuple):visit(v)
        elif type(value)in(list,tuple):
            for v in value:visit(v)
    visit(state.get(NAMESPACE,{}).get(str(career),{}))
    if career==11:
        from native_career_sister_follow import next_due
        sister_due=next_due(state,now)
        if sister_due is not None:due.append(sister_due)
    if career==13:visit(state.get('status',{}).get('career_effect_leases',{}))
    if career==7:
        visit(state.get('status',{}).get('career_effect_leases',{}))
        counts=state.get(NAMESPACE,{}).get('7',{}).get('counters',{})
        if counts.get('shun_cd_pending')and counts['shun_until']>now:due.append(counts['shun_until'])
        from native_career_tianxiang_explosions import next_due as tx_explosion_due
        tx_due=tx_explosion_due(state,now)
        if tx_due is not None:due.append(tx_due)
    if career==1:
        from native_taibai_return_owner import next_due as taibai_return_due
        tb_due=taibai_return_due(state,now)
        if tb_due is not None:due.append(tb_due)
    if career==9:
        from native_yihua_return_owner import next_due as yihua_return_due
        yihua_due=yihua_return_due(state,now)
        if yihua_due is not None:due.append(yihua_due)
    if e is not None:
        from native_changsheng_shadow_owner import next_due as cs_shadow_due
        shadow_due=cs_shadow_due(e,now)
        if shadow_due is not None:due.append(shadow_due)
        from native_changsheng_five_source import next_due as actual_manual_view_due
        chain_due=actual_manual_view_due(e,now)
        if chain_due is not None:due.append(chain_due)
    return max(now+MIN_INTERVAL,min(due))

@dataclass(frozen=True)
class Tick:
    seal:object
    owner:object
    controller:object
    original_snapshot:dict
    context:dict
    batch:object
    action:object
    store:object
    changes:dict
    death_receipts:tuple
    views:object
    packets:tuple
    deferred:tuple
    cursor_before:object
    payload_sha256:str
    speed:object=None
    image:object=None
    sister:object=None
    return_motion:object=None
    yihua_return_motion:object=None
    array_motion:object=None
    dayin_motion:object=None
    xueyi_motion:object=None
    fusion_motion:object=None
    shadow:object=None
    puppet:object=None
    tianxiang_follow_motion:object=None
    def __deepcopy__(self,memo):return self

def _payload(p):
    return _hash(dict(snapshot=p.original_snapshot,context=p.context,batch=(p.batch.before_namespace,p.batch.after_namespace,p.batch.actions_blob),
        action=p.action.payload_sha256,store=dict(powers=p.store.powers,travel=p.store.travel),changes=p.changes,
        deaths=p.death_receipts,views=None if p.views is None else p.views.payload_sha256,
        packets=tuple(x.hex()for x in p.packets),deferred=p.deferred,cursor=p.cursor_before,
        speed=getattr(p.speed,'payload_sha256',getattr(p.speed,'reason',None)),
        image=getattr(p.image,'signature',None),sister=getattr(p.sister,'signature',None),
        return_motion=getattr(p.return_motion,'payload_sha256',None),
        yihua_return_motion=getattr(p.yihua_return_motion,'payload_sha256',None),
        tianxiang_follow_motion=getattr(p.tianxiang_follow_motion,'payload_sha256',None),
        array_motion=__import__('native_shaolin_array_owner').motion_signature(p.array_motion),
        dayin_motion=__import__('native_yihua_dayin_owner').motion_signature(p.dayin_motion),
        xueyi_motion=__import__('native_shaolin_array_owner').motion_signature(p.xueyi_motion),
        fusion_motion=__import__('native_shaolin_array_owner').motion_signature(p.fusion_motion),
        shadow=getattr(p.shadow,'signature',None),puppet=getattr(p.puppet,'signature',None)))

def prepare(e):
    if not can_poll(e):return None
    owner=_owner(e);context=_snapshot(owner,e);bind(owner,e,context)
    if e.scope is not None and e.scope!=context['scope']:raise ValueError('Career tick scope lifecycle changed')
    facts,registry=_facts(owner,e,context);state=e.fresh_state(context['scope'])
    builder=Builder(e.profile,state,facts);evaluation_deferred=()
    try:builder.add('tick')
    except ValueError as exc:
        # This exact adapter requires a separately recovered sister entity.
        # Preserve its untouched namespace; common expiry/UI can still settle.
        # Resource bounds, unknown exceptions and other failed rules still fail.
        if e.profile['id']!=11 or str(exc)!='Actual original sister identity/state/pose proof required':raise
        evaluation_deferred=(_defer(dict(kind='requires_fact',feature='xueyi.tick.sister',source_root=0),str(exc)),)
    batch=builder.finish()
    batch.validate(e.profile,state,facts);changed=batch.power_changes()
    after=batch.apply_to_state(state);after['version']=state.get('version',0)+1
    from native_career_team_effects import tick as team_tick
    after,team_changes=team_tick(owner,e,facts,after,changed);changed.update(team_changes)
    from native_tianxiang_team_source import prepare_sword as prepare_tianxiang_sword
    after,tianxiang_serial=prepare_tianxiang_sword(e,owner,after,facts)
    from native_career_shendao_flaw import prune as prune_shendao_flaw
    after=prune_shendao_flaw(owner,e,after,facts)
    from native_career_periodic_owner import prepare_tick as periodic_tick
    after,periodic_actions=periodic_tick(e,after,facts,registry)
    from native_shaolin_array_owner import prepare_tick as prepare_shaolin_array
    after,array_actions=prepare_shaolin_array(e,after,facts,registry)
    from native_changsheng_shadow_chain import prepare_tick as prepare_cs_shadow_chain
    after,cs_chain_actions=prepare_cs_shadow_chain(e,after,facts,registry)
    from native_career_self_conditions import clean_state as clean_source_self_conditions
    after=clean_source_self_conditions(e,after,facts)
    from native_yihua_dayin_owner import prepare_tick as prepare_yihua_dayin
    after,dayin_actions=prepare_yihua_dayin(e,after,facts,registry)
    from native_career_image_transfer import prepare_tick as prepare_remote_image
    after,remote_image_actions=prepare_remote_image(owner,e,after,facts)
    from native_tangmen_followups import prepare_tick as prepare_tangmen_followups
    after,tangmen_actions=prepare_tangmen_followups(e,after,facts,registry)
    draft=copy.deepcopy(owner.store.state)
    for index,pair in changed.items():
        if index in(0,1,4):draft.powers[index]=tuple(pair)
    from native_tangmen_followups import prepare_recall as prepare_tangmen_recall,empty_automatic_reward
    empty_automatic_reward(e,after,facts,tangmen_actions,changed)
    puppet=prepare_tangmen_recall(e,after,facts,draft,batch.actions)
    if puppet is not None:after=puppet.state;draft=puppet.after_store_state
    from native_taibai_return_owner import prepare_tick as prepare_taibai_return
    after,return_motion=prepare_taibai_return(e,after,facts,draft)
    from native_yihua_return_owner import prepare_tick as prepare_yihua_return
    after,yihua_return_motion=prepare_yihua_return(e,after,facts,draft)
    routed,deferred=_route(e,batch,facts,registry)
    routed.extend(periodic_actions)
    routed.extend(array_actions)
    routed.extend(cs_chain_actions)
    routed.extend(dayin_actions)
    routed.extend(remote_image_actions)
    routed.extend(tangmen_actions)
    sister=None;runtime=getattr(owner.c,'sister_runtime',None)
    if e.profile['id']==11 and runtime is not None:
        sister=runtime.prepare_poll()
        service=runtime.ensure()
        if sister is None and service is not None:
            sister=service.prepare_actions(batch,facts,after,store_draft=draft)
        if sister is not None:
            after=sister.service.merge_state(sister,after)
            sister=sister.service.bind_store(sister,draft)
            draft=sister.after_store_state
    from native_tianxiang_follow_motion import prepare as prepare_tianxiang_follow
    after,tianxiang_follow_motion=prepare_tianxiang_follow(e,after,facts,draft)
    qctx=copy.deepcopy(facts);qctx.update(store_draft=draft)
    if tianxiang_serial is not None:qctx['_career_allocator_start']=tianxiang_serial
    if sister is not None:qctx['_career_allocator_start']=sister.serial_after
    qctx['powers']=dict(facts['powers']);qctx['powers'].update(changed)
    action=actions.prepare_actions(owner,e,routed,after,qctx,registry=registry,cooldowns=owner.cooldowns)
    from native_tangmen_followups import finish_actions as finish_tangmen_actions
    action=finish_tangmen_actions(e,action,routed,after,qctx,registry)
    from native_shaolin_array_owner import finish_actions as finish_shaolin_array
    action,routed=finish_shaolin_array(e,action,routed,after,qctx,registry)
    from native_changsheng_shadow_chain import finish_actions as finish_cs_shadow_chain
    action,routed=finish_cs_shadow_chain(e,action,routed,after,qctx,registry)
    from native_yihua_dayin_owner import finish_actions as finish_yihua_dayin
    action,routed=finish_yihua_dayin(e,action,routed,qctx)
    from native_xueyi_autonomous import finish_tick as finish_sister_autonomous
    action,sister=finish_sister_autonomous(e,action,qctx,sister)
    draft=copy.deepcopy(action.after_store_state);deaths=[]
    from native_taibai_return_owner import merge_store as merge_taibai_return_store
    draft=merge_taibai_return_store(return_motion,draft)
    from native_yihua_return_owner import merge_store as merge_yihua_return_store
    draft=merge_yihua_return_store(yihua_return_motion,draft)
    from native_tianxiang_follow_motion import merge_store as merge_tianxiang_follow
    draft=merge_tianxiang_follow(tianxiang_follow_motion,draft)
    if action.death_requests and registry.private:
        import dungeon_journal
        rng=actions.staged_owner_rng(action)
        for death in action.death_requests:
            if not death['private']:continue
            boss=owner.boss;instance=draft.travel['instance']
            if not boss or death['target']!=boss['actor']or death['target']in instance['dead']:
                raise ValueError('Career tick actual private death changed/duplicated')
            final=owner.index==len(owner.rows)-1;instance['dead'].append(death['target'])
            if final:instance['phase']='complete'
            loot=owner.reward_provider(instance['map_id'],boss['row']['boss_id'],rng.rng)
            dungeon_journal.death(draft,owner.instance,instance['map_id'],boss['row']['boss_id'],loot,final=final)
            deaths.append(death['receipt'])
        action=actions.with_owner_rng(action,rng)
    from native_shaolin_array_owner import prepare_motion as prepare_array_motion,motion_pending as array_motion_pending
    array_motion=prepare_array_motion(e,action,facts,draft,routed)
    if array_motion_pending(array_motion):return None
    from native_yihua_dayin_owner import prepare_motion as prepare_dayin_motion,motion_pending as dayin_motion_pending
    dayin_motion=prepare_dayin_motion(e,action,facts,draft,routed)
    if dayin_motion_pending(dayin_motion):return None
    from native_xueyi_landing_owner import prepare_motion as prepare_xueyi_motion
    xueyi_motion=prepare_xueyi_motion(e,action,facts,draft,routed)
    if array_motion_pending(xueyi_motion):return None
    from native_zhenwu_fusion import prepare_motion as prepare_fusion_motion
    fusion_motion=prepare_fusion_motion(e,action,facts,draft,routed)
    if array_motion_pending(fusion_motion):return None
    from native_changsheng_shadow_owner import prepare_tick as cs_shadow_tick,validate as cs_shadow_validate
    shadow=cs_shadow_tick(owner,e,action.state,draft,action=action)
    if shadow is not None:draft=shadow.after_store_state
    changed.update(dict(action.power_changes))
    # A window expiring in the same tick as a cooldown change must restore the
    # actual after-clock, while retaining the real dictionary as future owner.
    cd_view=dict(owner.cooldowns);cd_view.update(dict(action.primitive.cooldown_after))
    views=sequence.prepare_views(e,action.state,facts,cooldowns=cd_view)
    if views is not None:views=replace(views,cooldown_owner=owner.cooldowns)
    packets=[build_unit_powers(e.actor,powers=changed)]if changed else[]
    packets.extend(build_unit_dead(d['target'],timestamp=int(time.time()))for d in action.death_requests)
    p=Tick(_SEAL,owner,e,copy.deepcopy(context),facts,batch,action,draft,changed,tuple(deaths),views,tuple(packets),
        evaluation_deferred+deferred+tuple(action.unexecuted_deferred),copy.deepcopy(getattr(e,'_career_tick_cursor',None)),'')
    p=replace(p,return_motion=return_motion)
    p=replace(p,yihua_return_motion=yihua_return_motion)
    p=replace(p,tianxiang_follow_motion=tianxiang_follow_motion)
    p=replace(p,array_motion=array_motion)
    p=replace(p,dayin_motion=dayin_motion)
    p=replace(p,xueyi_motion=xueyi_motion)
    p=replace(p,fusion_motion=fusion_motion)
    p=replace(p,shadow=shadow)
    p=replace(p,puppet=puppet)
    from native_career_speed_runtime import prepare as prepare_speed
    p=replace(p,speed=prepare_speed(owner,e,action.state,facts,draft,routed))
    from native_career_image_runtime import next_prepare as prepare_image
    p=replace(p,image=prepare_image(owner,e,state=action.state,store_draft=draft))
    if sister is not None:p=replace(p,sister=sister.service.bind_store(sister,draft))
    p=replace(p,payload_sha256=_payload(p));validate(p);return p

def validate(p):
    if type(p)is not Tick or p.seal is not _SEAL or _payload(p)!=p.payload_sha256:
        raise ValueError('Sealed unchanged career tick required')
    e=p.controller
    if(_owner(e)is not p.owner or getattr(e,'_career_tick_cursor',None)!=p.cursor_before
       or not 0<=_now(e)-p.context['now']<=1):raise ValueError('Career tick owner/cursor/one-second quote deadline changed')
    actual=_snapshot(p.owner,e)
    if actual!=p.original_snapshot:raise ValueError('Career tick fresh snapshot/position/powers/combat changed')
    actual_facts,_=_facts(p.owner,e,actual)
    from native_career_team_effects import validate_tick as validate_team_tick
    validate_team_tick(p.owner,e,p.context,actual_facts)
    if(actual_facts['targets']!=p.context['targets']or actual_facts.get('puppet')!=p.context.get('puppet')):
        raise ValueError('Career tick observed target/puppet facts changed')
    state=e.fresh_state(p.context['scope'])
    p.batch.validate(e.profile,state,p.context)
    from native_taibai_fusion import validate_tick as validate_taibai_fusion_tick
    validate_taibai_fusion_tick(e,state,p.context['now'])
    from native_tianxiang_fusion import validate_target as validate_tianxiang_follow_target
    if e.profile['id']==7:validate_tianxiang_follow_target(p.owner,e,p.context)
    actions.validate(p.action,cooldowns=p.owner.cooldowns);sequence.validate_views(p.views)
    from native_career_speed_runtime import validate as validate_speed
    validate_speed(p.speed)
    from native_career_image_runtime import validate_store_draft as validate_image
    validate_image(p.image,p.store)
    if p.sister is not None:
        p.sister.service.validate(p.sister)
        if p.sister.after_store_state!=p.store:raise ValueError('Sister final tick Store changed')
    if not p.context['private']:
        for q in p.action.quotes:
            node=p.owner.state['mobs'][q['target']];entry=p.owner.entries.get(node['point_id'])
            if(not entry or entry.get('actor')!=q['target']or entry.get('generation')!=q['generation']
               or node['point_id']not in p.owner.points or 'respawn_seconds'not in p.owner.points[node['point_id']]):
                raise ValueError('Career tick original public spawn/respawn entry changed')
    actions.validate_store_draft(p.action,p.store,death_owner_prepared=p.death_receipts)
    from native_taibai_return_owner import validate_store as validate_taibai_return_store
    validate_taibai_return_store(p.return_motion,p.store)
    from native_yihua_return_owner import validate_store as validate_yihua_return_store
    validate_yihua_return_store(p.yihua_return_motion,p.store)
    from native_tianxiang_follow_motion import validate_store as validate_tianxiang_follow
    validate_tianxiang_follow(p.tianxiang_follow_motion,p.store)
    from native_shaolin_array_owner import validate_motion as validate_array_motion
    validate_array_motion(p.array_motion,p.store)
    from native_yihua_dayin_owner import validate_motion as validate_dayin_motion
    validate_dayin_motion(p.dayin_motion,p.store)
    validate_array_motion(p.xueyi_motion,p.store)
    validate_array_motion(p.fusion_motion,p.store)
    from native_changsheng_shadow_owner import validate as cs_shadow_validate
    cs_shadow_validate(p.shadow,p.store)
    if p.puppet is not None:p.puppet.bridge.validate_store_draft(p.puppet,p.store)
    return True

def installed(p):
    """Only after original owner Store succeeded; no further write or cost."""
    if type(p)is not Tick or p.seal is not _SEAL or _payload(p)!=p.payload_sha256:
        raise ValueError('Sealed committed career tick required')
    e=p.controller;owner=p.owner
    if owner.store.state is not p.store:raise ValueError('Original tick Store has not committed this exact draft')
    if getattr(e,'_career_tick_cursor',None)!=p.cursor_before:raise ValueError('Career tick already installed/cursor changed')
    result=actions.install_after_store(p.action,cooldowns=owner.cooldowns,
        committed_store=owner.store.state,death_owner_prepared=p.death_receipts)
    packets=[*result['packets'],*p.packets,*sequence.committed_views(p.views)]
    if p.puppet is not None:
        packets.extend(p.puppet.bridge.install_after_store(p.puppet,committed_store=owner.store.state,store_commit_id='tangmen-auto:'+p.puppet.token)['packets'])
    from native_changsheng_shadow_owner import installed as cs_shadow_installed
    packets.extend(cs_shadow_installed(p.shadow))
    from native_career_speed_runtime import installed as install_speed
    speed_packets,unexecuted=install_speed(owner,e,p.speed,p.deferred)
    packets.extend(speed_packets)
    from native_career_image_runtime import installed as install_image
    packets.extend(install_image(owner,e,p.image)['packets'])
    if p.sister is not None:
        packets.extend(owner.c.sister_runtime.installed(p.sister,committed_store=owner.store.state,action=p.action)['packets'])
    effect=owner.c.active[1].bag.effect_handler;effect.powers.update(p.changes)
    from native_career_image_subject_rebind import prepare_world_install,after_world_install
    image_rebind=(prepare_world_install(owner,e,result['after_world_state'],source=p.action)
        if not p.context['private']and(result['quotes']or result['after_world_state']is not None and result['after_world_state']!=owner.state)else None)
    if not p.context['private']:
        if result['quotes']:
            # Reuse actual World death/respawn/entry installation. This is not
            # a client cast and does not create a paid/learned cast dictionary.
            source=result['quotes'][0]['damage_plan']['source_career_root']
            packets.extend(owner._install_hit(result['after_world_state'],list(result['quotes']),(source,0),
                dict(entry_controller=id(e)),dict(skill_id=source))or[])
        elif result['after_world_state']is not None and result['after_world_state']!=owner.state:
            # Effect-only target fields still belong to this exact World graph.
            owner.state=result['after_world_state']
    elif p.death_receipts:
        owner.next_stage=owner.clock()+3
    after_world_install(image_rebind)
    from native_taibai_return_owner import installed_tick as install_taibai_return
    packets.extend(install_taibai_return(p))
    from native_yihua_return_owner import installed_tick as install_yihua_return
    packets.extend(install_yihua_return(p))
    from native_tianxiang_follow_motion import installed as install_tianxiang_follow
    packets.extend(install_tianxiang_follow(p))
    from native_shaolin_array_owner import install_motion as install_array_motion
    packets.extend(install_array_motion(owner,e,p.array_motion))
    from native_yihua_dayin_owner import install_motion as install_dayin_motion
    packets.extend(install_dayin_motion(owner,e,p.dayin_motion))
    packets.extend(install_array_motion(owner,e,p.xueyi_motion))
    packets.extend(install_array_motion(owner,e,p.fusion_motion))
    next_at=_next_due(p.context['now'],e.state,e.profile['id'],e=e)
    from native_shaolin_array_owner import next_due as shaolin_array_due
    array_due=shaolin_array_due(e,p.context['now'])
    if array_due is not None:next_at=min(next_at,array_due)
    from native_yihua_dayin_owner import next_due as yihua_dayin_due
    dayin_due=yihua_dayin_due(e,p.context['now'])
    if dayin_due is not None:next_at=min(next_at,dayin_due)
    from native_xueyi_autonomous import next_due as sister_autonomous_due
    sister_due=sister_autonomous_due(e,p.context['now'])
    if sister_due is not None:next_at=min(next_at,sister_due)
    e._career_tick_cursor=dict(at=p.context['now'],next_at=next_at,
        scope=e.scope,profile=profile_fingerprint(e.profile))
    from native_career_image_transfer import installed_tick as deliver_remote_image_receipts
    deliver_remote_image_receipts(p)
    owner.emit('career_description_tick_committed',career=e.profile['id'],at=p.context['now'],
        actions=len(p.action.applied),quotes=len(result['quotes']),changes=p.changes,
        unexecuted=unexecuted,policy=POLICY)
    return packets

def commit(p):
    """One transaction using the existing owner's original Store instance."""
    if p is None:return[]
    from native_career_image_transfer import validate_tick as validate_remote_image,receiver_commit_scope
    with receiver_commit_scope(p):
        validate(p)
        validate_remote_image(p.owner,p.controller,p.context)
        p.owner.store._commit(p.store)
        return installed(p)

def poll(e):
    """The original Entry.poll calls this once; all errors precede installation."""
    try:
        from native_tianxiang_team_source import revive_poll as tianxiang_team_revive
        revived=tianxiang_team_revive(e)
        if revived:return revived
        if not can_poll(e):return[]
        owner=_owner(e)
        pose=owner.wudu_entry_pose if getattr(owner,'context',None) else owner.basic_attack_pose
        with pose():
            return commit(prepare(e))
    except (ValueError,OSError)as exc:
        owner=_owner(e)
        if owner is not None:owner.emit('career_description_tick_rejected',career=e.profile['id'],reason=str(exc),policy=POLICY)
        return[]
