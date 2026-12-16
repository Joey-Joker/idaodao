"""Pure career11 *local sister-version* description contracts.

The shipped version says Light/Shadow and sisters,not a newer soul/butterfly
resource system. Native sister identity/models/phases and all cast motion
remain actual owner facts. No semantic label is guessed from a raw NPC enum.
"""
from __future__ import annotations
import math
from native_career_mechanic_state import Draft,profile_fingerprint
from native_career_incoming_sources import finish as finish_causal_sources
CAREER=11;ROOTS=frozenset((11141006,11141007,11141026,11141017,11141018,11141022,11141032,
11141034,11141037,11141045,11141047,11141068,11141070,11141076,11144068,11144070))
KNACK={61502:11241008,61503:11241007,61504:11241006,61702:11241011,61703:11241010,61704:11241009,
61902:11241031,61903:11241030,61904:11241032,62102:11241039,62103:11241038,62104:11241040,
62302:11241023,62303:11241022,62304:11241024,62402:11241043,62403:11241042,62404:11241041}
POLICY='offline-xueyi-sisters-description-v1';SHORT=5.
def _sel(d,k):return d.selected(KNACK[k])
def _num(v,label):
    if type(v)not in(int,float)or not math.isfinite(v):raise ValueError('Actual Xueyi '+label+' unavailable')
    return v
def _int(v,label,minimum=0):
    if type(v)is not int or v<minimum:raise ValueError('Actual Xueyi '+label+' unavailable')
    return v
def _pose(v):
    if type(v)not in(list,tuple)or len(v)!=4 or type(v[3])is not int:raise ValueError('Actual Xueyi pose/layer unavailable')
    return [_num(n,'coordinate')for n in v[:3]]+[v[3]]
def _dist(a,b):
    a=_pose(a);b=_pose(b);return math.dist(a[:3],b[:3])if a[3]==b[3]else math.inf
def _key(d):return f'{d.root}:{_int(d.context.get("generation"),"generation")}:{_int(d.context.get("flow"),"flow")}'
def _target(d):
    t=_int(d.context.get('target'),'enemy target',1)
    if t==d.actor:raise ValueError('Actual enemy target required')
    return t
def _defer(d,f,why):d.action('defer_mechanic',feature=f,reason=why,policy=POLICY)
def _delegate(d,f,owner,**kw):d.handled.add(f);d.action('delegate_mechanic',feature=f,owner=owner,new_child_permission=False,**kw)
def _done(d,f):
    if f in d.context.get('already_applied_features',()):
        _delegate(d,f,'existing original selected scalar/event owner',duplicate_apply=False);return True
    return False
def _mod(d,f,field,v,op='multiply'):
    if not _done(d,f):d.modify(field,v,operation=op);d.handled.add(f)
def _control(d,f,t,kind,seconds,immune):
    if type(immune)is not bool:_defer(d,f,'actual victim control immunity unavailable');return False
    d.action('control_resisted'if immune else'control',feature=f,target=t,control=kind,seconds=seconds,source_actor=d.actor,owner_must_revalidate=True)
    d.handled.add(f);return not immune
def _sister(d,required=True):
    p=d.context.get('sister')
    if type(p)is not dict or p.get('identity_verified')is not True or p.get('state_verified')is not True or p.get('pose_fresh')is not True:
        raise ValueError('Actual original sister identity/state/pose proof required')
    if p.get('owner')!=d.actor or tuple(p.get('scope',()))!=d.scope or p.get('revision_kind')!='presence_transition':
        raise ValueError('Foreign/unproved semantic sister transition')
    _int(p.get('revision'),'sister state revision',1)
    if type(p.get('exists'))is not bool:raise ValueError('Actual sister presence unavailable')
    if not p['exists']:
        if required:raise ValueError('Original sister is not present')
        return p
    actor=_int(p.get('actor'),'actual sister actor',1)
    if actor==d.actor:raise ValueError('Sister cannot be owner actor')
    born=_num(p.get('summoned_at'),'original sister summoned_at')
    if born>d.now:raise ValueError('Future sister birth')
    hp=p.get('hp')
    if type(hp)not in(tuple,list)or len(hp)!=2 or any(type(v)is not int for v in hp)or not 0<hp[0]<=hp[1]:raise ValueError('Actual alive sister HP pair unavailable')
    _pose(p.get('position'))
    prior=d.own['counters'].get('sister')
    if prior and prior.get('exists')and(prior['actor']!=actor or prior['summoned_at']!=born):raise ValueError('Sister identity/birth changed without actual exit transition')
    if prior is None:d.own['counters']['sister']={k:p.get(k)for k in('actor','revision','exists','summoned_at')}
    return p
