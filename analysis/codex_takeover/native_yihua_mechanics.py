"""Pure current-description career9 proposals; never creates native images.

Scope/source-qualified logical Mingyu10 is independent of 20003032 charge11.
Missing numeric rules explicitly carry LOCAL policy; real motion, images,
rosters, damage and native selected-rank callbacks remain owned elsewhere.
"""
from __future__ import annotations
import math
from native_career_mechanic_state import Draft,profile_fingerprint
from native_career_incoming_sources import finish as finish_causal_sources

CAREER=9;YULING=9;INNER=1
ROOTS=frozenset((20001001,20002001,20003001,20004001,20005001,20006001,20007001,
 20009001,20011001,20012001,20013001,20014001,20015003,20010001,20013011,20013016))
KNACK={57102:20007010,57103:20007020,57104:20007030,57302:20008010,57303:20008020,57304:20008030,
 57502:20009010,57503:20009020,57504:20009030,57702:20009110,57703:20009120,57704:20009130,
 57902:20009210,57903:20009220,57904:20009230,58302:20009310,58303:20009320,58304:20009330}
POLICY='offline-yihua-description-v1'
SHORT=5.;LOCAL_BIND=3.;LOCAL_COUNTER=.8
LOCAL_WUYUN_SUPPRESSION=1.
LOCAL_WUYUN_SUPPRESSION_POLICY='LOCAL Wuyun final-hit suppression=1s;description omits duration'

def _sel(d,k):return d.selected(KNACK[k])
def _num(v,label):
    if type(v)not in(int,float)or not math.isfinite(v):raise ValueError('Actual Yihua '+label+' unavailable')
    return v
def _int(v,label,minimum=0):
    if type(v)is not int or v<minimum:raise ValueError('Actual Yihua '+label+' unavailable')
    return v
def _pos(p):
    if type(p)not in(list,tuple)or len(p)!=4 or type(p[3])is not int:raise ValueError('Actual Yihua pose/layer unavailable')
    return [_num(v,'coordinate')for v in p[:3]]+[p[3]]
def _dist(a,b):
    a=_pos(a);b=_pos(b);return math.dist(a[:3],b[:3])if a[3]==b[3]else math.inf
def _key(d):return f'{d.root}:{_int(d.context.get("generation"),"generation")}:{_int(d.context.get("flow"),"flow")}'
def _target(d):
    t=_int(d.context.get('target'),'enemy target',1)
    if t==d.actor:raise ValueError('Yihua requires actual enemy target')
    return t
def _defer(d,feature,reason):d.action('defer_mechanic',feature=feature,reason=reason,policy=POLICY)
def _delegate(d,feature,owner,**kw):
    d.handled.add(feature);d.action('delegate_mechanic',feature=feature,owner=owner,new_child_permission=False,**kw)
def _mod(d,feature,field,v,op='multiply'):
    if feature in d.context.get('already_applied_features',()):
        _delegate(d,feature,'existing quote owner',duplicate_apply=False);return
    d.modify(field,v,operation=op);d.handled.add(feature)
def _control(d,feature,target,kind,seconds,immunity=None):
    if type(immunity)is not bool:_defer(d,feature,'actual target immunity unavailable');return False
    d.action('control_resisted'if immunity else'control',feature=feature,target=target,control=kind,seconds=seconds,
        source_actor=d.actor,owner_must_revalidate=True);d.handled.add(feature);return not immunity


def rumeng_seconds(profile):
    from native_career_mechanic_state import selected_knack
    return LOCAL_BIND+int(selected_knack(profile,KNACK[58302]))
def _own_image(d,kind,subject):
    p=d.context.get('image')
    if type(p)is not dict or p.get('identity_verified')is not True or p.get('pose_fresh')is not True:
        raise ValueError('Actual owned image identity/pose proof required')
    if tuple(p.get('scope',()))!=d.scope or p.get('source_actor')!=d.actor or p.get('subject')!=subject or p.get('image_kind')!=kind:
        raise ValueError('Foreign Yihua image source/scope/subject')
    _int(p.get('actor'),'actual image actor',1);_pos(p.get('position'))
    if p['actor']in(d.actor,subject):raise ValueError('Actual image must be distinct actor')
    if p.get('alive')is not True:raise ValueError('Actual image is no longer alive')
    return p
