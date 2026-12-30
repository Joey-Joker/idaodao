"""Description grafts on original dedicated controllers, never child grants.

The enclosing authenticated owner calls prepare/validate before its one Store
write, then installed. Wudu's original fee/visual planner runs on a detached
clone. The current stealth description replaces only that controller's old
30-second/toggle lease; the original marker ID and native child permissions
remain. Tracking's existing 20% settlement is never credited by this bridge.
No live reader, socket, timer or independent save writer is introduced.
"""
from dataclasses import dataclass,replace
from collections import OrderedDict
import copy,math
from native_career_mechanic_dispatch import Builder
from native_career_mechanic_facts import augment
from native_career_mechanic_state import NAMESPACE,profile_fingerprint
from native_career_target_registry import bind
from native_career_cast_bridge import _hash
import native_career_action_owner as actions

ROOTS=frozenset((17104001,17111001,18102001,13400001))
POLICY='offline-description-original-dedicated-owner-v1'
SOURCE_BEFORE_SHA256='060b82e8750452b748800ecf34abb54b7d685628424948c07a310ce6545c54e2'
_SEAL=object()

def enabled(e,root):
    return bool(e is not None and e.profile.get('_description_semantics_enabled')is True
        and root in ROOTS and root in e.profile.get('skills',()) and not e.data['entries'].get(root,{}).get('feique_ground'))

def allows_recast(e,root):
    if not enabled(e,root)or root!=17111001:return False
    row=(e.state or{}).get(NAMESPACE,{}).get('5',{}).get('statuses',{}).get('stealth')
    return bool(row and row.get('marker')!=171113 and e.clock()<row['until']and row.get('senses',0)<3)

def _effect(owner):return owner.c.active[1].bag.effect_handler

def snapshot(owner,e,root,flow,*,target=0):
    if not enabled(e,root):raise ValueError('Dedicated description gate unavailable')
    if getattr(owner,'context',None)is not None:
        from native_entry_runtime import _snapshot
        return _snapshot(owner,dict(spell=root,flow=flow,target=target,observe_only=True))
    from native_entry_world import snapshot as public
    return public(owner,dict(spell=root,flow=flow,target=target,observe_only=True))

def _wudu_view(w):
    return copy.deepcopy(dict(buffs=w._buffs,seen=w._seen,instance=w._instance,
        external=w._external_buffs,last=w.last_result))

def _clone_wudu(w):
    clone=copy.copy(w)
    clone._buffs=copy.deepcopy(w._buffs);clone._seen=copy.deepcopy(w._seen)
    clone._external_buffs=set(w._external_buffs)
    clone.power_effect=copy.copy(w.power_effect)
    clone.power_effect.powers=copy.deepcopy(w.power_effect.powers)
    planner=w.feique_planner
    # plan() can initialize/prune its mark registry. That must not mutate the
    # actual Tracking owner before the enclosing Store has succeeded.
    tracker=getattr(planner,'__self__',None)
    if tracker is not None and tracker.__class__.__module__=='native_wudu_dungeon':
        tracker=copy.copy(tracker);tracker.marks=copy.deepcopy(tracker.marks)
        tracker.statuses=copy.deepcopy(tracker.statuses);clone.feique_planner=tracker.plan
    return clone

def _marker_packet(packet,buff):
    mid=int.from_bytes(packet[4:8],'big')if len(packet)>=8 else 0
    if mid==0x161:return int.from_bytes(packet[24:28],'big')==buff
    if mid==0x162:
        # WuduAdvanced only emits the native builder's single-record subset.
        return len(packet)==32 and int.from_bytes(packet[20:24],'big')==1 and int.from_bytes(packet[28:32],'big')==buff
    return False

def _sync_stealth(clone,original,state,context,packets):
    from native_buff_protocol import build_buff_add,build_buff_remove
    from native_wudu_advanced import QIANXING_MARKER,STEALTH_MARKERS
    row=state.get(NAMESPACE,{}).get('5',{}).get('statuses',{}).get('stealth')
    buff=row.get('marker',QIANXING_MARKER) if row else QIANXING_MARKER
    old=original._buffs.get(buff);until=row['until'] if row else 0
    result=[p for p in packets if not any(_marker_packet(p,marker) for marker in STEALTH_MARKERS)]
    for marker in STEALTH_MARKERS:
        clone._buffs.pop(marker,None)
        if marker!=buff and marker in original._buffs:
            result.append(build_buff_remove(clone.actor,marker,original._buffs[marker][0]))
    if until>context['now']:
        # A sense refresh retains one native owned instance. Native add of an
        # existing instance refreshes that lease, rather than a second status.
        if old and old[1]>context['now']:serial=old[0]
        else:
            if clone._instance>=0xffffffff:raise ValueError('Wudu marker serial exhausted')
            clone._instance+=1;serial=clone._instance
        duration=math.ceil((until-context['now'])*1000)
        result.append(build_buff_add(clone.actor,buff,clone.actor,serial,duration))
        clone._buffs[buff]=(serial,until)
    elif old:result.append(build_buff_remove(clone.actor,buff,old[0]))
    return result