def _pool(d,name):
    mapping=d.context.get('xueyi_resource_mapping')
    if type(mapping)is not dict or tuple(mapping.get('scope',()))!=d.scope or mapping.get('owner')!=d.actor:
        raise ValueError('Owned Light/Shadow wire mapping required')
    if mapping.get('source_verified')is not True and mapping.get('policy')!='offline_explicit_custom0_light_custom1_shadow':
        raise ValueError('Light/Shadow original mapping not proved or explicit local policy not selected')
    idx=mapping.get(name)
    if idx not in(9,10)or type(idx)is not int or mapping.get('light')==mapping.get('shadow'):raise ValueError('Invalid distinct Light/Shadow custom pairs')
    d.pair(idx);return idx
def _arm_weiman(d,why):d.set_status('weiman_ready',15,reason=why)
def _gain(d,semantic,n,feature,*,sister=None):
    if _done(d,feature):return
    p=sister if sister is not None else _sister(d)
    idx=_pool(d,semantic);d.change(idx,n);d.handled.add(feature)
    if d.pair(idx)[0]>=100 and p['exists'] and 11141017 in d.profile.get('skills',()):
        # Original says reaches100,does not specify spend/reset. Explicit local
        # threshold consume policy prevents same full bar refreshing forever.
        d.spend(idx,100)
        if semantic=='light':
            d.set_status('sister_attack10',10,actor=p['actor'])
            d.action('status',feature='passive.light100',target=p['actor'],status='attack_multiplier',value=1.2,seconds=10,source_actor=d.actor,policy='LOCAL20percent/consume100')
        else:
            d.set_status('owner_defense10',10);_arm_weiman(d,'actual_shadow100')
            d.action('stat_lease',feature='passive.shadow100',target=d.actor,modifiers=dict(external_defense_multiplier=1.2,internal_defense_multiplier=1.2),seconds=10,source_actor=d.actor,policy='LOCAL20percent/consume100')
def _enemy_rows(d,center,radius,key='hostiles'):
    if d.context.get(key+'_verified')is not True:_defer(d,'area.targets','actual scoped hostile roster unavailable');return []
    out=[]
    for a in d.context.get(key,[]):
        if tuple(a.get('scope',()))!=d.scope or a.get('hostile_verified')is not True:raise ValueError('Foreign/unproved hostile roster member')
        if a.get('alive')is not True or _dist(center,a.get('position'))>radius:continue
        _int(a.get('actor'),'actual hostile actor',1);out.append(a)
    return out
def _sister_impact(d,p):
    c=d.context
    if c.get('sister_attack_proven')is not True or c.get('damage_source_actor')!=p['actor']:
        raise ValueError('Actual original sister impact receipt required')
    if c.get('sister_parent_root')!=d.root or c.get('sister_parent_flow')!=c.get('flow')or c.get('sister_parent_generation')!=c.get('generation'):
        raise ValueError('Sister original parent flow/generation mismatch')

