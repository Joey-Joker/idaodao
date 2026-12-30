"""大驱影阵当前原文的离线结算；未知原服数值明确采用 LOCAL 规则。

阵法本地时序4秒，每秒一次，600cm吸附、400cm近身控制。
两种阵伤都用原圆形水平半径1000cm及独立高差。七杀18150002为300cm，伤害为本地道法首击50%。
破军18150011为500000cm，使用其原伤害字段与玩家人数档位。
阵后5秒内一次二段。七杀采用原18150003的伤害、25米射程、300厘米高差与额外170%伤害，
按原181503的趋近参数重建地面路径，停在100cm。破军采用原18150012的伤害和玩家人数增伤，
原前冲1700cm，按原矩形数值和地形确认后的路径选敌。
移动超过10cm或由原霸体施放回调中止时结束维持。七杀与破军命中后各用原阵伤动作驱使阵心影子，客户端动作仍需实机验收。
"""
from native_dungeon_damage import damage_row
import copy,math,struct
from dataclasses import replace
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import bind,inside_radius,within,selected,point
from native_player_combat_skills import POJUN

QISHA=18150001;ROOTS=frozenset((QISHA,POJUN))
FIELD='daquying_field';SECOND='daquying_second';MARK='daquying_cast'
ARMOR_BUFF={QISHA:181540,POJUN:181544}
SECOND_BUFF={QISHA:181541,POJUN:181545}
SECONDS=4.;WINDOW=5.;GATHER_RADIUS=600.;NEAR=400.;BASIC=18101101
POJUN_PULSE_RADIUS=1000.
PULSE_RADIUS={QISHA:1000.,POJUN:POJUN_PULSE_RADIUS}
PULSE_HEIGHT={QISHA:300,POJUN:500000}
QISHA_PULSE_SKILL=18150002
POJUN_PULSE_SKILL=18150011
# SkillLogicalZW original 18150011 at row offset 707645.
POJUN_PULSE_FIELDS=dict(m_eLifeDamageType=8,m_nLifeDamageValue=27,
    m_fLifeDamageFactor=.12564000487327576,m_fLifeDamageParam=.6281999945640564,m_fGongLiDamageFactor=0.)
QISHA_SECOND_REACH=2500
QISHA_SECOND_HEIGHT=300
QISHA_SECOND_SKILL=18150003
# Original 181503 uses the same target-dash layout as Daosheng 181050.
QISHA_SECOND_STOP=100
POJUN_SECOND_SKILL=18150012
# Original 18150012 DT_RUSH action and SkillLogicalZW rectangle.
POJUN_SECOND_TRAVEL=1700
POJUN_SECOND_RANGE=2000
POJUN_SECOND_OFFSET=-200
POJUN_SECOND_WIDTH=400
POJUN_SECOND_HEIGHT=300
# TotalDamage/Mul is a bonus fraction: the original Daosheng finisher uses 1 for +100%.
QISHA_SECOND_BONUS=1.7
# SkillLogicalZW at SFC/TableBin.sfc 383002077, row offsets 700047 and 709649.
SECOND_WORDS=struct.unpack('<5I',struct.pack('<iifff',8,149,.648589015007019,.8107362389564514,0.))
QISHA_SECOND_POLICY='Original Daquying Qisha second 18150003 damage fields and +170% PreCast bonus'
POJUN_SECOND_POLICY='Original Daquying Pojun second 18150012 damage fields and MatchPlayer bonus'
POLICY='LOCAL Daquying field4s,interval1s,Qisha pulse50%Daofa with original 18150002 round radius1000cm/height300cm,gather600cm,near400cm,second5s,move10cm ends field'
PULSE_POLICY={QISHA:POLICY,POJUN:'Original Daquying Pojun 18150011 damage, MatchPlayer, round radius1000cm/height500000cm'}


def _key(d):return f'{d.root}:{d.context["generation"]}:{d.context["flow"]}'


def _targets(d,area,radius,*,height_cm=None):
    return [t for t in d.context['targets'].values() if t['target_is_player'] is False
        and inside_radius(area['position'],t['position'],radius,height_cm=height_cm)]


def pulse_contains(root,origin,position):
    return inside_radius(origin,position,PULSE_RADIUS[root],height_cm=PULSE_HEIGHT[root])


def pulse_targets(registry,origin,root):
    return within(registry,origin,PULSE_RADIUS[root],height_cm=PULSE_HEIGHT[root])


