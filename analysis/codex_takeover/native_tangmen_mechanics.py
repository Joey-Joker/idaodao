"""Pure career4 description proposals; existing puppet/quote owners remain sole.

No puppet RID/model/state enum, coordinates, hidden skill permission, packet,
Store, timer or native call is invented. Cast geometry requires the existing
owner's fresh verified puppet/ground/movement facts. Unspecified costs/injury
parameters require explicit local owner values;they are never silently free.
Natural25 restore uses an opt-in LOCAL2s cadence,not proved custom-pool timing.
"""
from __future__ import annotations

import math
from native_career_mechanic_state import Draft,profile_fingerprint
from native_career_incoming_sources import finish as finish_causal_sources
import native_tangmen_fusion as fusion

CAREER=4;JI=9;DINGLI=3
ROOTS=frozenset((14101001,14103001,14122001,14108001,14109001,14110001,
    14111001,14112001,14113001,14114001,14119001,14124001,14400001))|fusion.ROOTS
PUPPET=frozenset((14110001,14112001,14113001,14122001))|fusion.ROOTS
COATTACK=frozenset((14101001,14103001,14114001,14119001))
KNACK={42102:14119100,42103:14119200,42104:14119300,
    42302:14114100,42303:14114200,42304:14114300,
    42502:14113100,42503:14113200,42504:14113300,
    42702:14112100,42703:14112200,42704:14112300,
    42902:14111100,42903:14111200,42904:14111300,
    43002:14201421,43003:14201423,43004:14201424}
POLICY='offline-tangmen-current-description-mechanics-v1'
SHORT=5.;CONTROL=2.;AREA=600.;PROOF_TOLERANCE=20.
_UNSET=object()


def _selected(d,kid):return d.selected(KNACK[kid])


def _num(value,label,*,negative=False):
    if type(value)not in(int,float)or not math.isfinite(value)or not negative and value<0:
        raise ValueError('Owned Tangmen '+label+' fact unavailable')
    return value


def _int(value,label,*,positive=False):
    if type(value)is not int or value<(1 if positive else 0):raise ValueError('Owned Tangmen '+label+' fact unavailable')
    return value


def _key(d):return str(d.root)+':'+str(_int(d.context.get('generation'),'generation'))+':'+str(_int(d.context.get('flow'),'flow'))


def _position(value):
    if not isinstance(value,(list,tuple))or len(value)!=4 or type(value[3])is not int:
        raise ValueError('Owned Tangmen physical position/layer unavailable')
    return [_num(v,'physical coordinate',negative=True)for v in value[:3]]+[value[3]]


def _distance(a,b):
    a=_position(a);b=_position(b)
    return math.dist(a[:3],b[:3])if a[3]==b[3]else math.inf


def _target(d):
    target=_int(d.context.get('target'),'target',positive=True)
    if target==d.actor:raise ValueError('Actual Tangmen enemy target required')
    return target


def _defer(d,feature,reason):d.action('defer_mechanic',feature=feature,reason=reason,policy=POLICY)


def _delegate(d,feature,owner,**values):
    d.handled.add(feature);d.action('delegate_mechanic',feature=feature,owner=owner,new_child_permission=False,**values)


def _mod(d,feature,field,value,*,operation='multiply'):
    if feature in d.context.get('already_applied_features',()):
        _delegate(d,feature,'existing selected scalar/event owner',duplicate_apply=False);return
    d.modify(field,value,operation=operation);d.handled.add(feature)


def _control(d,feature,target,kind,seconds,*,immunity=_UNSET):
    if immunity is _UNSET:immunity=d.context.get('target_control_immune')
    if type(immunity)is not bool:
        _defer(d,feature,'actual target control immunity unavailable');return False
    d.action('control_resisted'if immunity else'control',feature=feature,target=target,
        control=kind,seconds=seconds,owner_must_revalidate=True,
        source_root=14112001 if feature.startswith('bind.')else d.root)
    d.handled.add(feature);return not immunity


def _snapshot(d,*,existing=True):
    row=d.context.get('puppet')
    if type(row)is not dict or row.get('identity_verified')is not True or row.get('pose_fresh')is not True:
        raise ValueError('Fresh original owned puppet identity/pose proof required')
    if row.get('state_verified')is not True or row.get('revision_kind')!='state_transition':
        raise ValueError('Original semantic puppet mode/state-transition revision proof required')
    if row.get('owner')!=d.actor or tuple(row.get('scope',()))!=d.scope:
        raise ValueError('Foreign puppet owner/scope')
    actor=_int(row.get('actor'),'actual c.shadow actor',positive=True)
    if actor==d.actor:raise ValueError('Puppet cannot be substituted with owner actor')
    revision=_int(row.get('revision'),'actual puppet revision',positive=True)
    mode=row.get('mode')
    if mode not in('placed','following','missing'):raise ValueError('Verified semantic puppet mode unavailable')
    if existing and mode=='missing'and row.get('cosmetic_hidden')is not True:raise ValueError('Actual owned puppet is missing')
    prior=d.own['counters'].get('puppet_actor')
    if prior is not None and prior!=actor:raise ValueError('Owned puppet actor changed;reset required')
    if mode!='missing':_position(row.get('position'))
    return dict(row,actor=actor,revision=revision)