def _cast(d):
    c=d.context;r=d.root
    if r not in ROOTS or r not in d.profile.get('skills',()):raise ValueError('Learned Xueyi root required')
    if c.get('accepted')is not True:raise ValueError('Actual accepted Xueyi cast required')
    if not d.once('cast:'+_key(d)):return
    from native_xueyi_fusion import summon_root,selected as fusion_selected
    if r==summon_root(d.profile):
        p=_sister(d,False)
        if p['exists']:raise ValueError('Sister already present')
        # 融合妹妹免休整可在下一Tick前再次召唤；先消费真实退出代际。
        _observe_exit(d,p)
        if c.get('in_house')is not False:raise ValueError('Original non-house admission required')
        ready=d.own['counters'].get('sister_ready_at')
        if ready is None and c.get('rest_ready_owner_verified')is not True:raise ValueError('Actual sister thirty-second rest completion proof required')
        if ready is not None and d.now<ready:raise ValueError('Sister original thirty-second rest still active')
        if d.own['counters'].get('summon_pending'):raise ValueError('Actual sister summon still pending')
        requested=_pose(c.get('summon_position'))
        if c.get('summon_ground_owner_verified')is not True or _dist(c.get('position'),requested)>2500:raise ValueError('Actual original summon ground/distance proof required')
        # 已提交召唤由真实发送/退出记录结束；慢轮询不能丢失落地与出生诀要。
        d.own['counters']['summon_pending']=dict(parent_cast=_key(d),requested=requested,before_revision=p['revision'],qisha=not fusion_selected(d.profile)and _sel(d,62403))
        _delegate(d,'summon.native_landing','existing original sister actor/model/ground/phase owner',requested=requested,range_cm=600,parent_cast=_key(d));return
    if r==11141006:
        p=_sister(d)
        if d.now-p['summoned_at']<35:raise ValueError('Original sister may only be recalled after thirty-five seconds')
        if d.status('recall_pending'):raise ValueError('Sister recall already pending')
        d.set_status('recall_pending',SHORT,actor=p['actor'],revision=p['revision'])
        _delegate(d,'sister.recall','existing RecycleSister original operation owner',actor=p['actor'],expected_revision=p['revision']);return
    if r==11141007:
        p=_sister(d)
        if c.get('target')!=p['actor']or _dist(c.get('position'),p['position'])>100:raise ValueError('Hold hands only with actual sister within original100cm')
        old=d.status('holding_hands')
        if old:d.remove_status('holding_hands')
        else:d.set_status('holding_hands',86400,actor=p['actor'])
        _delegate(d,'sister.hands','existing original paired animation owner',actor=p['actor'],enabled=not bool(old));return
    if r==11141026:
        t=_target(d);superarmor=c.get('target_super_armor')
        if superarmor is True:
            p=_sister(d,False)
            _gain(d,'light',20,'five.jingang_light20',sister=p)
            d.set_status('jingang:'+_key(d),SHORT)
            _delegate(d,'five.jingang_two','existing original replacement phase owner',target=t,phases=2,sister_coattack=False)
        elif superarmor is False:
            p=_sister(d,False)
            _delegate(d,'five.original','existing original five-phase/coattack owner',target=t,sister_actor=p.get('actor')if p['exists']else None)
        else:raise ValueError('Actual target superarmor fact required for original five/Jingang branch')
        return
    if r==11141018:_delegate(d,'basic.three','existing original basic phase owner',phases=3);return
    if r==11141022:
        ready=d.remove_status('weiman_ready')
        d.set_status('weiman_channel',SHORT,cast_key=_key(d))
        if ready:
            d.set_status('weiman_enhanced:'+_key(d),SHORT)
            _delegate(d,'weiman.enhance','existing enhanced original last-phase/range owner',damage_multiplier=1.5,last_range_add_cm=200,policy='LOCAL unspecified enhancement')
        return
    if r==11141032:
        follow=d.status('guard_follow')
        if follow:
            t=_target(d)
            if _dist(c.get('position'),c.get('target_position'))>1000:raise ValueError('Original guard counter within ten meters only')
            d.remove_status('guard_follow');d.remove_status('guard')
            d.set_status('guard_counter:'+_key(d),SHORT)
            d.action('allow_recast',feature='guard.recast',root=r,once=True,bypass_base_cooldown=True)
            _control(d,'guard.counter',t,'suppression',2,c.get('target_control_immune'))
            _delegate(d,'guard.counter_phase','existing original admitted counter phase owner',target=t);return
        if d.status('guard'):raise ValueError('Active guard cannot refresh without actual successful block')
        if c.get('guard_owner_verified')is not True:raise ValueError('Actual original guard posture admission required')
        d.set_status('guard',3,cast_key=_key(d),policy='LOCAL3s missing duration')
        _delegate(d,'guard.periodic','existing actual original periodic phase owner',cadence_ms=500,seconds=3,damage_requires_real_impact=True);return
    if r==11141034:
        if c.get('forward_motion_owner_verified')is not True:raise ValueError('Actual original forward motion owner required')
        _delegate(d,'dash.forward','existing original native_entry_motion/phase owner',new_coordinates=False)
        if _sel(d,62104):_delegate(d,'dash.pojun_path','existing selected penetration/travel owner',actual_path_targets_required=True)
        return
    if r in(11141037,11141045):
        p=_sister(d);t=_target(d)
        if r==11141037:
            d.action('allow_controlled_cast',feature='assist.controlled',states=['suppression'])
            d.action('clear_control',feature='assist.clear',target=d.actor,states=['suppression'])
            if _sel(d,62304):
                if c.get('controlled')is False and not _done(d,'assist.pojun_cd'):d.action('set_cooldown',feature='assist.pojun_cd',root=r,total_ms=25000)
                elif type(c.get('controlled'))is not bool:_defer(d,'assist.pojun_cd','actual controlled fact unavailable;no reduction')
        _delegate(d,'assist.native'if r==11141037 else'inverse.native','existing actual sister teleport/phase owner',sister_actor=p['actor'],target=t,no_behind_coordinates_invented=True)
        return
    if r==11141047:
        _target(d)
        if any(_sel(d,k)for k in(61502,61503,61504)):
            _defer(d,'huanxue.knack_text_conflict','Original option names Huanxue but texts name Conglong Fenglang/Hanjiao/short blade;retain selected original decorator,do not invent cross-career actions')
        return
    if r==11141076:
        if c.get('backstep_owner_verified')is not True or not isinstance(c.get('backstep_motion_token'),str):raise ValueError('Actual original backstep motion token required')
        d.set_status('cleanse_motion',2,token=c['backstep_motion_token'],policy='LOCAL maximum lease;actual movement proof required')
        d.action('clear_control',feature='cleanse.all',target=d.actor,states=['suppression','movement_control','airborne'])
        d.action('allow_controlled_cast',feature='cleanse.controlled',states=['suppression'])
        if not _done(d,'cleanse.dingli100'):d.change_percent(3,100)
        _gain(d,'light',10,'cleanse.longzhu_light10',sister=_sister(d,False))
        _delegate(d,'cleanse.backstep','existing original backward motion owner',motion_token=c['backstep_motion_token']);return
    if r==11141070:_delegate(d,'xp.cost_phases','existing original XP500/private-public phase owner',duplicate_cost=False);return
    if r==11141017:_delegate(d,'passive.owner','actual sister/resources/stat owner',unconditional_modern_soul_butterfly=False)

