"""Actual Entry phases for the four current Tangmen puppet/body commands.

No writer, thread, child admission or invented entity. Missing Baoyu/Qianji
coefficients borrow only the uniquely positive learned Ruyan leaf under the
already approved LOCAL policy. Original root behavior/selection/CD survive.
"""
from dataclasses import replace
import copy,math
from native_career_mechanic_state import NAMESPACE,profile_fingerprint

BAOYU=14103001;QIANJI=14122001;BIND=14112001;EXPLODE=14113001;FENGHUA=14114001
ROOTS=frozenset((BAOYU,QIANJI,BIND,EXPLODE,FENGHUA));POLICY='LOCAL current Tangmen actual issued phases;uncaptured numeric/collision rules explicit'

def enabled(e,root):return bool(e.profile.get('_description_semantics_enabled')is True
    and e.profile['id']==4 and root in ROOTS and root in e.profile.get('skills',()))

def _puppet(owner,e,context):
    from native_career_puppet_bridge import PuppetBridge
    b=getattr(owner.c,'puppet_bridge',None)
    if type(b)is not PuppetBridge or b.controller is not e or b.scope!=tuple(context['scope']):
        raise ValueError('Actual current Tangmen puppet bridge required')
    p=b.augment(context).get('puppet')
    if(not p or any(p.get(k)is not True for k in('identity_verified','pose_fresh','state_verified'))
       or p.get('owner')!=e.actor or tuple(p.get('scope',()))!=tuple(context['scope'])
       or p.get('revision_kind')!='state_transition' or not(p.get('ground_verified')or p.get('cosmetic_hidden')is True)):
        raise ValueError('Actual acknowledged physical puppet pose required')
    return p

def _status(state):return state.get(NAMESPACE,{}).get('4',{}).get('statuses',{})

def source_row(e,root,row):
    """Uncaptured selected Qisha child cannot become a C2S/Entry grant.

    Retain every other original operation and the original row/raw evidence;
    current cast-owned phases replace only that uncaptured numeric request.
    """
    if not enabled(e,root)or root!=BAOYU or row['id']!=root:return row
    child=next((sid for group,sid in((14201423,14405005),(14201424,14405003))if group in e.profile.get('_knack_deco_groups',())),None)
    if child is None or child in e.rows:return row
    from native_entry_skills import args
    out=copy.deepcopy(row);removed=[]
    for frame in out['functions'].get('LogicFunc',{}).get('frames',()):
        kept=[]
        for op in frame.get('operations',()):
            a=args(op)
            if op['operation_name']=='CastSkill'and a==['EventSource','EventSource',str(child),'0','0']:
                removed.append(copy.deepcopy(op))
            else:kept.append(op)
        frame['operations']=kept
    if removed:out['_career_tangmen_missing_callback']=dict(child=child,operations=removed,
        reason='original selected child uncaptured;LOCAL learned root coefficient-only schedule at actual source',child_permission=False)
    return out