def _roster(d,*,radius=None):
    if d.context.get('team_roster_verified')is not True:raise ValueError('Actual scoped team roster required')
    out=[]
    for a in d.context.get('team',[]):
        if type(a)is not dict or tuple(a.get('scope',()))!=d.scope or a.get('team_verified')is not True:raise ValueError('Foreign/unverified team member')
        rid=_int(a.get('actor'),'team actor',1)
        if rid==d.actor or rid in out or a.get('alive')is not True:continue
        if radius is not None and _dist(d.context.get('position'),a.get('position'))>radius:continue
        out.append(rid)
    return out
def _hostiles(d,radius,center=None):
    if d.context.get('hostile_roster_verified')is not True:
        _defer(d,'area.targets','actual scoped hostile roster unavailable');return []
    out=[];center=center if center is not None else d.context.get('position')
    for a in d.context.get('hostiles',[]):
        if type(a)is not dict or tuple(a.get('scope',()))!=d.scope or a.get('hostile_verified')is not True:raise ValueError('Foreign/unverified hostile')
        rid=_int(a.get('actor'),'hostile actor',1)
        if rid==d.actor or a.get('alive')is not True or _dist(center,a.get('position'))>radius:continue
        out.append(a)
    return out
def _mingyu(d):
    row=d.own['counters'].get('mingyu')
    if not row:return 0
    if row['source_actor']!=d.actor or tuple(row['scope'])!=d.scope:raise ValueError('Mingyu source/scope mismatch')
    layers=_int(row['layers'],'Mingyu layers')
    if layers>10:raise ValueError('Mingyu maximum ten')
    return layers
def _set_mingyu(d,layers,feature):
    if not 0<=layers<=10:raise ValueError('Mingyu maximum ten')
    d.own['counters']['mingyu']=dict(layers=layers,source_actor=d.actor,scope=d.scope,policy='ten from original text;scene lifetime LOCAL')
    d.action('career_layers',feature=feature,semantic='mingyu_internal_force',layers=layers,maximum=10,
        buff_id=None,source_actor=d.actor,actual_buff_id_owner_required=True)
def _gain(d,index,amount,feature,flag):
    applied=d.context.get(flag)
    if applied is True:_delegate(d,feature,'existing resource owner',duplicate_apply=False)
    elif applied is False:d.change(index,amount);d.handled.add(feature)
    else:_defer(d,feature,'explicit existing gain transferred/applied fact required')
def _roll(d,feature):
    event=d.context.get('local_rng_events',{}).get(feature)
    if event is not None:
        if (type(event)is not dict or event.get('verified')is not True
            or event.get('feature')!=feature or not isinstance(event.get('token'),str)):
            raise ValueError('Feature-specific actual primary RNG receipt required')
        roll=_num(event.get('roll'),'feature RNG roll')
        if not 0<=roll<1:raise ValueError('Feature RNG roll outside unit interval')
        if not d.once('rng:'+feature+':'+event['token']):return None
        return roll
    if d.context.get('rng_roll_verified')is not True or not isinstance(d.context.get('rng_event_token'),str):
        _defer(d,feature,'owner verified RNG receipt unavailable');return None
    roll=_num(d.context.get('rng_roll'),'RNG roll')
    if not 0<=roll<1:raise ValueError('RNG roll outside unit interval')
    if not d.once('rng:'+feature+':'+d.context['rng_event_token']):return None
    return roll
def _return(d,taxue,feature):
    if d.context.get('pose_verified')is not True or d.context.get('return_motion_owner_verified')is not True:
        raise ValueError('Actual current pose and original return motion owner proof required')
    if _dist(d.context.get('position'),taxue['origin'])>3000:raise ValueError('Taxue original thirty meter return limit')
    d.remove_status('taxue');d.own['counters'].pop('taxue_auto',None)
    d.action('allow_recast',feature=feature,root=20004001,once=True,bypass_base_cooldown=True)
    _delegate(d,feature,'existing original teleport/ground/path owner',destination=taxue['origin'],original_cast=taxue['cast_key'])