def _before(d):
    if d.context.get('sister_retired_after_committed_remote_hit')is True:return
    c=d.context;r=d.root
    if r not in d.profile.get('skills',()):raise ValueError('Learned Xueyi quote root required')
    sister_damage=c.get('sister_attack_proven')is True
    if sister_damage:
        p=_sister(d);_sister_impact(d,p)
        from native_xueyi_fusion import before as fusion_before
        fusion_before(d)
    elif r in(11141037,11141045):raise ValueError('Actual sister-only attack quote requires original sister impact proof')
    if r==11141026 and not(c.get('current_jingang_paid')or d.status('jingang:'+_key(d))):
        p=_sister(d,False)
        if p['exists']and not sister_damage:_mod(d,'five.sister_present','damage_multiplier',1.2)
    if r==11141022:
        enhanced=c.get('current_weiman_enhanced')or d.status('weiman_enhanced:'+_key(d))
        if enhanced:
            _mod(d,'weiman.enhanced','damage_multiplier',1.5)
            if c.get('last_phase')is True and not c.get('current_weiman_range_applied')and not _done(d,'weiman.last_range'):d.action('selection_range_add',feature='weiman.last_range',cm=200)
        if _sel(d,61703)and c.get('target_is_player')is False:_mod(d,'weiman.qisha','damage_multiplier',1.5)
        if _sel(d,61704):
            count=c.get('player_target_count')
            if type(count)is int and count>0:_mod(d,'weiman.pojun','damage_multiplier',1+min(.5,.1*(count-1)))
            else:_defer(d,'weiman.pojun','actual player target count unavailable')
    if r==11141032 and not sister_damage:
        count=c.get('target_count')
        if type(count)is int and count>0:_mod(d,'guard.group_damage','damage_multiplier',1+min(.5,.1*(count-1)))
    if r==11141034:
        if _sel(d,62102)and(c.get('actual_skill_id')==111410351 or(c.get('xueyi_dash_coefficient_verified')is True and c.get('xueyi_dash_coefficient_id')==111410351)):_mod(d,'dash.wuqu','dingli_damage_multiplier',1.5)
        if _sel(d,62104)and c.get('actual_travel_hit')is True:
            count=c.get('target_count')
            if type(count)is int and count>0:_mod(d,'dash.pojun','damage_multiplier',1+min(.5,.1*(count-1)))
    if r==11141037 and _sel(d,62303)and c.get('target_is_player')is False:_mod(d,'assist.qisha','damage_multiplier',3.)
    if r==11141045 and _sel(d,61903)and c.get('target_is_player')is False:
        factor=3. if c.get('current_inverse_area_primary')is False else 4.
        _mod(d,'inverse.qisha','damage_multiplier',factor)
    if r==11141045 and _sel(d,61904)and c.get('target_is_player')is True and c.get('current_inverse_area_primary')is True:
        _mod(d,'inverse.pojun_primary_plus_area','damage_multiplier',2.)