def _placed(d):
    p=_snapshot(d)
    pending=d.status('placement_pending')
    if pending:
        if(not(p['actor']==pending['actor']and p['mode']=='placed'and p.get('ground_verified')is True
           and p.get('arrived')is True and p['revision']>pending['after_revision']
           and _distance(p['position'],pending['position'])<=PROOF_TOLERANCE)):
            raise ValueError('Puppet placement still awaiting actual arrival confirmation')
        d.remove_status('placement_pending')
    if p['mode']!='placed'or p.get('ground_verified')is not True:
        raise ValueError('Actual placed/ground-proved puppet required')
    invalid=d.own['counters'].get('placement_invalid_revision',-1)
    if p['revision']<=invalid:raise ValueError('Old puppet placement awaiting actual recall/replacement')
    d.own['counters']['puppet_actor']=p['actor']
    d.set_status('puppet_placed',86400,actor=p['actor'],position=p['position'],revision=p['revision'],
                 policy='existing scene-local lease;fresh owner proof still required for every use')
    return p


def _end_bind(d,old,reason):
    if old.get('qisha')is True:
        d.handled.add('bind.cancel');return
    for target in [old['target'],*old.get('other_targets',[])]:
        d.action('clear_owned_control',feature='bind.cancel',target=target,control='bind_no_movement_or_skills',
                 source_actor=d.actor,reason=reason,source_root=14112001)
    if _selected(d,42702):
        if d.context.get('target')==old['target']and d.context.get('target_position')is not None:
            _control(d,'bind.wuqu_end',old['target'],'knockdown',CONTROL)
        else:_defer(d,'bind.wuqu_end','actual original target pose/immunity facts unavailable at expiry')
    d.handled.add('bind.cancel')


def _cancel_bind(d,reason):
    old=d.remove_status('bind')
    if old:_end_bind(d,old,reason)


def _injury(d,target,layers,feature):
    cap=d.context.get('explicit_local_injury_cap');seconds=d.context.get('explicit_local_injury_seconds')
    if type(cap)is not int or cap<layers or cap>255 or type(seconds)not in(int,float)or not 0<seconds<=86400:
        _defer(d,feature,'original injury Buff/cap/duration absent;explicit local cap/duration required');return
    old=d.status('injury:'+str(target));count=min(cap,(old['layers']if old else 0)+layers)
    d.set_status('injury:'+str(target),seconds,target=target,layers=count,source_actor=d.actor,
                 policy='explicit local injury stack metadata;no invented original Buff ID or DoT amount')
    d.action('internal_injury',feature=feature,target=target,layers=count,added=layers,seconds=seconds,
             source_actor=d.actor,original_buff_id=None,cap=cap)
    d.handled.add(feature)


def _advance_ruyan(d):
    ready=d.own['counters'].get('ruyan_ready_at')
    if ready is not None and d.now>=ready and not d.status('ruyan_ready'):
        d.set_status('ruyan_ready',86400,policy='single scene-local ready charge;never accumulate multiple charges')
        d.action('skill_ready',feature='ruyan.timer',root=14119001,ready=True)


def _reduce_ruyan(d,seconds,feature):
    ready=d.own['counters']['ruyan_ready_at'];d.own['counters']['ruyan_ready_at']=max(d.now,ready-seconds)
    _advance_ruyan(d);d.handled.add(feature)


def _coattack(d):
    shape=d.status('xingshen')
    if d.root not in COATTACK or not shape:return
    if d.context.get('coattack_owner_admitted')is not True:
        _defer(d,'shape.coattack','actual existing cooperator phase admission missing');return
    puppet=_snapshot(d)
    _cancel_bind(d,'accepted coattack')
    remaining=shape['uses']-1
    if remaining:
        shape['uses']=remaining;d.own['statuses']['xingshen']=shape
    else:d.remove_status('xingshen')
    d.set_status('coattack:'+_key(d),SHORT,actor=puppet['actor'])
    _delegate(d,'shape.coattack','existing CareerPuppet/native_puppet_protocol/original accepted phases',root=d.root,puppet_actor=puppet['actor'])
    if d.context.get('coattack_placement_owner_verified')is True:
        position=_position(d.context.get('coattack_puppet_position'))
        d.set_status('placement_pending',SHORT,actor=puppet['actor'],position=position,after_revision=puppet['revision'])
        _delegate(d,'shape.reposition','existing original puppet/ground/motion owner',position=position,puppet_actor=puppet['actor'])
    else:_defer(d,'shape.reposition','fresh verified ground placement plan required;do not assume target position')


def _explode_cost(d):
    paid=d.context.get('baotianxing_cost_owner')
    if paid=='existing':
        if d.context.get('baotianxing_cost_confirmed')is not True:
            raise ValueError('Existing explosive cost commit/preflight proof unavailable')
        _delegate(d,'explosion.cost','existing original/local resource owner',duplicate_cost=False);return
    if paid!='local':raise ValueError('Explicit original or local explosive cost owner required')
    base=_int(d.context.get('explicit_local_baotianxing_cost'),'explicit local explosive base cost',positive=True)
    amount=max(0,base-(20 if _selected(d,42502)else 0))
    d.spend(JI,amount);d.handled.add('explosion.cost')


def _initial_qianji_cost(d):
    owner=d.context.get('qianji_cost_owner')
    if owner=='local':
        cost=_int(d.context.get('explicit_local_qianji_cost_per_tick'),'explicit local Qianji tick cost',positive=True)
        d.spend(JI,cost)
    elif owner=='existing'and d.context.get('qianji_tick_cost_confirmed')is True:
        _delegate(d,'qianji.initial_cost','existing confirmed resource owner',duplicate_cost=False)
    else:raise ValueError('Actual initial Qianji cost admission required;nozero-resource teleport')
    d.handled.add('qianji.initial_cost')