def adapt(e,plan,context):
    root=plan['spell']
    if(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==4
       and root==14109001 and root in e.profile.get('skills',())):
        # Same pre-existing on_other_cast LOCAL5s Category9 prerequisite. The
        # description Entry path bypasses that legacy callback;real committed
        # Shape/Spirit must still own this window,never an arbitrary buff ID.
        plan['state'].setdefault('windows',{})[f'{e.actor}:category:9']=e.clock()+5
        return plan
    if not enabled(e,root):return plan
    if any(s['row'].get('_career_current_support_root')==QIANJI for s in plan['stages']):return plan
    from native_career_sequence import _fallback,_stage
    status=_status(plan['state']);now=e.clock();key=f'{root}:{plan["generation"]}:{plan["flow"]}'
    if root==FENGHUA:
        stages=[]
        for n,multiplier in enumerate((.5,1.,1.),1):
            st=_stage(e,root,root,hold=.25,delay=0)
            st.update(semantic_ordinal=n,career_minimum_gap=0,career_actual_phase_precast_required=False)
            st['row']['_career_tangmen_channel']=dict(root=root,flow=plan['flow'],generation=plan['generation'],
                scope=tuple(context['scope']),profile=profile_fingerprint(e.profile),count=3,multiplier=multiplier,
                policy='LOCAL Fenghua original numeric root split .5/1/1 totals current description2.5;uncaptured intervals .25s')
            stages.append(st)
        plan['stages']=stages;return plan
    mode=status.get('baoyu',{}).get('mode','owner')
    puppet=_puppet(e._career_cast_owner,e,context)if root!=BAOYU or mode!='owner'else None
    if root in(QIANJI,BIND,EXPLODE)and puppet['mode']!='placed':raise ValueError('Actual placed puppet command required')
    if root==BIND:
        from native_career_target_registry import bind,selected
        t=selected(bind(e._career_cast_owner,e,context),context['target'])
        plan['state'].setdefault('status',{}).setdefault('career_tangmen_bind_nodes',{})[str(t.actor)]=dict(
            scope=tuple(context['scope']),target_generation=t.generation,before_next_attack=t.before.get('next_attack'),
            source_cast=key,until=now+5)
    if root in(BAOYU,QIANJI):
        # Retain root identity and authored animation. No Ruyan callback,
        # selection, critical/target bonus or permission is inherited.
        base=_fallback(e,root,14119001,context,plan)
        count=20 if root==QIANJI else 6;interval=.5 if root==QIANJI else .6
        finisher=root==BAOYU and 'baoyu_finisher:'+key in status
        if finisher:count=1
        stages=[]
        which='puppet'if root==QIANJI or mode=='puppet_only'else'owner'
        for n in range(1,count+1):
            st=copy.deepcopy(base);st.update(hold=interval,delay=0,open_routine=0x101,default_routine=0x101,
                semantic_ordinal=n,career_minimum_gap=0,career_actual_phase_precast_required=False)
            st['row']['_career_tangmen_channel']=dict(root=root,flow=plan['flow'],generation=plan['generation'],
                scope=tuple(context['scope']),profile=profile_fingerprint(e.profile),interval=interval,count=count,
                mode=mode,source_mode=which,puppet=copy.deepcopy(puppet),created_at=now,finisher=finisher,policy=POLICY)
            stages.append(st)
        plan['stages']=stages
    elif root==EXPLODE:
        interval=.15 if 14113100 in e.profile.get('_knack_deco_groups',())else .3
        st=_stage(e,root,root,hold=interval,delay=0)
        # The original positive root is the source for both description phases;
        # the second animation/delay are missing, so retain the same root.
        plan['stages']=[copy.deepcopy(st),copy.deepcopy(st)]
        for n,s in enumerate(plan['stages'],1):
            s.update(semantic_ordinal=n,career_minimum_gap=0,career_actual_phase_precast_required=False)
            s['row']['_career_tangmen_channel']=dict(root=root,flow=plan['flow'],generation=plan['generation'],
                scope=tuple(context['scope']),profile=profile_fingerprint(e.profile),puppet=copy.deepcopy(puppet),
                count=2,interval=interval,created_at=now,policy='LOCAL two original-root phases;ordinary second .3s,Wuqu .15s;original timing uncaptured')
    return plan

def source(e,phase,row):
    s=row.get('_career_tangmen_channel')
    if not s:return None
    if(not enabled(e,phase['root'])or s['root']!=phase['root']or s['flow']!=phase['flow']
       or s['generation']!=phase['generation']or e.generation!=s['generation']or tuple(s['scope'])!=e.scope
       or s['profile']!=profile_fingerprint(e.profile)or not any(p is phase for p in e.issued.values())):
        raise ValueError('Actual issued Tangmen phase source changed')
    return s