def pulse_multiplier(root,player_count):
    return pojun_second_multiplier(player_count) if root==POJUN else .5


def pojun_second_multiplier(player_count):
    # Both 18150011 and 18150012 add the same matched LogicFunc rates, from the second player through the eleventh.
    bonuses=(10,20,10,20,10,40,10,10,10,10)
    return 1+sum(bonuses[:max(0,player_count-1)])/100


def _left_field(area,position):
    return position[3]!=area['position'][3] or math.dist(position[:3],area['position'][:3])>10


def skill_out(e,state,row,flow,context):
    field=state.get('career_semantics',{}).get('0',{}).get('statuses',{}).get(FIELD)
    if not field or e.clock()>=field['until'] or _left_field(field,point(context['position'])):
        return False

    from native_career_daquying_request import outgoing_skill_attributes

    group,fixed,categories=outgoing_skill_attributes(e,context['scope'],row,flow)
    mobility=39 in categories
    # Original SkillOut frames on 181540 and 181544.
    source=field['source']
    if not (mobility or fixed[0]==9 or fixed[3]==11 or group==source
            or (source==QISHA and group==18150004)):
        raise ValueError('original_daquying_SkillOut_blocked')
    return mobility or 74 in categories


def _retire_armor(e,state,root,cast_key,scope,packets):
    from native_buff_protocol import build_buff_remove
    state['status']['career_effect_leases'].pop(f'daquying:{root}',None)
    bid=ARMOR_BUFF[root]
    rows=state['buffs'].get(str(e.actor),{})
    marker=rows.get(str(bid))
    if marker and (marker['source'],marker.get('daquying_cast'),marker.get('career_effect_scope'))==(e.actor,cast_key,scope):
        packets.append(build_buff_remove(e.actor,bid,marker['serial']))
        del rows[str(bid)]


def stage_skill_out_end(e,state,scope,packets):
    field=state['career_semantics']['0']['statuses'].get(FIELD)
    # The same successful Entry draft ends maintenance. The field owner
    # publishes its existing ending control and second-stage window.
    if field:
        field['until']=min(e.clock(),field['until'])
        _retire_armor(e,state,field['source'],field['cast_key'],scope,packets)


def shared_event(e,context):
    field=(e.state or {}).get('career_semantics',{}).get('0',{}).get('statuses',{}).get(FIELD)
    if not field:return None
    now=context['now'] if 'now'in context else e.clock()
    key='daquying:'+field['cast_key']
    if now>=field['until'] or _left_field(field,context['position']):
        return ('tick:'+key+':end',None)
    if field['next_tick']<=now:
        return ('tick:'+key+':'+str(field['next_tick']),field['until'])
    return None


def _end(d,area,at):
    root=area['source'];d.remove_status(FIELD)
    d.action('daquying_armor',source_root=root,active=False,cast_key=area['cast_key'])
    if root==POJUN:
        d.action('control_area',source_root=root,feature='daquying.finish',control='knockup',
            seconds=2,origin=area['position'],radius_cm=NEAR)
    if d.now<at+WINDOW:
        d.set_status(SECOND,at+WINDOW-d.now,root=root,cast_key=area['cast_key'])
        d.own['statuses'][SECOND]['source']=root
        d.action('zhenwu_daquying_second_buff',source_root=root,active=True,cast_key=area['cast_key'])