def _cast(d):
    if d.context.get('accepted')is not True:raise ValueError('Actual owned accepted Tangmen cast required')
    if d.root not in d.profile.get('skills',()):raise ValueError('Learned Tangmen root required')
    if not d.once('cast:'+_key(d)):return
    root=d.root
    if root==14112001 and _selected(d,42703)and d.context.get('target_is_player')is not False:
        raise ValueError('Qisha Bind requires an explicitly verified non-player target')
    if fusion.cast(d):return
    puppet_skill=root in PUPPET or root==14103001 and _selected(d,43003)
    active_baoyu=d.status('baoyu')
    if root not in(14103001,14111001)and active_baoyu and active_baoyu['mode']!='puppet_only':
        parallel=(puppet_skill and 14124001 in d.profile.get('skills',())
                  and d.context.get('parallel_owner_admitted')is True)
        if not parallel:
            d.remove_status('baoyu');d.action('stop_owned_channel',feature='baoyu.other_cast',root=14103001,reason='accepted different owner skill')
    if root in(14101001,14112001,14114001):_target(d)
    if root!=14114001 and not(puppet_skill and 14124001 in d.profile.get('skills',())and d.context.get('parallel_owner_admitted')is True):d.remove_status('fenghua_stationary')
    if (puppet_skill or root==14111001)and root!=14112001:_cancel_bind(d,'accepted puppet skill')
    if puppet_skill and 14124001 in d.profile.get('skills',())and d.context.get('dark_skill_active')is True:
        _delegate(d,'konghe.parallel','existing shared pending/Skills owner',request_parallel_with_dark_skill=True)
    if root==14110001:
        puppet=_snapshot(d)
        if d.context.get('placement_owner_verified')is not True:
            raise ValueError('Fresh original ground/path placement plan required')
        position=_position(d.context.get('requested_puppet_position'))
        if _distance(d.context.get('position'),position)>2200:raise ValueError('Original22m puppet placement range exceeded')
        d.remove_status('puppet_placed')
        d.set_status('placement_pending',SHORT,actor=puppet['actor'],position=position,after_revision=puppet['revision'])
        _delegate(d,'puppet.place','existing CareerPuppet/native_puppet_protocol/native motion owner',
                  puppet_actor=puppet['actor'],position=position,path_damage_requires_actual_hits=True)
        return
    if root==14108001:
        if d.context.get('in_battle')is not False:raise ValueError('Wuqingying requires proved nonbattle status')
        puppet=_snapshot(d,existing=False)
        if type(puppet.get('displayed'))is not bool:raise ValueError('Actual puppet display state unavailable')
        show=not puppet['displayed'];d.own['counters']['display_requested']=show
        _delegate(d,'puppet.display','existing CareerPuppet display/cosmetic owner',show=show,puppet_actor=puppet['actor'])
        return
    if root==14109001:
        _cancel_bind(d,'accepted Shape/Spirit coattack skill')
        d.set_status('xingshen',20,uses=3);d.change(JI,40)
        if 14103001 in d.profile['skills']:d.cooldown(14103001,reset=True)
        d.handled.add('shape.arm20_uses3_restore40');return
    if root==14111001:
        if d.status('self_substitute'):raise ValueError('Active substitute cannot refresh its2s immunity')
        if d.now<d.own['counters'].get('self_sub_ready_at',0):raise ValueError('Original/selected substitute cooldown still active')
        puppet=_snapshot(d)
        if puppet['mode']=='missing'or puppet.get('displayed')is True:
            _delegate(d,'puppet.restore','existing original entity lifecycle',puppet_actor=puppet['actor'])
        cooldown=32 if _selected(d,42902)else 34
        if _selected(d,42904):
            controlled=d.context.get('controlled')
            if controlled is False:cooldown=19
            elif type(controlled)is not bool:_defer(d,'substitute.pojun_cooldown','actual controlled fact missing;no15s reduction')
        d.own['counters']['self_sub_ready_at']=d.now+cooldown
        d.set_status('self_substitute',2,actor=puppet['actor'])
        d.action('clear_control',feature='substitute.cleanse',target=d.actor,states=['suppression','airborne','movement_control'])
        d.action('set_cooldown',feature='substitute.cooldown',root=root,total_ms=cooldown*1000)
        _delegate(d,'substitute.model','existing original puppet/stealth behavior owner',puppet_actor=puppet['actor'],seconds=2)
        if _selected(d,42902):
            d.action('clear_control',feature='substitute.wuqu',target=d.actor,states=['dingli_broken'],remove_dingli_break=True)
            d.handled.add('substitute.wuqu')
        baoyu=d.status('baoyu')
        if baoyu and baoyu['mode']!='puppet_only':
            d.remove_status('baoyu');d.action('stop_owned_channel',feature='baoyu.substitute_interrupt',root=14103001,reason='actual owner substitution')
        if _selected(d,42903):
            d.action('delegate_motion',feature='substitute.qisha_backstep',skill=root,
                direction='backward',centimeters=300,
                policy='LOCAL uncaptured behavior141323 displacement uses existing owned ground retreat300cm')
            d.handled.add('substitute.qisha_backstep')
        if _selected(d,42904):
            d.own['counters']['sub_auto_explosion']=dict(at=d.now+2,expires=d.now+7,
                actor=puppet['actor'],cast_key=_key(d),done=False)
        d.handled.add('substitute.two_seconds');return
    if root==14103001:
        old=d.status('baoyu')
        if old:
            if d.context.get('backstep_owner_verified')is not True or not isinstance(d.context.get('backstep_motion_token'),str):
                raise ValueError('Original owner-verified backward-jump motion lease required')
            d.remove_status('baoyu');d.set_status('baoyu_finisher:'+_key(d),SHORT)
            d.action('allow_recast',feature='baoyu.recast',root=root,once=True,bypass_base_cooldown=True)
            _delegate(d,'baoyu.recast','existing original backstep/phase owner',motion_token=d.context['backstep_motion_token'],damage_multiplier=1.5)
            return
        mode='puppet_only'if _selected(d,43003)or _selected(d,43004)else'owner'
        puppet=_snapshot(d)if mode!='owner'else None
        d.set_status('baoyu',4,mode=mode,actor=puppet['actor']if puppet else None,transferred=False,replacement_bonus=1.)
        _delegate(d,'baoyu.channel','existing original owned channels',seconds=4,interval_ms=600,mode=mode,
                  puppet_actor=puppet['actor']if puppet else None,no_synthetic_hits=True)
        if _selected(d,43002):d.action('set_cooldown',feature='baoyu.wuqu_cd',root=root,total_ms=15000)
    elif root==14122001:
        channel=d.status('qianji')
        if channel:
            puppet=_placed(d)
            if puppet['actor']!=channel['actor']:raise ValueError('Qianji source puppet changed')
            if d.context.get('swap_owner_verified')is not True:raise ValueError('Actual owner swap/ground proof required')
            destination=_position(d.context.get('swap_destination'))
            if _distance(destination,puppet['position'])>PROOF_TOLERANCE:raise ValueError('Swap destination differs from actual puppet pose')
            d.remove_status('qianji');d.set_status('qianji_swap_cooldown',25)
            d.action('allow_recast',feature='qianji.teleport',root=root,once=True,bypass_base_cooldown=True)
            d.action('allow_controlled_cast',feature='qianji.teleport',states=['suppression','airborne'])
            _delegate(d,'qianji.teleport','existing original movement/ground owner',puppet_actor=puppet['actor'],
                      destination=destination,mode='owner_to_verified_puppet_not_invented_exchange')
            d.action('set_cooldown',feature='qianji.teleport_cd',root=root,total_ms=25000)
            return
        if d.status('qianji_swap_cooldown'):raise ValueError('Qianji25s post-teleport cooldown active')
        puppet=_placed(d)
        _initial_qianji_cost(d)
        token=d.context.get('event_id')
        if type(token)is not str or not token:raise ValueError('Owned initial channel event identity required')
        d.set_status('qianji_paid:'+token,SHORT,actor=puppet['actor'],original_cast=_key(d))
        d.set_status('qianji',10,actor=puppet['actor'],next_tick=d.now+.5,cast_key=_key(d))
        _delegate(d,'qianji.channel','existing actual puppet phase owner',puppet_actor=puppet['actor'],seconds=10,interval_ms=500,
                  initial_paid_tick_event_id=token,each_tick_requires_owned_cost_admission=True,no_synthetic_hits=True)
    elif root==14112001:
        puppet=_placed(d);target=_target(d)
        if _distance(puppet['position'],d.context.get('target_position'))>AREA:raise ValueError('Target outside local verified puppet neighborhood')
        if _distance(d.context.get('position'),d.context.get('target_position'))>3000:raise ValueError('Original30m binding tether exceeded')
        _cancel_bind(d,'new accepted binding')
        qisha=_selected(d,42703)
        if qisha or _control(d,'bind.start',target,'bind_no_movement_or_skills',5):
            d.set_status('bind',5,target=target,target_generation=d.context.get('target_generation'),
                puppet_actor=puppet['actor'],qisha=qisha,spread_done=False,next_dot=d.now+1,other_targets=[],other_nodes={})
        if _selected(d,42702):
            _delegate(d,'bind.wuqu_cd','existing original selected CD overlay',delta_ms=-3000,duplicate_apply=False)
    elif root==14113001:
        puppet=_placed(d);_explode_cost(d)
        d.set_status('explosion:'+_key(d),SHORT,actor=puppet['actor'])
        d.action('allow_controlled_cast',feature='explosion.controlled',states=['suppression','airborne'])
        _delegate(d,'explosion.phases','existing original private/public phase owner',puppet_actor=puppet['actor'],
                  second_phase_earlier=_selected(d,42502))
        if not _selected(d,42504):
            d.own['counters']['placement_invalid_revision']=puppet['revision'];d.remove_status('puppet_placed')
            _delegate(d,'explosion.recall','existing actual puppet state owner',puppet_actor=puppet['actor'])
    elif root==14114001:
        if _selected(d,42303):
            if d.context.get('moving')is not False:raise ValueError('Qisha Fenghua forbids moving or unknown movement state')
            d.set_status('fenghua_stationary',SHORT,position=d.context['position'])
    elif root==14119001:
        _advance_ruyan(d)
        if d.status('ruyan_ready'):
            d.remove_status('ruyan_ready');d.set_status('ruyan_enhanced:'+_key(d),SHORT)
            d.own['counters']['ruyan_ready_at']=d.now+(6 if _selected(d,42102)else 7)
            d.action('skill_ready',feature='ruyan.consume_ready',root=root,ready=False)
            _delegate(d,'ruyan.enhanced','existing original skill branch/behavior owner',enhanced=True)
    elif root==14400001:
        _delegate(d,'xp.existing','existing Entry/private/public XP cost and phase owner',duplicate_cost=False,no_synthetic_hits=True)
    if root==14101001:_delegate(d,'xingyu.three','existing Entry/original14101101..14101301 owner',count=3,no_synthetic_hits=True)
    _coattack(d)


