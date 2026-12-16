"""龙罡血怒当前原文；缺失参数使用用户授权的显式离线规则。"""
import copy,math

QISHA=15322441;POJUN=15322450;ROOTS=frozenset((QISHA,POJUN))
SECOND='longgang_second';TEAM='longgang_team'
GUNS=frozenset((15301001,15303001,15304001,15305001,15306001,15307001,15309001,15314001))
LOCAL_RULES=dict(control_radius_cm=500,control_seconds=2,landing_radius_cm=1000,
    cloud_hits_per_input=2,cloud_factor_per_hit=.75,cloud_gap_seconds=.15)
POLICY=('LOCAL 龙罡二按每次首段仅一次，震飞半径500cm/2秒；破军沿原落点1000cm与施距2500cm，'
    '使用真实type2目标点或施放时登记目标位置，四点地形决定落点高度；原垂直跳跃未恢复；'
    '枪术排除贯甲、无我、背水、被动和杀意；云龙仍五次手动输入，每式两次原系数75%、间隔150ms；'
    '这是离线变式，未恢复原生变式动画；无敌对玩家生产来源时仅执行零玩家5秒分支')


def cast(d):
    if d.root not in ROOTS:return False
    selected=d.profile['_fusion']
    if selected['target']!=d.root or not selected['effective_serial']or d.root not in d.profile['skills']:
        raise ValueError('Actual selected learned Longgang required')
    d.modify('allow_while_suppressed',1,operation='replace')
    if d.root==QISHA:d.modify('allow_airborne',1,operation='replace')
    second=d.status(SECOND)
    d.action('clear_control',target='self',remove_dingli_break=True)
    if second and second['root']==d.root:
        d.remove_status(SECOND)
        d.action('owned_recast',skill=d.root,keep_server_cooldown=True,repeat_mana_cost=False)
        d.set_status('no_control',4,base_until=d.now+4,extensions=0)
        d.action('control_immunity',target='self',seconds=4)
        d.action('control',target='nearby',control='knockup',radius_cm=500,seconds=2,provenance=POLICY)
        return True
    current,maximum=d.pair(9);d.change(9,maximum-current)
    if d.root==QISHA:
        state(d,40)
        d.action('control',target='nearby',control='knockup',radius_cm=500,seconds=2,provenance=POLICY)
        d.set_status(TEAM,10,flow=d.context['flow'],generation=d.context['generation'],created=d.now)
    else:
        d.action('movement',mode='return_anchor',destination=d.context['longgang_destination'],
            feature='longgang.landing',policy=POLICY)
    return True


def cast_facts(owner,e,context):
    if e.profile['id']!=2 or context['root']!=POJUN:return context
    own=(e.state or{}).get('career_semantics',{}).get('2',{})
    second=own.get('statuses',{}).get(SECOND)
    if second and second['root']==POJUN and context['now']<second['until']:return context
    out=copy.deepcopy(context);request=owner.casts[(POJUN,context['flow'])]['request']
    if request['target_type']==2:
        from native_skill_target_point import decode
        p=decode(request);destination=(p['x'],p['y'],context['position'][2],p['terrain_layer'])
    elif context.get('target_position') is not None:destination=tuple(context['target_position'])
    else:raise ValueError('Longgang actual target point or selected target required')
    origin=context['position']
    if destination[3]!=origin[3]or math.dist(origin[:3],destination[:3])>2500:
        raise ValueError('Longgang actual landing exceeds25m or physical layer')
    out['longgang_destination']=destination
    return out


def owned_anchor(a,action,position):
    if a.controller.profile['id']!=2 or a.root!=POJUN or action.get('feature')!='longgang.landing':return False
    from native_career_described_motion import _cast
    p=_cast(a)
    if p is None or action not in p.batch.actions or tuple(position)!=tuple(p.mechanic_context['longgang_destination']):
        raise ValueError('Actual paid Longgang landing position changed')
    origin=p.mechanic_context['position']
    if position[3]!=origin[3]or math.dist(position[:3],origin[:3])>2500:raise ValueError('Longgang landing bound changed')
    return True


def state(d,seconds):
    d.set_status('backwater',seconds,variant=d.root,instant_sky=d.root==POJUN,
        no_rage_regeneration=True,flow=d.context['flow'],generation=d.context['generation'],policy=POLICY)
    d.set_status(SECOND,seconds,root=d.root)