def evaluate(d,before):
    area=before.get(FIELD)
    if area:
        moved=_left_field(area,point(d.context['position']))
        if d.now>=area['until'] or moved:
            end_at=min(d.now,area['until'])
            if d.event=='incoming' and d.context.get('attacker_is_player') is True:
                # End protection now. The field owner still delivers the finish and follow-up window.
                d.own['statuses'][FIELD]=dict(area,until=end_at)
                if end_at<area['until']:
                    d.action('daquying_armor',source_root=area['source'],active=False,cast_key=area['cast_key'])
            else:_end(d,area,end_at)
            area=None
    if d.event=='cast' and d.root in ROOTS:
        fusion=d.profile['_fusion']
        if (d.context['accepted'] is not True or fusion['target']!=d.root or not fusion['effective_serial']
            or d.root not in d.profile['skills']):raise ValueError('Actual selected learned Daquying required')
        second=d.status(SECOND)
        if second and second['root']==d.root:
            if d.root==QISHA:
                if not d.context.get('target'):raise ValueError('target_required')
                if d.context['distance']>QISHA_SECOND_REACH:raise ValueError('target_out_of_range')
                origin=point(d.context['position'])
                target=point(d.context['target_position'])
                if abs(target[2]-origin[2])>QISHA_SECOND_HEIGHT:raise ValueError('target_out_of_height')
            d.remove_status(SECOND)
            d.action('zhenwu_daquying_second_buff',source_root=d.root,active=False,cast_key=second['cast_key'])
            d.set_status('daquying_strike',5,cast_key=_key(d))
            d.action('allow_recast',feature='daquying.second',root=d.root,bypass_base_cooldown=True,once=True)
            if d.root==QISHA:
                d.action('movement',feature='daquying.second',mode='rush_to_target',target=d.context['target'],
                    maximum_range_cm=QISHA_SECOND_REACH,maximum_height_cm=QISHA_SECOND_HEIGHT,
                    stop_distance_cm=QISHA_SECOND_STOP)
            else:d.action('movement',feature='daquying.second',mode='rush_forward',distance_cm=POJUN_SECOND_TRAVEL)
            return True
        if area:raise ValueError('Daquying still maintained;second requires ended field')
        pools=(3,) if d.root==QISHA else(3,9,10)
        for pool in pools:
            current,maximum=d.pair(pool);d.change(pool,maximum-current)
        d.set_status(FIELD,SECONDS,position=list(point(d.context['position'])),cast_key=_key(d),
            shadow_actor=d.context.get('presentation_puppets',{}).get(4),
            next_tick=d.now,next_check=d.now+.25,policy=POLICY)
        d.action('clear_control',feature='daquying.escape',states=['suppression','airborne'],target=d.actor)
        d.action('daquying_armor',active=True,cast_key=_key(d),seconds=SECONDS)
        return True
    if d.event=='tick' and area:
        current=d.own['statuses'][FIELD];current['next_check']=d.now+.25
        if d.now>=area['next_tick']:
            current['next_tick']=(area['next_tick']+math.floor(d.now-area['next_tick'])+1
                if d.context.get('shared_daquying_tick') is True else d.now+1)
            root=area['source'];radius=PULSE_RADIUS[root]
            targets=_targets(d,area,radius,height_cm=PULSE_HEIGHT[root])
            players=len(d.context.get('daquying_peers',())) if root==POJUN else 0
            multiplier=pulse_multiplier(root,players)
            if root==QISHA:
                for pool in(9,10):
                    value,maximum=d.pair(pool);d.change(pool,maximum-value)
            else:
                d.action('control_area',source_root=root,feature='daquying.control',control='suppression',
                    seconds=min(1.,area['until']-d.now),origin=area['position'],radius_cm=NEAR)
            d.action('periodic_area_damage',source_root=root,feature='daquying.pulse',
                coefficient_from_root=root,origin=area['position'],radius_cm=radius,
                **{MARK:area['cast_key']},multiplier=multiplier,determination_multiplier=0,
                trigger_recursive=False,coefficient_policy=PULSE_POLICY[root],
                target_count=len(targets)+players,target_player_count=players)
            for t in _targets(d,area,GATHER_RADIUS):
                d.action('target_displacement_request',source_root=root,feature='daquying.gather',
                    mode='pull_to_effect_center',target=t['actor'],target_generation=t['generation'],
                    **{MARK:area['cast_key']},maximum_range_cm=GATHER_RADIUS)
    if d.event=='before_damage' and d.root in ROOTS:
        strike=d.status('daquying_strike')
        if strike and strike['cast_key']==_key(d):
            factor=pojun_second_multiplier(d.context['target_player_count']) if d.root==POJUN else 1+QISHA_SECOND_BONUS
            d.modify('damage_multiplier',factor,operation='multiply')
    if d.event=='incoming' and area and d.context.get('pierces_control_immunity')is False:
        d.action('prevent_control',source_root=area['source'],feature='daquying.armor',target=d.actor)
    return False


def project_row(e,root,row,context,mechanic):
    if e.profile['id']!=0 or root not in ROOTS or row['id']!=root or mechanic is None:return row
    second=any(a.get('feature')=='daquying.second' and a['kind']=='allow_recast' for a in mechanic.actions)
    if not second:return row
    return second_row(root,row)