@dataclass(frozen=True)
class Cast:
    seal:object
    owner:object
    controller:object
    source:object
    source_before:object
    source_after:object
    context:dict
    root:int
    flow:int
    generation:int
    before_state:object
    before_scope:object
    profile_sha256:str
    action:object
    store:object
    changes:dict
    packets:tuple
    receipt:str
    speed:object
    payload:str
    def __deepcopy__(self,memo):return self

def _payload(p):
    source=dict(p.source_after,seen=list(p.source_after['seen'].items()),external=sorted(p.source_after['external']))
    from native_career_speed_runtime import Unavailable
    speed=(None if p.speed is None else ('unavailable',p.speed.reason)if isinstance(p.speed,Unavailable)
        else ('prepared',p.speed.payload_sha256))
    return _hash(dict(source=source,context=p.context,root=p.root,flow=p.flow,
        generation=p.generation,changes=p.changes,packets=[x.hex()for x in p.packets],receipt=p.receipt,
        action=p.action.payload_sha256,speed=speed))

def prepare_wudu(owner,e,wudu,root,flow,direction,target=0,*,context=None,store_draft=None):
    """Prepare inside existing ordinary charge authority, before any ACK.

    Returns None when opt-in is off. Failure returns original rejected packets
    through ValueError; no real controller fee, marker, receipt or RNG changes.
    This includes the original root MP/CD charge, so caller marks charged once.
    """
    if not enabled(e,root):return None
    if(root not in(17104001,17111001)or e.profile['id']!=5
       or wudu is not getattr(owner.c.active[0],'wudu_advanced',None)
       or wudu.actor!=e.actor or wudu.power_effect is not _effect(owner)):
        raise ValueError('Original Wudu dedicated controller required')
    if (root,flow)in wudu._seen:raise ValueError('Duplicate original Wudu entry')
    ctx=snapshot(owner,e,root,flow)if context is None else copy.deepcopy(context)
    state=e.fresh_state(ctx['scope'])
    facts=augment(owner,e,ctx,root=root,flow=flow,generation=e.generation+1,
        event_id=f'dedicated-cast:{root}:{flow}:{e.generation+1}')
    ctx['now']=facts['now']
    if root==17111001 and facts.get('target_position')is not None:
        vector=facts.get('original_native_facing')
        if type(vector)in(tuple,list)and len(vector)==2:
            dx,dy=(facts['target_position'][i]-facts['position'][i]for i in range(2))
            facts['target_in_front']=dx*vector[0]+dy*vector[1]>0
            facts['fact_origins']['target_in_front']='original guarded player direction dot actual registered target displacement'
    transition=e.common.quote_skill_out(e,root,ctx)if e.common and e.state else None
    if transition is not None:state=copy.deepcopy(transition['state']);state['version']+=1
    clone=_clone_wudu(wudu)
    from native_wudu_fusion import free_feique
    from native_wudu_description_source import feique_pojun
    free_cast=root==17104001 and (feique_pojun(e.profile) or free_feique(e,state,e.clock()))
    if ctx['private']is False:
        from native_career_wudu_tracking import public_pursuit
        clone.feique_planner=lambda target,flow,direction:public_pursuit(owner,e,ctx,target,flow,direction)
    original=clone.handle_entry(root,flow,direction,target,waive_feique_cost=free_cast)
    if not clone.last_result.get('accepted'):raise ValueError(clone.last_result.get('reason','Wudu original rejected'))
    facts['paid_costs']={i:max(0,p[0]-clone.power_effect.powers.get(i,p)[0])for i,p in ctx['powers'].items()}
    builder=Builder(e.profile,state,facts);builder.add('cast');batch=builder.finish()
    after=batch.apply_to_state(state)
    prior=state.get(NAMESPACE,{}).get('5',{}).get('statuses',{}).get('stealth')
    if(root==17111001 and prior and facts['now']<prior['until']
       and not any(a['kind']=='stealth'for a in batch.actions)):
        raise ValueError('Actual front enemy within20m and remaining sense required')
    if root==17111001:
        original=_sync_stealth(clone,wudu,after,facts,original)
        clone.last_result['active_buffs']=sorted(clone._buffs)
    if transition is not None:original.extend(transition['packets'])
    # Fee, pursuit and native marker actions have actually executed on this
    # original clone. Other actions remain subject to normal effect ownership.
    routed=[]
    for a in batch.actions:
        if a['kind']=='stealth':continue
        if(a['kind']=='delegate'and (a.get('owner'),a.get('operation'))in(
            ('native_wudu_advanced','entry_fee_and_landing'),('native_wudu_dungeon','owned_mark_pursuit'))):continue
        routed.append(a)
    powers=dict(ctx['powers'])
    powers.update({i:p for i,p in clone.power_effect.powers.items()if p!=wudu.power_effect.powers.get(i)})
    powers=batch.merge_powers(powers)
    from native_dungeon_damage import skill_metadata
    meta=skill_metadata(root,e.profile);current,maximum=powers[1]
    if current<meta['mp_cost']:raise ValueError('insufficient_mp')
    if meta['mp_cost']:powers[1]=(current-meta['mp_cost'],maximum)
    changes={i:p for i,p in powers.items()if p!=tuple(ctx['powers'].get(i,()))}
    proposed=copy.deepcopy(owner.store.state if store_draft is None else store_draft)
    for i,pair in changes.items():
        if i in(0,1,4):proposed.powers[i]=pair
    receipt='dedicated:'+_hash((ctx['scope'],root,flow,e.generation+1))
    if ctx['private']:
        ledger=proposed.travel['instance']['casts']
        if receipt in ledger:raise ValueError('Duplicate dedicated Store receipt')
        proposed.travel['instance']['casts']=(ledger+[receipt])[-256:]
    qctx=dict(facts,store_draft=proposed,powers=powers)
    action=actions.prepare_actions(owner,e,routed,after,qctx,registry=bind(owner,e,ctx),cooldowns=owner.cooldowns)
    changes.update(dict(action.power_changes))
    from native_career_speed_runtime import prepare as prepare_speed
    proposed=copy.deepcopy(action.after_store_state)
    speed=prepare_speed(owner,e,action.state,qctx,proposed,routed)
    p=Cast(_SEAL,owner,e,wudu,_wudu_view(wudu),_wudu_view(clone),ctx,root,flow,e.generation,
        copy.deepcopy(e.state),e.scope,profile_fingerprint(e.profile),action,
        proposed,changes,tuple(original),receipt,speed,'')
    return replace(p,payload=_payload(p))