def _cast(d):
    if d.root not in ROOTS or d.root not in d.profile.get('skills',()):raise ValueError('Learned Yihua root required')
    if d.context.get('accepted')is not True:raise ValueError('Actual accepted Yihua cast required')
    if not d.once('cast:'+_key(d)):return
    r=d.root;c=d.context
    from native_yihua_fusion import cast as fusion_cast
    if fusion_cast(d):return
    if r==20001001:
        _target(d);_delegate(d,'wuyun.five_phases','existing original basic phase/charge11 owner',stages=5,
            charge_buff=20003032,charge_elapsed_proof_required=True,not_mingyu=True);return
    if r==20002001:
        _target(d);_gain(d,YULING,10,'huasha.yuling10','legacy_yuling_gain_applied')
        if _mingyu(d)>=10:
            _set_mingyu(d,0,'huasha.consume10');d.set_status('huasha_empowered:'+_key(d),SHORT)
        return
    if r==20003001:
        t=_target(d);_pos(c.get('target_position'))
        d.set_status('dayin',SHORT,target=t,cast_key=_key(d),image=None)
        _delegate(d,'dayin.image_pull_area','existing actual jade-image/ground/phase owner',target=t,
            original_range_cm=350,seconds=SHORT,lifetime_policy='LOCAL missing original duration;no invented behind-target coordinates');return
    if r==20004001:
        old=d.status('taxue')
        if old:_return(d,old,'taxue.return7s');return
        if c.get('pose_verified')is not True or c.get('forward_motion_owner_verified')is not True:
            raise ValueError('Actual origin pose and forward motion owner required')
        origin=_pos(c.get('position'));d.set_status('taxue',7,origin=origin,cast_key=_key(d))
        if _sel(d,57704):d.own['counters']['taxue_auto']=dict(at=d.now+7,expires=d.now+12,origin=origin,cast_key=_key(d))
        if _sel(d,57703):_delegate(d,'taxue.qisha_cd','original selected CD overlay',delta_ms=-2000,duplicate_apply=False)
        _delegate(d,'taxue.forward','existing original forward motion/large Dingli/quote owner',origin=origin);return
    if r==20005001:_delegate(d,'caiyu.three_phases','existing original basic attack phase owner',stages=3);return
    if r==20006001:
        token=c.get('backstep_motion_token')
        if c.get('backstep_owner_verified')is not True or not isinstance(token,str):raise ValueError('Actual original backward motion token required')
        d.set_status('guiqu_motion',3,motion_token=token,policy='LOCAL cap3s;actual committed movement original.6667..2.4s required for immunity')
        d.action('allow_controlled_cast',feature='guiqu.controlled',states=['suppression'])
        _delegate(d,'guiqu.backstep','existing original fixed backward motion owner',motion_token=token)
        for enemy in _hostiles(d,400):_control(d,'guiqu.huan',enemy['actor'],'huanding',2,enemy.get('control_immune'))
        return
    if r==20007001:return
    if r==20009001:
        controlled=c.get('controlled')
        if type(controlled)is not bool:raise ValueError('Actual suppressed fact required')
        old=d.status('tiandi')
        d.action('allow_controlled_cast',feature='tiandi.controlled',states=['suppression'])
        if controlled:d.action('clear_control',feature='tiandi.cleanse',target=d.actor,states=['suppression'])
        if old:
            if old.get('second_used'):raise ValueError('Tiandi second stage already consumed')
            current=set(_roster(d));targets=[d.actor]+[a for a in old['allies']if a in current]
            old['second_used']=True;d.own['statuses']['tiandi']=old
            d.action('allow_recast',feature='tiandi.second',root=r,once=True,bypass_base_cooldown=True)
            pojun=_sel(d,57904)
            armor_allies=_roster(d,radius=2500) if pojun else targets[1:]
            seconds=3 if pojun and armor_allies else 2
            d.set_status('tiandi_second_armor',seconds)
            d.set_status('tiandi_team_armor',seconds,allies=armor_allies,cast_key=_key(d),start=d.now)
            d.action('superarmor_request',feature='tiandi.second_self_armor',seconds=seconds)
            for target in [d.actor,*armor_allies]:
                d.action('status',feature='tiandi.second_armor',target=target,status='superarmor',seconds=seconds,source_actor=d.actor)
            for target in targets:
                _delegate(d,'tiandi.second_area','existing actual per-ally area/phase owner',center_actor=target,original_cast=old['cast_key'])
            return
        if controlled:d.handled.add('tiandi.first_controlled_cleanse_only');return
        allies=_roster(d,radius=2500)
        d.set_status('tiandi',20,start=d.now,allies=allies,second_used=False,cast_key=_key(d))
        d.action('team_modifier',feature='tiandi.crit_ramp',targets=[d.actor]+allies,field='crit_damage_add',maximum=.7,
            seconds=20,formula='LOCAL linear0..0.7 elapsed/20;original only says gradual max70%',source_actor=d.actor)
        return
    if r==20011001:
        target=_target(d)
        if _sel(d,58303):
            if c.get('target_is_boss')is True:
                d.set_status('rumeng_qisha:'+_key(d),SHORT,target=target)
                _delegate(d,'rumeng.qisha_damage','existing admitted original one-shot phase owner',target=target,
                    explicit_local_multiplier=2.,policy='LOCAL unspecified high damage factor2')
            else:_defer(d,'rumeng.qisha_damage','actual boss fact required;no binding in selected Qisha')
            return
        seconds=rumeng_seconds(d.profile)
        if c.get('target_is_boss')is not False:raise ValueError('Actual nonboss required for non-Qisha Rumeng;no unknown admission')
        if c.get('target_is_player') is True:
            _delegate(d,'rumeng.bind','original player receiver',target=target,seconds=seconds)
        else:
            _control(d,'rumeng.bind',target,'bind',seconds,c.get('target_control_immune'))
        if _sel(d,58304):
            allies=_roster(d,radius=2500)
            if allies:_set_mingyu(d,10,'rumeng.pojun_mingyu10')
            if c.get('path_targets_owner_verified')is True:
                for enemy in c.get('path_targets',[]):
                    if tuple(enemy.get('scope',()))!=d.scope or enemy.get('hostile_verified')is not True or enemy.get('on_actual_path')is not True:raise ValueError('Unverified Rumeng path target')
                    if enemy.get('alive')is True and enemy.get('is_boss')is False:
                        _control(d,'rumeng.pojun_path',_int(enemy.get('actor'),'path enemy',1),'bind',seconds,enemy.get('control_immune'))
            else:_defer(d,'rumeng.pojun_path','actual owner path geometry unavailable')
        return
    if r==20012001:
        if d.status('huajian'):raise ValueError('Huajian guard cannot refresh')
        if c.get('huajian_charge_owner_verified')is not True:raise ValueError('Actual Huajian charge admission required')
        d.set_status('huajian',LOCAL_COUNTER,cast_key=_key(d));d.handled.add('huajian.once_guard');return
    if r==20013001:
        target=_target(d);_control(d,'jieyu.suppress1',target,'suppression',1,c.get('target_control_immune'))
        if c.get('target_is_player')is True:
            d.action('debuff',feature='jieyu.player_defense',target=target,field='physical_defense_multiplier',value=.9,seconds=15,source_actor=d.actor)
        elif type(c.get('target_is_player'))is not bool:_defer(d,'jieyu.player_defense','actual player fact unavailable')
        old=d.remove_status('jieyu')
        if old and old.get('image'):d.action('remove_owned_image',feature='jieyu.replace',actor=old['image'],source_actor=d.actor)
        d.set_status('jieyu',5,target=target,cast_key=_key(d),image=None)
        _delegate(d,'jieyu.create_image','existing actual image identity/model/combo owner',subject=target,seconds=5,inherit_player_combo=c.get('target_is_player')is True)
        return
    if r==20014001:
        # 本根原CostExtra为空；原三伤害子段共用一次LOCAL通用杀意500费用。
        if d.pair(4)[0]<500:raise ValueError('沧溟九歌需要500杀意')
        d.change(4,-500)
        _delegate(d,'xp.phases_cost','original declared four child phases;LOCAL common500 cost once',duplicate_cost=False);return
    if r==20015003:
        old=d.status('flute_walk')
        if old:d.remove_status('flute_walk')
        else:d.set_status('flute_walk',86400,policy='existing scene lease')
        d.action('stat_lease',feature='flute.walk',target='self',seconds=1 if old else 86400,
            modifiers={'speed_multiplier':1 if old else .5},policy='LOCAL walking speed half actual scene baseline;native flute walk animation unverified')
        _delegate(d,'flute_walk.toggle','original cast animation;actual role scene speed owner',enabled=not bool(old),native_walk_animation_verified=False);return
    if r==20010001:_delegate(d,'mingyu.passive','actual selected level/absorption owner',grant_unconditionally=False)