def _before_damage(d):
    if d.root in fusion.ROOTS:fusion.before_damage(d)
    if d.root not in d.profile.get('skills',()):raise ValueError('Learned Tangmen damage root required')
    _target(d)
    if d.root==14103001:
        finisher=d.status('baoyu_finisher:'+_key(d))
        if d.context.get('is_baoyu_recast_finisher')is True:
            if not finisher:raise ValueError('Owned current Baoyu finisher lease required')
            _mod(d,'baoyu.recast_damage','damage_multiplier',1.5)
        else:
            channel=d.status('baoyu')
            if not channel:raise ValueError('Current owned Baoyu channel unavailable')
            source=d.context.get('damage_source')
            if source not in('owner','puppet'):raise ValueError('Actual Baoyu damage source unavailable')
            if source=='owner'and channel['mode']=='puppet_only':raise ValueError('Owner body no longer owns Baoyu damage')
            if source=='puppet':
                puppet=_snapshot(d)
                if(d.context.get('puppet_attack_proven')is not True or channel['mode']=='owner'
                    or puppet['actor']!=channel['actor']):raise ValueError('Actual original puppet Baoyu phase proof required')
                if _selected(d,43003):
                    target_is_player=d.context.get('target_is_player')
                    if target_is_player is False:_mod(d,'baoyu.qisha_npc_damage','damage_multiplier',3.)
                    elif target_is_player is not True:_defer(d,'baoyu.qisha_npc_damage','actual target player kind unavailable')
    if d.root==14122001:
        channel=d.status('qianji');puppet=_snapshot(d)
        if not channel or puppet['actor']!=channel['actor']or d.context.get('puppet_attack_proven')is not True:
            raise ValueError('Actual current Qianji puppet phase required')
        token=d.context.get('qianji_paid_tick_event_id')
        paid=d.status('qianji_paid:'+token)if type(token)is str else None
        if(not paid or paid['actor']!=puppet['actor']or paid['original_cast']!=channel['cast_key']
            or _key(d)!=channel['cast_key']):
            raise ValueError('Actual previously admitted Qianji tick cost receipt required')
    if d.root==14113001:
        lease=d.status('explosion:'+_key(d));auto=d.status('automatic_explosion')
        if lease is None:
            if not auto or d.context.get('automatic_explosion_parent')!=auto['parent_cast']:
                raise ValueError('Actual owned explosive cast or admitted automatic followup required')
            lease=auto
        puppet=_snapshot(d)
        if puppet['actor']!=lease['actor']or d.context.get('puppet_attack_proven')is not True:
            raise ValueError('Actual original explosive puppet phase proof required')
    if d.root==14113001 and _selected(d,42503):
        count=d.context.get('target_count')
        if type(count)is int and count==1:_mod(d,'explosion.qisha','damage_multiplier',2.)
        elif type(count)is not int:_defer(d,'explosion.qisha','actual target count unavailable')
    if d.root==14113001 and d.context.get('target_super_armor')is True:
        _mod(d,'explosion.longzhu_superarmor','damage_multiplier',1.44)
    if d.root==14114001:
        if 'fenghua_phase_multiplier'in d.context:
            _mod(d,'fenghua.current_total2.5','damage_multiplier',d.context['fenghua_phase_multiplier'])
        if _selected(d,42303):
            stationary=d.status('fenghua_stationary')
            if not stationary or d.context.get('moving')is True or tuple(d.context['position'])!=tuple(stationary['position']):
                raise ValueError('Qisha Fenghua interrupted by actual owner movement')
        if _selected(d,42302):
            _mod(d,'fenghua.wuqu_crit','crit_add',.25,operation='add')
        if _selected(d,42304):_mod(d,'fenghua.pojun_damage','damage_multiplier',1.5)
        _delegate(d,'fenghua.drinking','existing original20percent/double/critical/elite-kill owner',duplicate_apply=False)
    if d.root==14119001:
        if type(d.context.get('target_count'))is int and d.context['target_count']==1:
            _mod(d,'ruyan.single','damage_multiplier',2.)
            _mod(d,'ruyan.longzhu_single','damage_multiplier',1.1)
        elif type(d.context.get('target_count'))is int and d.context['target_count']>1:
            _mod(d,'ruyan.longzhu_multiple','damage_multiplier',1.2)
        elif type(d.context.get('target_count'))is not int:_defer(d,'ruyan.single','actual target count unavailable')
        if d.status('ruyan_enhanced:'+_key(d)):_mod(d,'ruyan.enhanced_crit','crit_add',.5,operation='add')
    from native_tangmen_bind_shared import own_damage_factor
    factor=own_damage_factor(d.profile,d.own,d.scope,d.context['target'],d.context.get('target_generation'),
        target_is_player=d.context.get('target_is_player'),now=d.now)
    if factor!=1:_mod(d,'bind.qisha_vulnerable','damage_multiplier',factor)