def source_facts(owner,e,phase,row,facts):
    from native_tangmen_followups import movement_facts
    facts=movement_facts(e,owner,facts)
    s=source(e,phase,row)
    if not s:return facts
    out=copy.deepcopy(facts);root=phase['root']
    if root==FENGHUA:
        out['fenghua_phase_multiplier']=s['multiplier'];return out
    if root==EXPLODE:
        # Cast-owned ground remains the explosion center after same-cast recall.
        from native_career_puppet_bridge import PuppetBridge
        b=getattr(owner.c,'puppet_bridge',None);p=s['puppet']
        if type(b)is not PuppetBridge or b.controller is not e or b.scope!=e.scope:
            raise ValueError('Original exploded puppet scope changed')
        b._live()
        if b.lifecycle.shadow.actor!=p['actor']:raise ValueError('Original exploded puppet identity changed')
    elif root==QIANJI or s.get('source_mode')=='puppet':
        p=_puppet(owner,e,facts)
        from native_tangmen_followups import own,cast_key,_source
        coattack=own(e.state).get('statuses',{}).get('coattack:'+cast_key(root,phase['generation'],phase['flow']))
        co_source=_source(e,cast_key(root,phase['generation'],phase['flow']),facts)if coattack else None
        same_pose=(tuple(p['position'])==co_source.ground.physical)if co_source else p['revision']==s['puppet']['revision']
        if(p['mode']!='placed'or p['actor']!=s['puppet']['actor']or not same_pose):
            raise ValueError('Original attacking puppet pose/revision changed')
    else:p=None
    if p:
        out.update(puppet=copy.deepcopy(p),puppet_attack_proven=True,damage_source='puppet',
            damage_source_actor=p['actor'],tangmen_damage_origin=tuple(p['position']))
    if root==QIANJI:out['qianji_paid_tick_event_id']=f'owned-phase:{root}:{phase["generation"]}:{phase["flow"]}:{phase["ordinal"]}'
    if root==EXPLODE:out['is_second_phase']=phase['ordinal']==2
    if root==BAOYU and s.get('finisher'):out['is_baoyu_recast_finisher']=True
    return out

def prepare_builder(e,phase,row,facts,builder):
    """One fee per issued stage,shared by every actual target in its batch."""
    s=source(e,phase,row)
    if not s or phase['root']!=QIANJI:return builder
    statuses=_status(builder.state);channel=statuses.get('qianji');key=f'{QIANJI}:{phase["generation"]}:{phase["flow"]}'
    if not channel or channel.get('cast_key')!=key or channel.get('actor')!=facts['puppet']['actor']:
        raise ValueError('Actual still-active Qianji channel required')
    token=facts['qianji_paid_tick_event_id'];paid='qianji_paid:'+token
    if paid not in statuses:
        if phase['ordinal']==1:
            # Initial10 is owned by the original sealed Cast,not a second fee.
            initial=[v for k,v in statuses.items()if k.startswith('qianji_paid:cast:')and v.get('original_cast')==key]
            if len(initial)!=1:raise ValueError('Original initial Qianji paid Cast receipt required')
        else:
            cur,mx=builder.powers[9]
            if cur<10:raise ValueError('Insufficient actual Qianji phase Jiqiao')
            builder.powers[9]=(cur-10,mx)
        statuses[paid]=dict(until=facts['now']+5,actor=channel['actor'],original_cast=key,
            source='actual issued phase same primary Store;LOCAL10 fee')
    return builder

def tick_facts(e,facts):
    """Only a committed current sequence can displace the old pure tick fee."""
    if not enabled(e,QIANJI):return facts
    from native_tangmen_followups import tick_facts as followup_facts
    from native_tangmen_followups import movement_facts
    facts=movement_facts(e,e._career_tick_owner,facts)
    facts=followup_facts(e,facts)
    binding=_status(e.fresh_state(facts['scope'])).get('bind')
    if binding:
        from native_career_target_registry import bind,selected
        registry=bind(e._career_tick_owner,e,facts)
        out=copy.deepcopy(facts);enemies=out['hostiles']
        for enemy in enemies:
            node=selected(registry,enemy['actor']);enemy['before_next_attack']=node.before.get('next_attack')
        out.update(owned_nearby_enemies=enemies,tangmen_bind_periodic_owner=True)
        target=next((t for t in enemies if t['actor']==binding['target']and t['generation']==binding['target_generation']),None)
        if target:out.update(target=target['actor'],target_generation=target['generation'],target_position=target['position'],target_control_immune=target['control_immune'])
        facts=out
    p=e.pending
    if not p or p.get('valid')is not True:return facts
    plan=p['plan']
    if plan['spell']!=QIANJI or plan['generation']!=e.generation:return facts
    seq=plan.get('_career_sequence')
    if seq is None or seq.token not in getattr(e,'_career_sequence_receipts',{}):return facts
    if not all(s['row'].get('_career_tangmen_channel',{}).get('root')==QIANJI for s in plan['stages']):return facts
    out=copy.deepcopy(facts);out['qianji_owned_phase_schedule']=True
    return out