def _hit(d):
    c=d.context;r=d.root
    if c.get('hit')is not True or r not in d.profile.get('skills',()):raise ValueError('Actual learned Xueyi impact required')
    t=_target(d);cast=_key(d);ordinal=_int(c.get('ordinal'),'actual impact ordinal',1)
    p=_sister(d,False);sibling=c.get('sister_attack_proven')is True
    retired=sibling and c.get('sister_retired_after_committed_remote_hit')is True
    if sibling:
        if not p['exists']and not retired:raise ValueError('Missing sister cannot impact')
        if p['exists']:_sister_impact(d,p)
        from native_xueyi_fusion import summon_knack,QISHA_GROUP,hit as fusion_hit
        if summon_knack(d.profile)==QISHA_GROUP and c.get('target_is_player')is not False:return
        if p['exists']:fusion_hit(d,p)
    elif c.get('damage_source_actor')!=d.actor:raise ValueError('Actual owner impact actor required;unknown sister is not owner')
    token=('sister:'if sibling else'owner:')+cast+':'+str(ordinal)
    if r==11141026 and(c.get('current_jingang_paid')or d.status('jingang:'+cast)):
        if sibling:raise ValueError('Jingang has no sister coattack')
    elif(p['exists']or retired)and d.once('resource:'+token):
        if sibling:_gain(d,'shadow',10,'impact.shadow10',sister=p)
        elif r==11141018:_gain(d,'light',2,'basic.light2',sister=p)
        elif r==11141026:_gain(d,'light',5,'five.light5',sister=p)
        elif r==11141047:_gain(d,'light',10,'huanxue.light10',sister=p)
    if r==11141026 and not sibling and not(c.get('current_jingang_paid')or d.status('jingang:'+cast)):
        _control(d,'five.suppression',t,'suppression',2,c.get('target_control_immune'))
    if r==11141022 and _sel(d,61702)and(c.get('current_weiman_enhanced')or d.status('weiman_enhanced:'+cast))and c.get('target_is_player')is True and c.get('target_count')==1 and not c.get('weiman_control_on_receiver'):
        _control(d,'weiman.wuqu',t,'suppression',2,c.get('target_control_immune'))
    if r==11141032 and not sibling and d.once('guard.group_gain:'+cast+':'+str(ordinal)):
        count=c.get('target_count')
        if type(count)is int and count>0:
            amount=5*min(5,count);_gain(d,'light',amount,'guard.group_light',sister=p);_gain(d,'shadow',amount,'guard.group_shadow',sister=p)
    if (r==11141018 and not sibling and c.get('actual_skill_id')==11141021
        and c.get('target_is_player')is False and 11141032 in d.profile['skills']
        and _sel(d,62103) and d.once('basic.qisha:'+cast)):
        d.cooldown(11141032,delta_ms=-4000)
    if r==11141037 and sibling:
        _control(d,'assist.launch',t,'knockup',2,c.get('target_control_immune'))
        if _sel(d,62302)and d.once('assist.wuqu:'+cast):_gain(d,'shadow',30,'assist.wuqu_shadow30',sister=p)
    if r==11141045 and sibling:
        if not _sel(d,61903)and not _sel(d,61904):_control(d,'inverse.suppress',t,'suppression',3 if _sel(d,61902)else 2,c.get('target_control_immune'))
        if _sel(d,61904)and c.get('target_is_player')is True and c.get('current_inverse_area_applied')is not True and d.once('inverse.pojun:'+cast)and not _done(d,'inverse.pojun_area'):
            amount=c.get('existing_offline_area_damage_amount')
            if type(amount)is int and amount>0:
                _delegate(d,'inverse.pojun_area','existing scoped owner AoE damage dispatcher',center_target=t,radius_cm=400,amount=amount,actual_nearby_targets_required=True,policy='LOCAL radius400;explicit owner amount')
            else:_defer(d,'inverse.pojun_area','explicit existing offline AoE amount and scoped target owner required')
    if r==11141047:
        if not sibling and d.once('huanxue.longzhu:'+token):_gain(d,'light',5,'huanxue.longzhu_light5',sister=p)
        _control(d,'huanxue.launch',t,'knockup',2,c.get('target_control_immune'))
        if c.get('killed')is True and c.get('target_is_elite')is True and c.get('drinking_triggered')is True and d.once('huanxue.elite:'+cast):
            d.cooldown(r,reset=True);_delegate(d,'huanxue.elite_reward','existing approved drinking HP/smallXP reward owner')
            if p['exists']:d.action('restore_owned_sister',feature='huanxue.sister_reset',actor=p['actor'],expected_hp=p['hp'],expected_revision=p['revision'],all_states=True,all_learned_sister_cooldowns=True)