def _hit(d):
    if fusion.hit(d):return
    if d.root not in d.profile.get('skills',())or d.context.get('hit')is not True:
        raise ValueError('Actual learned Tangmen impact required')
    target=_target(d);ordinal=_int(d.context.get('ordinal'),'actual impact ordinal',positive=True);cast=_key(d)
    if d.root==14103001 and d.once('baoyu_longzhu:'+cast+':'+str(ordinal)+':'+str(target)+':'+str(d.context.get('damage_source_actor',d.actor))):
        d.change(JI,5);d.handled.add('baoyu.longzhu_restore')
    if d.root==14101001 and d.status('coattack:'+cast):
        phase=d.context.get('actual_skill_id')
        if phase not in(14101101,14101201,14101301):
            _defer(d,'xingyu.coattack_injury','actual original Star-Rain phase ID required')
        elif phase==14101101 and d.context.get('target_is_player')is True and d.once('xingyu_injury:'+cast+':'+str(target)):
            _injury(d,target,1,'xingyu.coattack_injury')
        elif type(d.context.get('target_is_player'))is not bool:_defer(d,'xingyu.coattack_injury','actual player/NPC fact missing')
    if d.root==14122001:
        channel=d.status('qianji');puppet=_snapshot(d)
        token=d.context.get('qianji_paid_tick_event_id')
        paid=d.status('qianji_paid:'+token)if type(token)is str else None
        if(not channel or puppet['actor']!=channel['actor']or d.context.get('puppet_attack_proven')is not True
            or not paid or paid['actor']!=puppet['actor']or paid['original_cast']!=channel['cast_key']
            or _key(d)!=channel['cast_key']):
            raise ValueError('Current actual Qianji impact and paid tick receipt required')
        d.action('debuff',feature='qianji.slow',target=target,effect='slow',seconds=CONTROL,percent=20,
                 policy='LOCAL missing slow20percent and existing2s short-control duration')
        d.handled.add('qianji.slow')
    if d.root==14119001:
        enhanced=d.status('ruyan_enhanced:'+cast)
        if enhanced:
            _control(d,'ruyan.enhanced_launch',target,'knockup',CONTROL)
            if _selected(d,42104)and type(d.context.get('target_count'))is int and d.context['target_count']>1:
                key='ruyan_gain:'+cast;history=d.status(key)or dict(targets=[],total=0)
                if target not in history['targets']:
                    gain=min(6,30-history['total']);d.change(JI,gain);history['targets'].append(target);history['total']+=gain
                    d.set_status(key,SHORT,targets=history['targets'],total=history['total']);d.handled.add('ruyan.pojun_restore')
            elif _selected(d,42104)and type(d.context.get('target_count'))is not int:
                _defer(d,'ruyan.pojun_restore','actual multiple-target hit count required')
        if _selected(d,42103):
            if d.context.get('target_is_player')is False and d.once('ruyan_qisha:'+cast):
                _reduce_ruyan(d,3,'ruyan.qisha_timer')
            elif type(d.context.get('target_is_player'))is not bool:
                _defer(d,'ruyan.qisha_timer','actual non-player hit fact required')
    if d.root==14114001:
        if _selected(d,42303):
            if d.context.get('target_is_player')is False and d.once('fenghua_qisha:'+cast+':'+str(ordinal)):
                d.cooldown(14114001,reset=True);d.handled.add('fenghua.qisha_cd')
            elif type(d.context.get('target_is_player'))is not bool:
                _defer(d,'fenghua.qisha_cd','actual non-player hit fact required')
        if _selected(d,42302)and ordinal==3 and d.once('fenghua_wuqu:'+cast):
            d.own['counters']['ruyan_ready_at']=d.now;_advance_ruyan(d);d.handled.add('fenghua.wuqu_third')
        if _selected(d,42304)and d.context.get('drinking_triggered')is True and d.once('fenghua_pojun:'+cast):
            current,maximum=d.pair(JI);d.change(JI,maximum-current)
            d.cooldown(14101001,reset=True);d.cooldown(14109001,reset=True);d.handled.add('fenghua.pojun_drinking')
        if d.context.get('killed')is True and d.context.get('target_is_elite')is True:
            d.cooldown(14114001,reset=True)
            _delegate(d,'fenghua.elite_kill','existing actual elite kill/reward owner',recover_hp=True,recover_small_xp=True,amounts_not_invented=True)
    if d.root==14113001 and d.context.get('is_second_phase')is True:
        d.set_status('explosion_second_hit:'+cast,SHORT)
        if _selected(d,42502):_control(d,'explosion.wuqu_launch',target,'knockup',CONTROL)
        if _selected(d,42504)and d.once('explosion_pojun:'+cast+':'+str(target)):
            _reduce_ruyan(d,2,'explosion.pojun_ready')