def _before(d):
    c=d.context;r=d.root
    if r not in d.profile.get('skills',()):raise ValueError('Learned Yihua quote root required')
    from native_yihua_fusion import before as fusion_before
    fusion_before(d)
    if r==20002001 and d.status('huasha_empowered:'+_key(d)):_mod(d,'huasha.empowered','damage_multiplier',4.)
    if r==20007001:
        count=c.get('target_count')
        if type(count)is int and count==1:_mod(d,'shuyu.single','damage_multiplier',2.)
        if _sel(d,57103)and c.get('target_is_boss')is True:_mod(d,'shuyu.qisha','damage_multiplier',1.25)
        if _sel(d,57104):
            if type(count)is int and count>0:_mod(d,'shuyu.pojun','damage_multiplier',1+min(.5,.1*(count-1)))
            else:_defer(d,'shuyu.pojun','actual integer target count unavailable')
    if r==20003001 and _sel(d,57302):_mod(d,'dayin.wuqu','dingli_damage_multiplier',1.1)
    if r==20005001:
        old=d.status('taxue_combo')
        if old and c.get('target')==old['target']:_mod(d,'taxue.caiyu_combo','damage_multiplier',1.5)
    if r==20011001 and _sel(d,58303)and d.status('rumeng_qisha:'+_key(d))and c.get('target_is_boss')is True:
        _mod(d,'rumeng.qisha','damage_multiplier',2.)
    tiandi=d.status('tiandi')
    if tiandi:
        _mod(d,'tiandi.crit_ramp','crit_damage_add',.7*min(1,max(0,(d.now-tiandi['start'])/20)),op='add')
        if _sel(d,57903)and c.get('target_is_boss')is True:_mod(d,'tiandi.qisha','damage_multiplier',1.1)
    if r==20001001:
        _delegate(d,'wuyun.charge_tiers','existing native_skill_buff_layers/selected original phase quote owner',requires_actual_owned_charge_elapsed=True,charge_buff=20003032,not_mingyu=True)