def finish_phase(p):
    if p.controller.profile['id']!=2 or p.issued['root']!=POJUN:return
    from native_career_sequence import resolve_phase_row
    row=resolve_phase_row(p.controller,p.issued,p.facts)
    if not row.get('_longgang_landing'):return
    from native_player_combat_shenwei_pojun import enabled
    if getattr(p.owner.c,'player_combat',None) is not None and enabled(p.controller):return
    # 未接入真人范围的既有NPC落点仍以落地事实结算，空挥也有5秒。
    if p.facts.get('target_is_player')is True:raise ValueError('Longgang player-hit producer not connected')
    p.builder.add('hit',root=POJUN,hit=False,longgang_landed=True,
        event_id=p.facts['event_id']+':longgang_landing_complete')


def before_damage(d,back):
    if not back:return
    if back['source']==QISHA:
        if d.context.get('target_is_player')is True:d.modify('damage_multiplier',0,operation='multiply')
        elif d.context.get('target_is_player')is False:
            d.modify('damage_multiplier',1.2,operation='multiply')
            d.action('threat_multiplier',factor=1.2)
    if back['source']==POJUN:
        if d.root==15309001:d.modify('damage_multiplier',1.7,operation='multiply')


def adapt(e,plan,context,mechanic):
    if e.profile['id']!=2 or mechanic is None:return plan
    root=plan['spell'];actions=mechanic.actions
    second=root in ROOTS and any(a['kind']=='owned_recast'for a in actions)
    cloud=root==15301001 and mechanic.modifiers.get('longgang_cloud')==1
    if root not in ROOTS and not cloud:return plan
    out=copy.deepcopy(plan)
    if root in ROOTS:
        if len(out['stages'])!=1 or out['stages'][0]['skill']!=root:raise ValueError('Exact original Longgang root phase required')
        row=out['stages'][0]['row']
        if root==QISHA or second:
            row['_career_current_support_root']=root
            row['_career_support_policy']='current Longgang resource/control/second immunity;no direct damage'
        else:
            row['_longgang_landing']=True
            # 付款原施距仍由地形任务校验2500；落点球最远边缘可距起点3500。
            row['selection']['distanceMax']=3500
    else:
        if len(out['stages'])!=1:raise ValueError('Actual manual Yunlong stage required')
        first=out['stages'][0];again=copy.deepcopy(first)
        first.update(hold=.15,career_minimum_gap=0)
        again.update(delay=0,open_routine=0x101,default_routine=0x101,career_minimum_gap=0,
            career_actual_phase_precast_required=False)
        for stage in(first,again):stage['row']['_longgang_cloud']=dict(policy=POLICY,factor=.75)
        out['stages']=[first,again]
    return out


def select_targets(owner,e,packet,context,data):
    phase,row,registry,cast,origin=data
    if e.profile['id']!=2 or phase['root']not in ROOTS:return None
    from native_career_description_selection import _result
    if not row.get('_longgang_landing'):
        return _result(owner,e,packet,context,data,[],origin,dict(shape='longgang_support_no_damage'),policy=POLICY)
    from native_career_motion_bridge import Bridge,Prepared,validate
    bridge=getattr(e,'_career_motion_bridge',None)
    if type(bridge)is not Bridge or bridge.owner is not owner:raise ValueError('Longgang landing needs actual prepared ground path')
    found=[v['prepared']for v in bridge.rows.values()if v.get('prepared')is not None
        and v['prepared'].phase is phase and v['prepared'].raw==packet]
    if len(found)!=1 or type(found[0])is not Prepared:raise ValueError('Longgang actual landing path unavailable')
    p=found[0];validate(p);job=p.proposal.job;end=p.proposal.path[-1]
    answer=bridge.service.answers[job.ticket];points={q['key']:q for q in answer['points']}
    end=(end[0],end[1],points[job.points[-1]['key']]['physical_z'],end[3])
    from native_career_target_registry import within
    targets=[t for t in within(registry,end,1000)
        if registry.private or cast['generation_map'].get(t.actor)==t.generation]
    shape=dict(shape='LOCAL_Longgang_ground_landing_sphere',landing=end,radius_cm=1000,
        source_motion_payload=p.proposal.payload_sha256,native_arrival_verified=False)
    return _result(owner,e,packet,context,data,targets,origin,shape,policy=POLICY)