def _incoming(d):
    _num(d.context.get('damage'),'actual incoming damage')
    sub=d.status('self_substitute')
    if sub:
        if d.context.get('pierces_immunity')is False:
            _mod(d,'substitute.immunity','damage_multiplier',0,operation='replace')
            d.action('prevent_damage',feature='substitute.immunity',target=d.actor,owner_must_bypass_minimum_damage_floor=True)
            d.action('prevent_control',feature='substitute.immunity',target=d.actor)
        else:_defer(d,'substitute.immunity','actual immunity-piercing fact unavailable or bypasses')
    baoyu=d.status('baoyu')
    if not baoyu or not _selected(d,43002)or baoyu.get('transferred')or baoyu['mode']=='puppet_only':return
    if d.context.get('attacker_is_player') is True and d.context.get('hit') is not True:return
    if d.context.get('pierces_immunity')is not False:
        _defer(d,'baoyu.wuqu_counter','actual nonpiercing hit fact unavailable');return
    try:puppet=_snapshot(d)
    except ValueError:
        _defer(d,'baoyu.wuqu_counter','actual existing puppet proof unavailable;nofree immunity');return
    attacker=_int(d.context.get('attacker'),'actual attacker',positive=True)
    _mod(d,'baoyu.wuqu_counter','damage_multiplier',0,operation='replace')
    d.action('prevent_damage',feature='baoyu.wuqu_counter',target=d.actor,owner_must_bypass_minimum_damage_floor=True)
    d.action('prevent_control',feature='baoyu.wuqu_counter',target=d.actor)
    baoyu.update(mode='puppet_only',transferred=True,actor=puppet['actor']);d.own['statuses']['baoyu']=baoyu
    _delegate(d,'baoyu.wuqu_transfer','existing original puppet Baoyu phase owner',puppet_actor=puppet['actor'],keep_original_until=baoyu['until'])
    _control(d,'baoyu.wuqu_suppress',attacker,'suppression',1.5,immunity=d.context.get('attacker_control_immune'))
    _injury(d,attacker,2,'baoyu.wuqu_injury2')