def _incoming(d):
    c=d.context
    if _num(c.get('damage'),'incoming damage')<=0:return
    sister_target=c.get('damage_target_actor')
    if sister_target is not None and sister_target!=d.actor:
        p=_sister(d)
        if sister_target!=p['actor']:raise ValueError('Foreign incoming actor cannot obtain sister area reduction')
        from native_xueyi_fusion import area_multiplier
        if c.get('is_area_damage')is True:_mod(d,'sister.area_reduction','damage_multiplier',area_multiplier(d.profile))
        return
    motion=d.status('cleanse_motion')
    token=c.get('current_cleanse_motion_token')or(motion['token']if motion else None)
    if token and c.get('motion_active')is True and c.get('backstep_motion_token')==token and c.get('pierces_immunity')is False:
        _mod(d,'cleanse.motion_guard','damage_multiplier',0.)
        d.action('prevent_damage',feature='cleanse.motion_guard',bypass_minimum_damage_floor=True);d.action('prevent_control',feature='cleanse.motion_guard')
    weiman=d.status('weiman_channel')
    if weiman and c.get('weiman_channel_active')is True and c.get('weiman_cast_token')==weiman['cast_key']and c.get('pierces_control_immunity')is False:
        d.action('prevent_control',feature='weiman.channel_armor')
    guard=d.status('guard')
    if guard and(c.get('guard_native_active')is True or c.get('guard_owned_active')is True)and c.get('block_success_proven')is True:
        npc_only=_sel(d,62103)
        if npc_only and c.get('attacker_is_player')is not False:return
        if _sel(d,62304):d.set_status('assist_pojun_reach',15)
        if npc_only:
            if c.get('incoming_ordinary')is True and c.get('pierces_immunity')is False:
                d.action('prevent_damage',feature='guard.qisha_block',bypass_minimum_damage_floor=True)
            return
        if c.get('legacy_block_applied')is False:_mod(d,'guard.block','damage_multiplier',.5)
        elif c.get('legacy_block_applied')is not True:_defer(d,'guard.block','existing block quote transfer unknown')
        if not d.status('guard_follow'):d.set_status('guard_follow',SHORT,original_cast=guard['cast_key'])