def resolved_hit(p,primary):
    """Literal current Qianji slow is a speed lease,never a full action lock."""
    if p is None:return
    if p.issued['root']!=QIANJI or not enabled(p.controller,QIANJI):return
    e=p.controller;f=p.facts;actor=f.get('target')
    if not primary or not primary['damage']or not actor:return
    # Suppress only this exact pure request after its owner has materialized
    # it. Other debuffs and other source roots retain their own adapters.
    p.builder.actions[:]=[a for a in p.builder.actions if not(a.get('kind')=='debuff'
        and a.get('source_root')==QIANJI and a.get('feature')=='qianji.slow'
        and a.get('target')==actor and a.get('percent')==20 and a.get('seconds')==2)]
    leases=p.builder.state.setdefault('status',{}).setdefault('career_tangmen_slows',{})
    if primary['killed']or f.get('target_control_immune')is True:
        leases.pop(str(actor),None);return
    leases[str(actor)]=dict(scope=p.scope,target_generation=f['target_generation'],until=f['now']+2,
        multiplier=.8,root=QIANJI,flow=p.issued['flow'],generation=p.generation,
        policy='LOCAL original Qianji current slow20percent/2s;actual NPC movement speed only')

def finish_phase(p):
    """第二段全批结算后判定打空；空目标和所有未命中均只回复一次。"""
    e=p.controller
    if not enabled(e,EXPLODE)or p.issued['root']!=EXPLODE or p.issued['ordinal']!=2:return
    from native_career_sequence import resolve_phase_row
    row=resolve_phase_row(e,p.issued,p.facts)
    marker=source(e,p.issued,row)
    if not marker or marker['root']!=EXPLODE:return
    tag=f'explosion_second_hit:{EXPLODE}:{p.issued["generation"]}:{p.issued["flow"]}'
    if tag not in _status(p.builder.state):
        current,maximum=p.builder.powers[9];p.builder.powers[9]=(min(maximum,current+5),maximum)

def npc_speed(owner,e,actor,speed):
    """Called by the actual existing NPC movement planner,not a new timer."""
    if not enabled(e,QIANJI)or owner.c.active[0].entry_skills is not e:return speed
    s=(e.state or{}).get('status',{}).get('career_tangmen_slows',{}).get(str(actor))
    if not s or tuple(s['scope'])!=e.scope or not e.clock()<s['until']:return speed
    node=getattr(owner,'boss',None)
    generation=id(node)if node is not None and node.get('actor')==actor else None
    if generation is None:
        node=getattr(owner,'state',{}).get('mobs',{}).get(actor)
        generation=node.get('generation')if node else None
    if not node or generation!=s['target_generation']or node['hp'][0]<=0:return speed
    if type(speed)not in(int,float)or not math.isfinite(speed)or speed<0:raise ValueError('Actual NPC movement speed required')
    return max(1,int(speed*s['multiplier']))

def route_action(e,action,context):
    """Clear only this source's still-current bind,including root0 Tick."""
    if(not enabled(e,BIND)or action.get('kind')!='clear_owned_control'or action.get('feature')!='bind.cancel'
       or action.get('control')!='bind_no_movement_or_skills'or action.get('source_actor')!=e.actor):return action
    target=action.get('target');lease=(e.state or{}).get('status',{}).get('career_controls',{}).get(str(target))
    binding=_status(e.state or{}).get('bind')
    if(not lease or lease.get('source')!=BIND or lease.get('control')!='bind_no_movement_or_skills'
       or tuple(lease.get('scope',()))!=tuple(context['scope'])or not binding
       or target not in(binding['target'],*binding['other_targets'])):
        return dict(action,kind='owned_bind_already_released',source_root=BIND)
    return dict(action,kind='clear_control',source_root=BIND,cause_skill=BIND)