def _mirror_hit(d):
    c=d.context;old=d.status('jieyu')
    if d.root!=20013001 or d.root not in d.profile.get('skills',()):raise ValueError('Mirror owner root required;no foreign skill permission')
    if not old:raise ValueError('No active actual mirror lease')
    image=_own_image(d,'mirror',old['target'])
    if image.get('parent_cast')!=old['cast_key']or c.get('target')!=image['actor']:raise ValueError('Mirror original cast/actual hit target mismatch')
    if c.get('damage_proven')is not True or c.get('derived_damage')is not False:raise ValueError('Actual non-derived mirror damage receipt required')
    source=_int(c.get('damage_source_actor'),'damage source',1)
    if source!=d.actor and source not in _roster(d):raise ValueError('Only actual self/team can damage owned mirror')
    token=c.get('damage_event_token')
    if not isinstance(token,str)or not token:raise ValueError('Mirror actual damage event token required')
    if not d.once('mirror_damage:'+token):return
    amount=_int(c.get('actual_damage'),'actual mirror damage',1)
    old['image']=image['actor'];d.own['statuses']['jieyu']=old
    d.action('owned_reflected_damage',feature='jieyu.shared100',target=old['target'],amount=amount,source_actor=source,
        original_event=token,original_mirror=image['actor'],derived_damage=True,never_reenter_mirror=True,owner_must_revalidate=True)