def second_row(root,row):
    out=copy.deepcopy(row)
    source,policy=(QISHA_SECOND_SKILL,QISHA_SECOND_POLICY) if root==QISHA else (POJUN_SECOND_SKILL,POJUN_SECOND_POLICY)
    out['words'][24:29]=SECOND_WORDS
    out['_original_daquying_second_source']=dict(source_leaf=source,policy=policy)
    out['_daquying_second']=dict(root=root,policy=POLICY)
    reach=QISHA_SECOND_REACH if root==QISHA else POJUN_SECOND_RANGE
    out['selection'].update(distanceMin=0,distanceMax=reach,range=1200 if root==QISHA else reach)
    if root==QISHA:out['selection']['heightMax']=QISHA_SECOND_HEIGHT
    return out


SECOND_SHAPE='LOCAL_Pojun_ground_clipped_original_rectangle'


def second_contains(shape,position):
    path=shape['path'];origin=path[0]
    front=shape['front_cm']
    if position[3]!=origin[3] or front<=0:return False
    direction=shape['direction_radians'];c=math.cos(direction);s=math.sin(direction)
    dx,dy=position[0]-origin[0],position[1]-origin[1]
    forward=dx*c+dy*s;lateral=dy*c-dx*s
    tolerance=1e-7  # Rotation arithmetic at inclusive boundaries.
    if (not shape['offset_cm']-tolerance<=forward<=front+tolerance
        or abs(lateral)>shape['width_cm']/2+tolerance):return False
    along=max(0.,forward);previous_forward=0.;ground=origin[2]
    for end in path[1:]:
        end_forward=(end[0]-origin[0])*c+(end[1]-origin[1])*s
        if previous_forward<=along<=end_forward and end_forward>previous_forward:
            fraction=(along-previous_forward)/(end_forward-previous_forward)
            ground+=(end[2]-ground)*fraction
            break
        previous_forward=end_forward;ground=end[2]
    return abs(position[2]-ground)<=shape['height_cm']+tolerance


def select_targets(owner,e,packet,context,data):
    phase,row,registry,cast,origin=data
    if e.profile['id']!=0 or phase['root']not in ROOTS:return None
    from native_career_description_selection import _result
    if '_daquying_second'not in row:
        return _result(owner,e,packet,context,data,[],origin,dict(shape='field_start_no_direct_damage'),policy=POLICY)
    from native_career_motion_bridge import Bridge,Prepared,validate
    bridge=getattr(e,'_career_motion_bridge',None)
    if type(bridge)is not Bridge or bridge.owner is not owner:raise ValueError('Daquying second needs actual prepared ground path')
    found=[v['prepared']for v in bridge.rows.values()if v.get('prepared')is not None
        and v['prepared'].phase is phase and v['prepared'].raw==packet]
    if len(found)!=1 or type(found[0])is not Prepared:raise ValueError('Daquying second actual path unavailable')
    p=found[0];validate(p);job=p.proposal.job;root=phase['root'];excluded=[]
    path=p.proposal.physical_path
    start,end=path[0],path[-1]
    if root==QISHA:
        from native_player_combat_targets import is_player
        target=selected(registry,context['target'])
        if target.physical[3]!=start[3] or math.dist(target.physical[:3],start[:3])>QISHA_SECOND_REACH:
            raise ValueError('Daquying second target outside original Qisha 25m')
        targets=[]
        if is_player(target):
            excluded.append((target.actor,'qisha_non_player_only'))
        elif abs(target.physical[2]-start[2])>row['selection']['heightMax']:
            excluded.append((target.actor,'target_out_of_height'))
        elif math.dist(target.physical[:2],end[:2])>job.action['stop_distance_cm']+1:
            excluded.append((target.actor,'outside_confirmed_approach'))
        else:
            targets.append(target)
        shape=dict(shape='LOCAL_Qisha_actual_target_approach',start=start,end=end,path=path)
    else:
        targets=[]
        direction=job.direction
        front=POJUN_SECOND_OFFSET+POJUN_SECOND_RANGE
        # Retain the original forward edge after a full dash. A blocked path stops the damage at the confirmed endpoint.
        if end[:2]!=(job.points[-1]['x'],job.points[-1]['y']):
            travelled=(end[0]-start[0])*math.cos(direction)+(end[1]-start[1])*math.sin(direction)
            front=min(front,travelled)
        shape=dict(shape=SECOND_SHAPE,start=start,end=end,path=path,direction_radians=direction,
            front_cm=front,offset_cm=POJUN_SECOND_OFFSET,width_cm=POJUN_SECOND_WIDTH,height_cm=POJUN_SECOND_HEIGHT)
        for t in within(registry,start,POJUN_SECOND_RANGE):
            if not second_contains(shape,t.physical):excluded.append((t.actor,'outside_ground_clipped_pojun_rectangle'))
            else:targets.append(t)
    targets=[t for t in targets if registry.private or cast['generation_map'].get(t.actor)==t.generation]
    shape.update(source_motion_payload=p.proposal.payload_sha256,native_arrival_verified=False)
    return _result(owner,e,packet,context,data,targets,start,shape,excluded,policy=POLICY)