def validate(p):
    if(type(p)is not Cast or p.seal is not _SEAL or p.payload!=_payload(p)):
        raise ValueError('Sealed dedicated cast proposal required')
    e=p.controller
    if(e.state!=p.before_state or e.scope!=p.before_scope or e.generation!=p.generation
       or profile_fingerprint(e.profile)!=p.profile_sha256 or _wudu_view(p.source)!=p.source_before):
        raise ValueError('Dedicated source changed before Store')
    current=dict(_effect(p.owner).powers);current.update(p.owner.store.state.powers)
    if current!=p.context['powers']:raise ValueError('Dedicated resource snapshot changed')
    from native_wudu_fusion import validate_cast as validate_wudu_fusion
    validate_wudu_fusion(e,p.before_state,dict(p.context,root=p.root))
    actions.validate(p.action,cooldowns=p.owner.cooldowns)
    actions.validate_store_draft(p.action,p.store)
    from native_career_speed_runtime import validate as validate_speed
    validate_speed(p.speed)
    return True

def installed(p):
    """Only after caller committed p.store successfully to its original Store."""
    if type(p)is not Cast or p.seal is not _SEAL or p.payload!=_payload(p):raise ValueError('Sealed dedicated commit required')
    if _wudu_view(p.source)!=p.source_before:raise ValueError('Dedicated source changed during Store')
    result=actions.install_after_store(p.action,cooldowns=p.owner.cooldowns,committed_store=p.owner.store.state)
    w=p.source;after=p.source_after
    w._buffs=copy.deepcopy(after['buffs']);w._seen=copy.deepcopy(after['seen']);w._instance=after['instance']
    w._external_buffs=set(after['external']);w.last_result=copy.deepcopy(after['last'])
    _effect(p.owner).powers.update(p.changes)
    from native_career_speed_runtime import installed as install_speed
    speed_packets,unexecuted=install_speed(p.owner,p.controller,p.speed,result['unexecuted_deferred'])
    from native_career_target_motion_bridge import cancel as cancel_target_motion
    cancelled=cancel_target_motion(p.controller)
    p.controller.cancel('dedicated_new_cast')
    p.controller.generation+=1
    p.owner.emit('career_dedicated_cast_committed',root=p.root,flow=p.flow,
        unexecuted=unexecuted,policy=POLICY)
    return [*p.packets,*result['packets'],*speed_packets,*cancelled]