def _hit(d):
    c=d.context;r=d.root
    if c.get('hit')is not True:raise ValueError('Actual Yihua impact required')
    if c.get('mirror_hit')is True:_mirror_hit(d);return
    if r not in d.profile.get('skills',()):raise ValueError('Learned Yihua impact root required')
    target=_target(d);cast=_key(d)
    if r==20001001 and c.get('phase')==20001601:
        if c.get('last_phase') is not True:raise ValueError('Wuyun fifth stage must be the actual final sequence phase')
        d.action('control',feature='wuyun.suppression',target=target,control='suppression',
            seconds=LOCAL_WUYUN_SUPPRESSION,source_actor=d.actor,owner_must_revalidate=True,
            policy=LOCAL_WUYUN_SUPPRESSION_POLICY)
        d.handled.add('wuyun.suppression')
        return
    if r==20002001:
        if d.status('huasha_empowered:'+cast):_control(d,'huasha.empowered_suppress',target,'suppression',1.5,c.get('target_control_immune'))
        if _sel(d,57502)and c.get('target_dingli_broken')is True:_control(d,'huasha.wuqu',target,'suppression',2,c.get('target_control_immune'))
        if _sel(d,57503)and c.get('target_is_boss')is True:
            roll=_roll(d,'huasha.qisha')
            if roll is not None and roll<.2:d.cooldown(r,reset=True)
        if c.get('killed')is True and c.get('target_is_elite')is True and d.once('huasha.elite:'+cast):
            d.cooldown(r,reset=True);_delegate(d,'huasha.elite_heal','existing original/approved offline drinking recovery owner')
        if _sel(d,57504)and c.get('killed')is True and c.get('drinking_triggered')is True and d.once('huasha.pojun:'+cast):
            d.change_percent(INNER,100);d.handled.add('huasha.pojun_inner_full')
    if r==20003001:
        if _sel(d,57303)and c.get('target_is_boss')is True and d.once('dayin.qisha:'+cast):d.cooldown(r,delta_ms=-1000)
        if _sel(d,57304)and type(c.get('target_count'))is int and c['target_count']>1:
            d.action('debuff',feature='dayin.pojun',target=target,field='resilience_multiplier',value=.8,seconds=10,source_actor=d.actor)
    if r==20004001 and d.once('taxue.combo:'+cast):d.set_status('taxue_combo',7,target=target,policy='LOCAL combo lease7s/damage1.5')
    if r==20005001 and c.get('actual_skill_id')==20005301 and d.once('caiyu.reset:'+cast):d.cooldown(20007001,reset=True)
    if r==20007001:
        if d.once('shuyu.yuling:'+cast):_gain(d,YULING,30,'shuyu.yuling30','legacy_yuling_gain_applied')
        if r in c.get('longzhu_roots',()):
            roll=_roll(d,'shuyu.longzhu')
            if roll is not None and roll<.2 and 20013001 in d.profile['skills']:d.cooldown(20013001,delta_ms=-2500)
        if _sel(d,57102)and type(c.get('target_count'))is int and c['target_count']==1:_control(d,'shuyu.wuqu',target,'suppression',1,c.get('target_control_immune'))
        dayin=d.status('dayin')
        if dayin:
            try:image=_own_image(d,'dayin',dayin['target'])
            except ValueError:_defer(d,'dayin.follow','actual prior image identity/scope unavailable')
            else:
                if image.get('parent_cast')!=dayin['cast_key']:raise ValueError('Dayin follow original cast mismatch')
                dayin['image']=image['actor'];d.own['statuses']['dayin']=dayin
                _delegate(d,'dayin.follow','existing actual jade-image path/phase owner',image_actor=image['actor'],target=target,until=image.get('until',dayin['until']))
    # Absorption only a proved owner event OR explicit local RNG policy;never each click.
    if 20010001 in d.profile.get('skills',())and d.once('mingyu.absorb:'+cast+':'+str(c.get('ordinal'))):
        if c.get('absorption_proven')is True:
            if c.get('absorption_owner_verified')is not True or not isinstance(c.get('absorption_event_token'),str):
                raise ValueError('Actual absorption owner receipt required')
            if c.get('absorption_source_actor')!=target:raise ValueError('Absorption source differs from actual impacted target')
            decision=c.get('absorption_decision')
            if decision is not None:
                from native_player_combat_yihua_wuyun import MINGYU_POLICY,MINGYU_POOL
                if(decision.get('policy')!=MINGYU_POLICY or decision.get('request')!=c['absorption_event_token']
                   or decision.get('source')!=d.actor or decision.get('target')!=target
                   or decision.get('resource')!=MINGYU_POOL or decision.get('amount')!=1
                   or decision.get('hit') is not True or decision.get('damage',0)<=0):
                    raise ValueError('Actual LOCAL Mingyu transfer receipt mismatch')
                if d.once('absorption_receipt:'+c['absorption_event_token']) and decision['triggered'] is True:
                    before=tuple(decision['source_before']);after=tuple(decision['source_after'])
                    if(before!=d.pair(MINGYU_POOL) or after!=(before[0]+1,before[1])
                       or d.change(MINGYU_POOL,1)!=1 or d.pair(MINGYU_POOL)!=after):
                        raise ValueError('LOCAL Mingyu source resource transfer changed')
                    _set_mingyu(d,min(10,_mingyu(d)+1),'mingyu.absorb_local_one')
                elif decision['triggered'] is not False:
                    raise ValueError('LOCAL Mingyu trigger receipt must be boolean')
            elif d.once('absorption_receipt:'+c['absorption_event_token']):
                _set_mingyu(d,min(10,_mingyu(d)+1),'mingyu.absorb_local_one')
        elif c.get('absorption_policy')=='local20percent_one_layer':
            roll=_roll(d,'mingyu.absorb')
            if roll is not None and roll<.2:_set_mingyu(d,min(10,_mingyu(d)+1),'mingyu.local20percent_one')
        else:_defer(d,'mingyu.absorb','native level-dependent absorption receipt unavailable;not automatic')