def effect(e,a,state,c,packets):
    if a['kind']!='daquying_armor':return None
    root=a['source_root']
    if e.profile['id']!=0 or root not in ROOTS or root not in e.profile['skills']:raise ValueError('Learned fusion armor required')
    scope=c['scope'];cast_key=a['cast_key']
    if a['active']:
        field=state['career_semantics']['0']['statuses'][FIELD]
        if field['cast_key']!=cast_key or field['source']!=root:raise ValueError('Current field armor source changed')
        state['status']['career_effect_leases'][f'daquying:{root}']=dict(
            target=e.actor,until=field['until'],source=root,scope=scope,
            modifiers={'immune_control':1},kind='superarmor',policy=POLICY)
        bid=ARMOR_BUFF[root];now=c['now']
        e.add_buff(state,e.actor,bid,round((field['until']-now)*1000),packets,at=now)
        state['buffs'][str(e.actor)][str(bid)].update(daquying_cast=cast_key,
            career_effect_source=root,career_effect_scope=scope)
    else:_retire_armor(e,state,root,cast_key,scope,packets)
    return dict(kind=a['kind'],source_root=root,active=a['active'])


def paid_field(e,a,c):
    root=a['source_root'];own=e.state['career_semantics']['0'];area=own['statuses'][FIELD]
    if(e.profile['id']!=0 or root not in ROOTS or e.profile['_fusion']['target']!=root
        or root not in e.profile['skills'] or tuple(c['scope'])!=e.scope or tuple(own['scope'])!=e.scope
        or own['profile_sha']!=profile_fingerprint(e.profile) or area['source']!=root
        or area['cast_key']!=a[MARK] or not area['next_tick']<=c['now']<area['until']
        or e.clock()>=area['until']):raise ValueError('Current paid Daquying field required')
    paid_root,generation,flow=map(int,area['cast_key'].split(':'))
    owner=e._career_cast_owner;cast=owner.casts.get((paid_root,flow))
    if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
        or cast.get('entry_generation')!=generation):raise ValueError('Committed Daquying cast required')
    if point(c['position'])[3]!=area['position'][3] or math.dist(c['position'][:3],area['position'][:3])>10:
        raise ValueError('Daquying source left maintained field')
    return area


def _field(e,a,c,*,pulse=False):
    area=paid_field(e,a,c)
    registry=bind(e._career_cast_owner,e,c);origin=point(area['position'])
    targets=pulse_targets(registry,origin,area['source']) if pulse else within(registry,origin,GATHER_RADIUS)
    target=selected(registry,a['target'])
    if target.generation!=a['target_generation'] or target not in targets:raise ValueError('Daquying actual target moved/refreshed')
    return area,targets


def coefficient(e,a,c,source):
    if MARK not in a:return None
    radius=PULSE_RADIUS[source]
    area,targets=_field(e,a,c,pulse=True)
    players=len(c.get('daquying_peers',())) if source==POJUN else 0
    multiplier=pulse_multiplier(source,players)
    if(source!=area['source'] or a['kind']!='owned_periodic_damage' or a['coefficient_from_root']!=source
        or a['multiplier']!=multiplier or a['target_count']!=len(targets)+players
        or a['target_player_count']!=players or a['radius_cm']!=radius
        or a['determination_multiplier']!=0 or a['trigger_recursive']is not False
        or a['coefficient_policy']!=PULSE_POLICY[source] or point(a['origin'])!=point(area['position'])):
        raise ValueError('Daquying periodic contract changed')
    from native_dungeon_damage import catalog_from_profile
    data=catalog_from_profile(e.profile)
    data['nodes'][str(source)]=pulse_node(e,source)
    return source,None,source,True,data