def bind_cleanup(e,action,context,registry,actor):
    """Release only our own exact AI deadline;later locks retain ownership."""
    if(action.get('kind')!='clear_control'or action.get('feature')!='bind.cancel'
       or action.get('source_root')!=BIND or not enabled(e,BIND)):return {}
    a=route_action(e,dict(action,kind='clear_owned_control'),context)
    if a.get('kind')!='clear_control':return {}
    base=(e.state or{}).get('status',{}).get('career_tangmen_bind_nodes',{}).get(str(actor))
    if base is None:base=(_status(e.state).get('bind')or{}).get('other_nodes',{}).get(str(actor))
    lease=(e.state or{}).get('status',{}).get('career_controls',{}).get(str(actor))
    if not base or tuple(base['scope'])!=tuple(context['scope'])or not lease:return {}
    from native_career_target_registry import selected
    t=selected(registry,actor)
    if t.generation!=base['target_generation']:return {}
    changes={};old=t.before.get('next_attack');deadline=lease['until']
    if type(base.get('before_next_attack'))in(int,float)and old==deadline:
        changes['next_attack']=max(context['now'],base['before_next_attack'])
    if t.before.get('career_control_until')==deadline:changes['career_control_until']=context['now']
    return changes

def adjust_caster(p,caster):
    if p is None or not p.facts.get('tangmen_damage_origin'):return caster
    return replace(caster,position=tuple(p.facts['tangmen_damage_origin']),
        attack_source_actor=0 if p.issued['root']==EXPLODE else p.facts['damage_source_actor'],
        adapter_notes=(*caster.adapter_notes,'LOCAL owner learned-root arithmetic at actual acknowledged puppet center'))

def finisher_retreat_source(authority,action):
    """Exact current finisher,not its original initial vertical animation.

    The authored second animation is uncaptured. Existing LOCAL retreat300
    and original four ground queries remain the sole movement arithmetic.
    """
    from native_career_motion_owner import Authority,_SEAL as MOTION_SEAL
    from native_career_cast_bridge import Cast,_SEAL as CAST_SEAL,_payload
    from native_career_sequence import resolve_phase_row
    a=authority;e=a.controller
    if(type(a)is not Authority or a.seal is not MOTION_SEAL or a.kind!='phase'or a.root!=BAOYU
       or action.get('feature')!='baoyu.recast'or action.get('mode')!='retreat'
       or e.authorize(a.packet)is not a.phase or a.phase['ordinal']!=1):return False
    row=resolve_phase_row(e,a.phase,a.original_context);s=source(e,a.phase,row)
    if not s or s.get('finisher')is not True:return False
    plan=(e.pending or{}).get('plan',{});c=plan.get('_career_cast')
    if(type(c)is not Cast or c.seal is not CAST_SEAL or c.controller is not e or c.owner is not a.owner
       or c.payload_sha256!=_payload(c)or c.generation+1!=a.generation or c.scope!=a.scope
       or(plan.get('spell'),plan.get('flow'),plan.get('generation'))!=(a.root,a.flow,a.generation)):
        return False
    before=_status(c.before_state).get('baoyu');after=_status(plan['state'])
    if(not before or not c.mechanic_context['now']<before['until']or 'baoyu'in after
       or f'baoyu_finisher:{BAOYU}:{a.generation}:{a.flow}'not in after):return False
    exact=[v for v in c.batch.actions if v.get('kind')=='delegate_mechanic'and v.get('feature')=='baoyu.recast']
    token=action.get('motion_token')
    return bool(len(exact)==1 and type(token)is str and token==exact[0].get('motion_token')
        and token==c.mechanic_context.get('backstep_motion_token')
        and c.mechanic_context.get('backstep_owner_verified')is True)