def _tick(d):
    _advance_ruyan(d)
    if d.now>=d.own['counters']['jiqiao_next_restore']:
        d.own['counters']['jiqiao_next_restore']=d.now+2
        owner=d.context.get('jiqiao_restore_owner')
        if owner=='local':d.change(JI,25);d.handled.add('jiqiao.local25_per2s')
        elif owner=='existing':_delegate(d,'jiqiao.restore','existing original/local resource owner',duplicate_restore=False)
        else:_defer(d,'jiqiao.restore','original custom interval unknown;choose explicit local2s or existing owner')
    snapshot=d.context.get('puppet')
    if snapshot is not None and snapshot.get('pose_fresh')is not True:
        _defer(d,'puppet.pending_transport','actual puppet transport awaits acknowledgement;no new pose claimed')
    elif snapshot is not None:
        p=_snapshot(d,existing=False)
        if p['mode']=='missing':
            for tag in('puppet_placed','placement_pending','qianji'):d.remove_status(tag)
            baoyu=d.status('baoyu')
            if baoyu and baoyu['mode']!='owner':d.remove_status('baoyu')
            _cancel_bind(d,'actual puppet disappeared')
            # Never erase self_sub_ready_at or create/refresh self_substitute.
            d.handled.add('puppet.loss_no_immunity_refresh')
        else:
            if d.context.get('in_battle')is True and p.get('displayed')is True and d.once('display_recall:'+str(p['actor'])+':'+str(p['revision'])):
                _delegate(d,'puppet.battle_display_recall','existing cosmetic puppet owner',show=False,puppet_actor=p['actor'])
                d.own['counters']['display_requested']=False
            pending=d.status('placement_pending')
            if(pending and p['actor']==pending['actor']and p['mode']=='placed'and p.get('ground_verified')is True
               and p.get('arrived')is True and p['revision']>pending['after_revision']
               and _distance(p['position'],pending['position'])<=PROOF_TOLERANCE):
                d.remove_status('placement_pending');_placed(d);d.handled.add('puppet.arrived')
    binding=d.status('bind')
    if binding:
        position=d.context.get('target_position')
        if d.context.get('target')!=binding['target']or position is None:
            _defer(d,'bind.tether','fresh original bound target pose unavailable')
        elif _distance(d.context.get('position'),position)>3000:_cancel_bind(d,'original30m tether exceeded')
        else:
            if _selected(d,42704)and not binding['spread_done']and d.now>=binding['until']-4:
                enemies=d.context.get('owned_nearby_enemies')
                if d.context.get('owned_enemies_verified')is not True or not isinstance(enemies,list):
                    _defer(d,'bind.pojun_spread','actual nearby hostile roster/poses required')
                else:
                    for enemy in enemies:
                        actor=enemy.get('actor')
                        if type(actor)is not int or actor in(d.actor,binding['target'])or enemy.get('alive')is not True:continue
                        if _distance(enemy.get('position'),position)>AREA:continue
                        if _control(d,'bind.pojun_spread',actor,'bind_no_movement_or_skills',binding['until']-d.now,immunity=enemy.get('control_immune')):
                            binding['other_targets'].append(actor)
                            binding['other_nodes'][str(actor)]=dict(target_generation=enemy.get('generation'),
                                before_next_attack=enemy.get('before_next_attack'),scope=d.scope)
                    binding['spread_done']=True;d.own['statuses']['bind']=binding
            if _selected(d,42704)and d.now>=binding['next_dot']:
                binding['next_dot']=d.now+1;d.own['statuses']['bind']=binding
                if d.context.get('tangmen_bind_periodic_owner')is True:
                    for actor in [binding['target'],*binding['other_targets']]:
                        enemy=next((t for t in d.context['owned_nearby_enemies']if t['actor']==actor),None)
                        generation=binding['target_generation']if actor==binding['target']else binding['other_nodes'][str(actor)]['target_generation']
                        if not enemy or enemy['generation']!=generation:continue
                        d.action('owned_periodic_damage',feature='bind.pojun_dot',source_root=14112001,
                            coefficient_from_root=14119001,multiplier=.2,target=actor,target_generation=generation,
                            trigger_recursive=False,coefficient_policy='LOCAL missing Bind periodic coefficient uses learned Ruyan numeric leaf x0.2 each1s;no Ruyan skill bonuses',
                            tangmen_bind_periodic=True)
                    d.handled.add('bind.pojun_dot')
                elif type(d.context.get('explicit_local_bind_dot_damage'))is int and d.context['explicit_local_bind_dot_damage']>0:
                    for actor in [binding['target'],*binding['other_targets']]:
                        d.action('owned_periodic_damage',feature='bind.pojun_dot',target=actor,amount=d.context['explicit_local_bind_dot_damage'],
                                 owner_must_revalidate=True,policy='explicit LOCAL damage;observed1s cadence')
                    d.handled.add('bind.pojun_dot')
                else:_defer(d,'bind.pojun_dot','original damage amount unknown;explicit local owner amount required')
    channel=d.status('qianji')
    if channel and d.now>=channel['next_tick']and d.context.get('qianji_owned_phase_schedule')is not True:
        try:p=_placed(d)
        except ValueError:
            d.remove_status('qianji');_defer(d,'qianji.tick','fresh placed puppet unavailable');p=None
        if p:
            owner=d.context.get('qianji_cost_owner');admitted=False
            if owner=='local':
                cost=_int(d.context.get('explicit_local_qianji_cost_per_tick'),'explicit local Qianji tick cost',positive=True)
                if d.pair(JI)[0]>=cost:d.spend(JI,cost);admitted=True
                else:d.remove_status('qianji');d.action('stop_owned_channel',feature='qianji.empty',root=14122001,reason='insufficient_jiqiao')
            elif owner=='existing'and d.context.get('qianji_tick_cost_confirmed')is True:admitted=True
            else:d.remove_status('qianji');_defer(d,'qianji.tick','cost owner unavailable;nofree ticks')
            if admitted:
                channel['next_tick']=d.now+.5;d.own['statuses']['qianji']=channel
                token=d.context.get('event_id')
                if type(token)is not str or not token:raise ValueError('Owned unique channel tick event identity required')
                d.set_status('qianji_paid:'+token,SHORT,actor=p['actor'],original_cast=channel['cast_key'])
                _delegate(d,'qianji.tick','existing accepted actual puppet phase owner',puppet_actor=p['actor'],
                          original_cast=channel['cast_key'],paid_tick_event_id=token,one_tick_only=True,damage_requires_actual_impact=True)
    stationary=d.status('fenghua_stationary')
    if stationary:
        if d.context.get('moving')is True and d.context.get('fenghua_native_active')is True:
            d.remove_status('fenghua_stationary')
            d.action('stop_owned_channel',feature='fenghua.qisha_move_cancel',root=14114001,reason='actual_owner_movement')
        elif d.context.get('fenghua_native_active')is False:d.remove_status('fenghua_stationary')
    auto=d.own['counters'].get('sub_auto_explosion')
    if auto and not auto['done']and d.now>=auto['at']:
        if d.now>=auto['expires']:auto['done']=True
        elif 14113001 not in d.profile.get('skills',()):
            _defer(d,'substitute.pojun_auto','explosion root not learned;no hidden permission grant')
            auto['done']=True
        elif d.context.get('automatic_baotianxing_owner_admitted')is True:
            try:p=_snapshot(d);_explode_cost(d)
            except ValueError:_defer(d,'substitute.pojun_auto','actual puppet/automatic-phase cost admission unavailable')
            else:
                if p['actor']!=auto['actor']:raise ValueError('Automatic substitute explosion puppet changed')
                auto['done']=True
                d.set_status('automatic_explosion',SHORT,actor=p['actor'],parent_cast=auto['cast_key'])
                _delegate(d,'substitute.pojun_auto','existing original admitted automatic followup owner',root=14113001,
                          puppet_actor=p['actor'],parent_cast=auto['cast_key'])
        else:_defer(d,'substitute.pojun_auto','automatic original phase permission unavailable;not learned C2S grant')
        d.own['counters']['sub_auto_explosion']=auto