def route_wudu(e,wudu,root,flow,direction,target=0):
    """Skills entry hook. None means opt-in off and original caller continues."""
    if not enabled(e,root):return None
    from skill_support import build_cast_failure
    try:
        if e.authority is None:raise ValueError('Original dedicated authority unavailable')
        return e.authority('dedicated_wudu',dict(root=root,flow=flow,direction=direction,target=target))
    except (ValueError,OSError)as error:
        wudu.last_result=dict(accepted=False,spell=root,flow=flow,reason=str(error)[:240],retryable=True,policy=POLICY)
        return [build_cast_failure(root,flow)]

def wudu_authority(owner,request):
    """Existing Entry authority dispatch; one original Store write, then ACK."""
    from native_dungeon_damage import skill_metadata
    from native_skill_cooldowns import binding,build_skill_cooldown
    from native_dungeon_packets import build_unit_powers
    e=owner.c.active[0].entry_skills;wudu=owner.c.active[0].wudu_advanced
    root=request['root'];flow=request['flow'];key=(root,flow);cast=owner.casts.get(key)
    if not cast or cast.get('charged'):raise ValueError('Original uncharged dedicated preflight required')
    meta=skill_metadata(root,e.profile);cd=binding(root);cdkey=cd['cd_id']if cd else root
    recast=allows_recast(e,root)
    if not recast and owner.clock()<owner.cooldowns.get(cdkey,0):raise ValueError('cooldown')
    p=prepare_wudu(owner,e,wudu,root,flow,request['direction'],request.get('target',0))
    if p is None:raise ValueError('Dedicated description disabled after dispatch')
    extra=[]
    if not recast and cd and meta['cooldown_ms']:extra.append(build_skill_cooldown(cd,total_ms=meta['cooldown_ms']))
    if p.changes:extra.append(build_unit_powers(e.actor,powers=p.changes))
    validate(p)
    if p.context['private']:owner._commit(p.store)
    else:owner.store._commit(p.store);owner.mall._restore()
    out=installed(p)
    # The normal accepted() loop still processes actual original native
    # children/landing. It observes paid root exactly once and cannot recharge.
    cast.update(charged=True,accepted=True,dedicated_generation=e.generation,
        dedicated_paid_costs={i:max(0,p.context['powers'][i][0]-pair[0])for i,pair in p.changes.items()})
    if not p.context['private']:cast.pop('rollback',None)
    if not recast:owner.cooldowns[cdkey]=owner.clock()+meta['cooldown_ms']/1000
    if cd and hasattr(owner,'active_cd_bindings'):owner.active_cd_bindings[cdkey]=cd
    return [*out,*extra]

def reconcile_wudu_marker(e,wudu,*,at=None):
    """Original owner calls after an incoming/tick Store has installed state."""
    from native_wudu_fusion import selected
    if not(enabled(e,17111001)or e.profile['id']==5 and selected(e.profile))or wudu.actor!=e.actor:return []
    from native_wudu_advanced import QIANXING_MARKER,STEALTH_MARKERS
    if not any(marker in wudu._buffs for marker in STEALTH_MARKERS):return []
    row=(e.state or{}).get(NAMESPACE,{}).get('5',{}).get('statuses',{}).get('stealth')
    active=row.get('marker',QIANXING_MARKER) if row and (e.clock()if at is None else at)<row['until'] else None
    return wudu._remove_owned(marker for marker in STEALTH_MARKERS if marker!=active)