def select_targets(owner,e,packet,context,data):
    """Exact four-root source owner;never globally reinterpret native enums."""
    phase,row,registry,cast,owner_origin=data
    if(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==4 and phase['root']==14110001):
        from native_career_description_selection import _result
        return _result(owner,e,packet,context,data,(),owner_origin,
            dict(shape='acknowledged_puppet_path_owned_by_original_tick'),(),
            policy='LOCAL Qianhun original numeric leaf;200cm corridor at actual acknowledged placement;single source receipt')
    if(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==4 and phase['root']==14119001):
        from native_career_target_registry import within
        from native_career_description_selection import _result
        from native_career_area_owner import geometry
        g=geometry(row);selection=row['selection']
        if selection['modelType']!=4 or selection['method']!=2:raise ValueError('Original Ruyan rectangle selection changed')
        width=(g['width']if g['complete_raw']else 600)*1.09
        direction=cast['request']['caster_direction'];targets=[];excluded=[]
        for t in within(registry,owner_origin,g['scalar_max']):
            if not registry.private and cast['generation_map'].get(t.actor)!=t.generation:
                excluded.append((t.actor,'not_in_accepted_generation_lock'));continue
            dx=t.physical[0]-owner_origin[0];dy=t.physical[1]-owner_origin[1]
            forward=dx*math.cos(direction)+dy*math.sin(direction);lateral=-dx*math.sin(direction)+dy*math.cos(direction)
            if 0<=forward<=selection['range']and abs(lateral)<=width/2:targets.append(t)
            else:excluded.append((t.actor,'outside_current_Ruyan_width_and_front'))
        return _result(owner,e,packet,context,data,targets,owner_origin,
            dict(shape='current_Ruyan_rectangle',range=selection['range'],width=width,direction_radians=direction,original_geometry=g),excluded,
            policy='LOCAL Ruyan uncaptured base width600cm;current width+9percent=654cm;original2200cm reach and locked cast direction;center-point collision')
    s=source(e,phase,row)
    if not s:return None
    if phase['root']==FENGHUA:return None
    from native_career_target_registry import selected,within
    import native_career_area_owner as area
    facts=source_facts(owner,e,phase,row,dict(context,now=e.clock()))
    origin=tuple(facts.get('tangmen_damage_origin',owner_origin));root=phase['root'];target=context.get('target')
    reach=1400 if root==QIANJI else 600
    # 原千机矩形宽度未捕获，LOCAL600cm；从真实傀儡朝主人方向筛选所有原代次目标。
    candidates=within(registry,origin,reach)
    result=[];excluded=[];dx=owner_origin[0]-origin[0];dy=owner_origin[1]-origin[1]
    length=math.hypot(dx,dy)
    if length:dx/=length;dy/=length
    else:dx=math.cos(cast['request']['caster_direction']);dy=math.sin(cast['request']['caster_direction'])
    for t in candidates:
        reason=None;q=t.physical
        if not registry.private and cast['generation_map'].get(t.actor)!=t.generation:reason='not_in_accepted_generation_lock'
        elif q[3]!=origin[3]or math.dist(origin[:3],q[:3])>reach:reason='outside_actual_puppet_reach'
        elif root==QIANJI and not(0<=(q[0]-origin[0])*dx+(q[1]-origin[1])*dy<=reach and abs(-(q[0]-origin[0])*dy+(q[1]-origin[1])*dx)<=300):reason='outside_LOCAL_Qianji_front_rectangle'
        if reason:excluded.append((t.actor,reason))
        else:result.append(t)
    receipt='entry:'+cast['entry_prefix']+f':{phase["ordinal"]}:{phase["skill"]}'
    receipts=owner.context['casts']if registry.private else owner.state['receipts']
    if receipt in receipts:raise ValueError('Tangmen actual phase already receipted')
    g=dict(source_skill=row['id'],source_root=root,original_selection=copy.deepcopy(row['selection']),
        shape='LOCAL Qianji rectangle1400x600cm toward actual owner'if root==QIANJI else'current description original600cm sphere',
        center=origin,scalar_max=reach,damage_authority_granted=False,official_collision_formula=False,policy=POLICY)
    p=area.TargetSet(area._SEAL,owner,e,packet,phase,cast,copy.deepcopy(context),profile_fingerprint(e.profile),
        area._cast_stamp(cast),g,origin,tuple(sorted(result,key=lambda t:t.actor)),tuple(sorted(excluded)),receipt,'',
        action_read=registry.action_read)
    return replace(p,payload_sha256=area._payload(p))