def pulse_node(e,source):
    from native_dungeon_damage import _raw_node
    node=_raw_node(e.row(source));radius=PULSE_RADIUS[source];height=PULSE_HEIGHT[source]
    fields=POJUN_PULSE_FIELDS if source==POJUN else _raw_node(e.row(BASIC))['fields']
    node.update(fields=copy.deepcopy(fields),has_logic=False,functions={},declared_subskills=[],
        # Damage quoting keeps its 3D guard after the owned round-and-height selection.
        selection=dict(distanceMin=0,distanceMax=math.hypot(radius,height),range=radius,heightMax=height),
        source=PULSE_POLICY[source])
    return node


def caster(e,a,c,value):
    if MARK not in a:return value
    root=a['source_root'];area,_=_field(e,a,c,pulse=True)
    return replace(value,position=point(area['position']),attack_source_actor=0,adapter_notes=(*value.adapter_notes,PULSE_POLICY[root]))


def validate_proposal(p):
    if any(q['damage_plan'].get('coefficient_policy') in PULSE_POLICY.values() for q in p.quotes):
        area=p.before_state['career_semantics']['0']['statuses'][FIELD]
        if p.controller.clock()>=area['until']:raise ValueError('Daquying ended before commit')


def pulse_damage_rows(action,root):
    hits=[]
    for quote in action.quotes:
        plan=quote['damage_plan']
        if plan['source_career_root']==root and plan['coefficient_policy']==PULSE_POLICY[root] and plan['damage']>0:
            hits.append(damage_row(quote['target'],plan))
    return tuple(hits)


def pulse_visual(e,area,context):
    from skill_protocol import build_cast_visual_probe
    from native_dungeon_packets import with_cooperator_slot
    root=area['source']
    slot=e.row(root)['selection']['cooperatorType']-1
    puppet=area.get('shadow_actor')
    bound=puppet is not None and context.get('presentation_puppets',{}).get(slot)==puppet
    if not bound and root==QISHA:return None
    flow=int(area['cast_key'].rsplit(':',1)[1])
    skill=QISHA_PULSE_SKILL if root==QISHA else POJUN_PULSE_SKILL
    packet=build_cast_visual_probe(skill,e.actor,flow,routine=0x101 if bound else 0)
    return with_cooperator_slot(packet,slot) if bound else packet


def pulse_feedback(visual,rows):
    if visual is None or not rows:return ()
    from native_dungeon_packets import build_damage_feedback_packets
    return build_damage_feedback_packets(visual,rows)


def npc_pulse_packets(action,context):
    e=action.controller
    # Mixed Pojun feedback is finalized by the existing player receipt wave.
    if e.profile['id']!=0 or not action.quotes or context.get('daquying_peers'):return ()
    area=action.before_state.get('career_semantics',{}).get('0',{}).get('statuses',{}).get(FIELD)
    if area is None:return ()
    rows=pulse_damage_rows(action,area['source'])
    return pulse_feedback(pulse_visual(e,area,context),rows) if rows else ()


def gather_center(authority,a):
    if MARK not in a:return None
    from native_career_target_motion import EffectAuthority
    import native_career_action_owner as actions
    if type(authority)is not EffectAuthority or type(authority.source)is not actions.ActionsProposal:
        raise ValueError('Daquying gather requires sealed current tick')
    p=authority.source;actions.validate(p,cooldowns=p.owner.cooldowns)
    c=dict(scope=p.scope,position=p.position,now=p.controller.clock())
    area,_=_field(p.controller,a,c)
    if a['mode']!='pull_to_effect_center':raise ValueError('Daquying gather mode changed')
    return point(area['position'])


def prepare_motion(e,action,context,store,routed):
    killed={q['target']for q in action.quotes if q['damage_plan'].get('killed')}
    requests=[a for a in routed if a['kind']=='target_displacement_request' and MARK in a and a['target']not in killed]
    if not requests:return None
    from native_career_target_motion_bridge import begin_or_ready
    area=e.state['career_semantics']['0']['statuses'][FIELD]
    ctx=dict(context,target_motion_actions=requests,
        event_id='daquying:'+area['cast_key']+':'+str(area['next_tick']),
        target_generation_map={a['target']:a['target_generation']for a in requests})
    from native_longshou_party import SharedNpcTarget
    if any(type(t)is SharedNpcTarget for t in action.targets):
        ctx['shared_target_hp']={q['target']:tuple(q['damage_plan']['new_hp'])for q in action.quotes}
    return begin_or_ready(action.owner,e,action,ctx,store_draft=store)