def _incoming(d):
    c=d.context
    damage=_num(c.get('damage'),'incoming damage')
    motion=d.status('guiqu_motion')
    actual_motion=motion and c.get('motion_active')is True and c.get('backstep_motion_token')==motion['motion_token']
    if actual_motion and c.get('pierces_control_immunity')is False:d.action('prevent_control',feature='guiqu.guard')
    if damage<=0:return
    guard=d.status('huajian')
    actual_guard=guard and(c.get('huajian_native_charging')is True or c.get('huajian_guard_owned_active')is True)
    if (actual_motion or actual_guard)and c.get('pierces_immunity')is False:
        _mod(d,'guiqu.guard'if actual_motion else'huajian.guard','damage_multiplier',0.)
        d.action('prevent_damage',feature='guiqu.guard'if actual_motion else'huajian.guard',bypass_minimum_damage_floor=True)
        if actual_guard:
            d.remove_status('huajian')
            attacker=_int(c.get('attacker'),'actual attacker',1)
            _control(d,'huajian.counter',attacker,'huanding',2,c.get('attacker_control_immune'))
    tiandi=d.status('tiandi')
    if d.status('tiandi_second_armor')or(tiandi and _sel(d,57902)and c.get('tiandi_native_charging')is True):
        if c.get('pierces_control_immunity')is False:d.action('prevent_control',feature='tiandi.superarmor')

def _tick(d):
    c=d.context
    auto=d.own['counters'].get('taxue_auto')
    if auto and d.now>=auto['at']:
        if d.now>=auto['expires']:d.own['counters'].pop('taxue_auto',None)
    for tag,kind in [('dayin','dayin'),('jieyu','mirror')]:
        row=d.status(tag)
        if not row:continue
        image=c.get('image')
        if type(image)is dict and image.get('image_kind')==kind:
            try:p=_own_image(d,kind,row['target'])
            except ValueError:_defer(d,tag+'.image','actual matching live image proof unavailable')
            else:
                if p.get('parent_cast')!=row['cast_key']:raise ValueError('Image original generation/flow mismatch')
                row['image']=p['actor'];d.own['statuses'][tag]=row

def evaluate(event,profile,state,context):
    if profile.get('id')!=9:raise ValueError('Yihua career9 only')
    if event not in('cast','hit','before_damage','incoming','tick','reset'):raise ValueError('Unknown Yihua event')
    before=state.get('career_semantics',{}).get('9',{}).get('statuses',{})
    d=Draft(event,profile,state,context)
    if d.duplicate:return finish_causal_sources(d)
    if event!='reset'and d.pair(0)[0]==0:raise ValueError('Dead Yihua requires owner reset')
    stamp=profile_fingerprint(profile)
    if event!='reset'and d.own.get('scope')is not None and tuple(d.own['scope'])!=d.scope:raise ValueError('Yihua scope changed;reset required')
    if event!='reset'and d.own.get('profile_sha',stamp)!=stamp:raise ValueError('Yihua profile changed;reset required')
    if event=='reset':
        for tag,row in before.items():
            if tag in('dayin','jieyu')and row.get('image'):d.action('remove_owned_image',feature=tag+'.reset',actor=row['image'],source_actor=d.actor)
        d.own.update(statuses={},counters={},once=[],scope=d.scope,profile_sha=stamp)
        d.action('clear_career_mechanics',career=9)
    else:
        d.own.update(scope=d.scope,profile_sha=stamp)
        for tag in('dayin','jieyu'):
            old=before.get(tag)
            if old and old['until']<=d.now and old.get('image'):
                d.action('remove_owned_image',feature=tag+'.expiry',actor=old['image'],source_actor=d.actor)
        if event=='cast':_cast(d)
        elif event=='before_damage':_before(d)
        elif event=='hit':_hit(d)
        elif event=='incoming':_incoming(d)
        elif event=='tick':_tick(d)
    return finish_causal_sources(d)