def prepare_phase(owner,e,key,cast,packet,context):
    """Graft phase math only after original dedicated stage authorization.

    Reuses phase finish/installed; caller still owns primary HP/reward Store.
    There is no public Feique landing authority in current original code.
    """
    root,flow=key
    if not enabled(e,root):return None
    if owner.casts.get(key)is not cast or not cast.get('accepted')or not cast.get('charged'):
        raise ValueError('Original accepted dedicated cast required')
    from native_zhenwu_dungeon import signature
    sig=signature(packet)
    if sig is None or sig[1:3]!=(e.actor,flow):raise ValueError('Dedicated original packet identity changed')
    skill=sig[0];ordinal=1;extra={}
    if root==17104001:
        pending=cast.get('landing');w=owner.c.active[0].wudu_advanced
        now=owner.clock()
        if(skill!=17104301 or sig[3]!=0x101 or not pending or pending.get('emitting')is not True
           or tuple(pending['marker'])!=tuple(w._buffs.get(171041,()))
           or not pending['due']<=now<pending['deadline']):
            raise ValueError('Original Feique actual landing required')
        extra.update(phase_role='landing',paid_costs={9:(w.last_result.get('power_change')or(0,0,0))[0]-(w.last_result.get('power_change')or(0,0,0))[2]})
    elif root==18102001:
        from native_zhenwu_dungeon import impact_reason
        if skill!=18101501 or impact_reason(owner,cast.get('driver',{}),packet):raise ValueError('Original delayed driver impact required')
        parent=cast.get('driver_admission',{}).get('basic_key')
        if not parent:raise ValueError('Original driver parent unavailable')
        extra.update(driver_parent_root=parent[0],driver_parent_flow=parent[1],
            driver_parent_generation=cast.get('driver',{}).get('skills_id'),shadow_hit=True)
    elif root==13400001:
        gx=owner.c.active[0].gaibang_xp;stage=gx.authorize(packet)
        if(not stage or stage['kind']!='stage_default'or not stage.get('damage')
           or stage['ordinal']in cast.get('gaibang_applied',())):raise ValueError('Original issued XP damage stage required')
        ordinal=stage['ordinal']
    else:raise ValueError('Dedicated root has no impact stage')
    from native_career_phase_bridge import Phase,_SEAL as phase_seal
    from native_career_damage_modifiers import bind as bind_math
    facts=augment(owner,e,context,root=root,flow=flow,generation=e.generation,ordinal=ordinal,phase=skill,
        event_id=f'dedicated-phase:{root}:{flow}:{e.generation}:{ordinal}')
    facts.update(extra);facts['actual_skill_id']=skill;facts['damage_source']='owner'
    facts['target_count']=1 # current existing private dedicated owner has exactly one actual target
    facts['target_count_origin']='original current private dedicated impact target;not fabricated AoE'
    builder=Builder(e.profile,e.fresh_state(context['scope']),facts)
    before=builder.add('before_damage');values=dict(before.modifiers)if before else{};instant=[]
    for action in before.actions if before else():
        if(action['kind']=='combat_stat_modifier'and 'seconds'not in action
           and 'duration'not in action and(action.get('exact_component_only')is True
           or action.get('passive_skill')in e.profile.get('skills',()))):
            for field in('external_attack_multiplier','internal_attack_multiplier'):
                if field in action:values[field]=values.get(field,1)*action[field]
            instant.append(action)
    math_modifier=bind_math(values,actor=e.actor,target=facts['target'],root=root,skill=skill,
        scope=context['scope'],flow=flow,generation=e.generation,phase='dedicated:'+str(ordinal))
    rng=copy.deepcopy(owner.rng);quote_owner=copy.copy(owner);quote_owner.rng=rng
    issued=dict(root=root,flow=flow,skill=skill,ordinal=ordinal,generation=e.generation,kind='dedicated',
        dedicated_source=dict(key=key,cast=cast,packet=packet,context=copy.deepcopy(context)))
    return Phase(phase_seal,owner,e,issued,e.scope,copy.deepcopy(e.state),e.generation,e.serial,
        profile_fingerprint(e.profile),builder,facts,rng,quote_owner,math_modifier,None,tuple(instant),skill)

def finish_phase(p,state,context,primary,changes,store_draft,**kwargs):
    """Validate original dedicated authority again, then common one-Store graft."""
    if p is None:return None
    source=p.issued.get('dedicated_source')
    if not source:raise ValueError('Actual dedicated source token required')
    prepare_phase(p.owner,p.controller,source['key'],source['cast'],source['packet'],source['context'])
    from native_career_phase_bridge import finish
    return finish(p,state,context,primary,changes,store_draft,**kwargs)

def quote_arguments(p,legacy=None):
    from native_career_phase_bridge import quote_arguments as original
    result=dict(legacy or{});result.update(original(p))
    return result