def evaluate(event,profile,state,context):
    if profile.get('id')!=CAREER:raise ValueError('Tangmen mechanics career4 only')
    if event not in('cast','hit','incoming','tick','before_damage','reset'):raise ValueError('Unknown Tangmen event')
    before=state.get('career_semantics',{}).get('4',{}).get('statuses',{})
    d=Draft(event,profile,state,context)
    if event!='reset'and d.pair(0)[0]==0:raise ValueError('Dead Tangmen requires existing owner reset')
    if d.duplicate:return finish_causal_sources(d)
    oldscope=d.own.get('scope');stamp=profile_fingerprint(profile)
    if event!='reset'and oldscope is not None and tuple(oldscope)!=d.scope:raise ValueError('Tangmen scope changed;owner reset required')
    if event!='reset'and d.own.get('profile_sha',stamp)!=stamp:raise ValueError('Tangmen profile changed;owner reset required')
    d.own['scope']=list(d.scope);d.own['profile_sha']=stamp
    d.own['counters'].setdefault('ruyan_ready_at',d.now+(6 if _selected(d,42102)else 7))
    d.own['counters'].setdefault('jiqiao_next_restore',d.now+2)
    if event=='reset':
        d.own.update(statuses={},once=[],counters={});d.action('clear_career_mechanics',career=4,reason=context.get('reason','owner reset'))
    else:
        if event in('cast','hit','before_damage')and d.root not in ROOTS:raise ValueError('Unknown Tangmen root')
        old=before.get('bind')
        if old and d.now>=old['until']:
            _end_bind(d,old,'original5s elapsed')
        if 'qianji'in before and d.now>=before['qianji']['until']:
            d.action('stop_owned_channel',feature='qianji.expired',root=14122001,reason='original10s_elapsed')
        if event=='cast':_cast(d)
        elif event=='hit':_hit(d)
        elif event=='incoming':_incoming(d)
        elif event=='tick':_tick(d)
        else:_before_damage(d)
    return finish_causal_sources(d)