def _observe_exit(d,p):
    c=d.context;old=d.own['counters'].get('sister')
    if old and old.get('exists')and not p['exists']:
        if c.get('sister_exit_owner_verified')is not True or p['revision']<=old['revision']:
            raise ValueError('Actual sister exit transition/reason proof required')
        from native_xueyi_fusion import rest_seconds
        d.own['counters']['sister_ready_at']=c.get('sister_rest_ready_at',d.now+rest_seconds(d.profile))
        d.own['counters'].pop('birth_qisha',None);d.remove_status('holding_hands');d.remove_status('recall_pending')
        if 11141017 in d.profile.get('skills',()):
            d.set_status('sister_exit_rage',10);_arm_weiman(d,'actual_sister_exit_before_owner')
            d.own['statuses']['sister_exit_rage']['source']=11141017
            d.own['statuses']['weiman_ready']['source']=11141017
            d.action('stat_lease',feature='passive.sister_exit',target=d.actor,modifiers=dict(external_attack_multiplier=1.2,internal_attack_multiplier=1.2),seconds=10,source_actor=d.actor,source_root=11141017,policy='LOCAL20percent')
        d.own['counters']['sister']={k:p.get(k)for k in('actor','revision','exists','summoned_at')}

def _tick(d):
    c=d.context;p=_sister(d,False)
    if not p['exists']and c.get('sister_owner_pending')is False:
        d.own['counters'].pop('summon_pending',None)
    _observe_exit(d,p)
    if p['exists']:
        pending=d.own['counters'].get('summon_pending')
        if pending and c.get('sister_landing_owner_verified')is True:
            if c.get('sister_landing_parent')!=pending['parent_cast']or p['revision']<=pending['before_revision']:
                raise ValueError('Actual sister landing parent/revision mismatch')
            if _dist(p['position'],pending['requested'])>20:raise ValueError('Actual sister landing differs from owner requested ground')
            d.own['counters'].pop('summon_pending')
            if pending['qisha']:d.own['counters']['birth_qisha']=dict(actor=p['actor'],summoned_at=p['summoned_at'])
            rebirth_due=11141017 in d.profile.get('skills',())and d.pair(0)[0]*10<d.pair(0)[1]and d.now>=d.own['counters'].get('rebirth_ready_at',0)and c.get('sister_sacrifice_owner_admitted')is True
            # 本事务将牺牲的妹妹不再等待落地聚拢；重生须立即结算。
            from native_xueyi_fusion import summon_root,selected as fusion_selected
            source=summon_root(d.profile)
            for enemy in([]if rebirth_due else _enemy_rows(d,p['position'],600)):
                d.action('target_displacement_request',feature='summon.landing_gather',source_root=source,
                    target=enemy['actor'],target_generation=enemy['generation'],mode='pull_to_effect_center',
                    xueyi_landing_parent=pending['parent_cast'],sister_actor=p['actor'],sister_revision=p['revision'],
                    landing_center=p['position'],maximum_range_cm=3100,
                    policy='LOCAL已送达妹妹600cm范围聚拢，原四点地形/同Store；不声明客户端到达')
                if not fusion_selected(d.profile)and _sel(d,62402):
                    if type(enemy.get('control_immune'))is bool:
                        d.action('control_resisted'if enemy['control_immune']else'control',feature='summon.wuqu_launch',
                            source_root=11141068,target=enemy['actor'],control='knockup',seconds=2,source_actor=d.actor,owner_must_revalidate=True)
                    else:_defer(d,'summon.wuqu_launch','actual victim control immunity unavailable')
            if not fusion_selected(d.profile)and _sel(d,62404):
                victims=c.get('landing_player_hits')
                if c.get('landing_player_hits_verified')is True and type(victims)is list:
                    ids=set()
                    for victim in victims:
                        if tuple(victim.get('scope',()))!=d.scope or victim.get('actual_landing_hit')is not True or victim.get('is_player')is not True or victim.get('hostile_verified')is not True:
                            raise ValueError('Unproved actual landing player hit')
                        rid=_int(victim.get('actor'),'landing victim',1)
                        if rid in(d.actor,p['actor']):raise ValueError('Own actors cannot count as enemy landing hits')
                        ids.add(rid)
                    if len(ids)>=2:_gain(d,'shadow',100,'summon.pojun_shadow100',sister=p)
                else:_defer(d,'summon.pojun_shadow100','actual scoped multiple-player landing impacts unavailable')
        hp,maximum=d.pair(0);ready=d.own['counters'].get('rebirth_ready_at',0)
        if 11141017 in d.profile.get('skills',())and hp*10<maximum and d.now>=ready:
            life=[p['actor'],p['summoned_at']]
            if d.own['counters'].get('rebirth_sister_life')==life:
                _defer(d,'passive.rebirth','this actual sister life already sacrificed;must observe actual exit/new birth')
            elif c.get('sister_sacrifice_owner_admitted')is True:
                amount=min(p['hp'][0],p['hp'][1]//2)
                if amount>0:
                    bonus=maximum*5//100
                    d.change(0,amount+bonus);d.own['counters']['rebirth_ready_at']=d.now+180;d.own['counters']['rebirth_sister_life']=life
                    d.action('sacrifice_owned_sister',feature='passive.rebirth',actor=p['actor'],expected_hp=p['hp'],expected_revision=p['revision'],transfer=amount,
                        longzhu_heal=bonus,source_actor=d.actor,source_root=11141017,consume_all_hp=True,atomic_with_player_heal=True,remove_owner_states=['jiangzhi','cuidu'])
                    d.handled.add('passive.rebirth_longzhu5_current_description')
            else:_defer(d,'passive.rebirth','actual sister sacrifice resource/actor owner admission unavailable')
    d.own['counters']['sister']={k:p.get(k)for k in('actor','revision','exists','summoned_at')}

def evaluate(event,profile,state,context):
    if profile.get('id')!=11:raise ValueError('Xueyi career11 only')
    if event not in('cast','hit','before_damage','incoming','tick','reset'):raise ValueError('Unknown Xueyi event')
    d=Draft(event,profile,state,context)
    if d.duplicate:return finish_causal_sources(d)
    if event!='reset'and d.pair(0)[0]==0:raise ValueError('Dead owner requires Xueyi reset')
    stamp=profile_fingerprint(profile)
    if event!='reset'and d.own.get('scope')is not None and tuple(d.own['scope'])!=d.scope:raise ValueError('Xueyi scope changed;reset required')
    if event!='reset'and d.own.get('profile_sha',stamp)!=stamp:raise ValueError('Xueyi profile changed;reset required')
    if event=='reset':
        retained={}
        if d.own.get('scope',[None])[0]==d.actor:
            # Explicit180s restriction must not be bypassed by a scene/Knack
            # reset. This same-owner cooldown is not a scene visual lease.
            if d.own['counters'].get('rebirth_ready_at',0)>d.now:retained['rebirth_ready_at']=d.own['counters']['rebirth_ready_at']
            if d.own['counters'].get('sister_ready_at',0)>d.now:retained['sister_ready_at']=d.own['counters']['sister_ready_at']
            if d.own['counters'].get('sister',{}).get('exists'):retained['sister_ready_at']=max(retained.get('sister_ready_at',0),d.now+30)
        d.own.clear();d.own.update(statuses={},counters=retained,once=[],scope=d.scope,profile_sha=stamp)
        d.action('clear_career_mechanics',career=11,original_sister_owner_must_release=True,retained_same_owner_cooldowns=retained)
    else:
        d.own.update(scope=d.scope,profile_sha=stamp)
        if event=='cast':_cast(d)
        elif event=='hit':_hit(d)
        elif event=='before_damage':_before(d)
        elif event=='incoming':_incoming(d)
        elif event=='tick':_tick(d)
    return finish_causal_sources(d)
