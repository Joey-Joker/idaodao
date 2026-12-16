"""化龙千斩原文，缺失多斩回调采用用户授权LOCAL节奏与已存数值。"""
import copy

QISHA=11132001;POJUN=11132005;ROOTS=(QISHA,POJUN);TAG='hualong_channel'
LOCAL_RULES=dict(blades=8,interval_seconds=.25,opening_seconds=.2,maximum_seconds=3,
    qisha_numeric=11112100,pojun_numeric=11132007,
    additional_player_multiplier=.1,maximum_player_bonus=.5)
POLICY=('LOCAL 保留原11132002/06起手0.2秒，随后8刀、每刀间隔250ms；'
    '七杀用原11132003行为/500cm范围与被替换麒麟11112100数值，破军用自身11132007行为/750cm范围与数值；'
    '选敌沿原700cm宽/300cm高差/-50cm偏移与500或750cm三维范围交集，3秒有限施放期限，原20秒CD；每刀正伤害命中回1龙芒、多目标不重复；'
    '破军每多一名实际玩家增伤10%、最多50%，NPC不充当玩家；原完整多斩回调和客户端表现未恢复')


def selected(profile):
    f=profile.get('_fusion',{})
    return f.get('target')if f.get('effective_serial')and f.get('target')in ROOTS and f['target']in profile['skills']else None


def cast(d):
    old=d.status(TAG)
    if old and d.root!=old['root']:
        d.remove_status(TAG)
        if old['root']==POJUN:d.action('end_sequence_control_immunity',source_root=POJUN)
    if d.root not in ROOTS:return False
    if selected(d.profile)!=d.root:raise ValueError('实际已选择的化龙千斩融合根必需')
    c=d.context
    d.set_status(TAG,3,root=d.root,flow=c['flow'],generation=c['generation'],policy=POLICY)
    if d.root==POJUN:d.action('superarmor_request',until_sequence_end=True)
    d.handled.add('hualong.qisha'if d.root==QISHA else'hualong.pojun');return True


def before(d):
    if d.root not in ROOTS:return
    s=d.status(TAG);c=d.context
    if not s or(s['root'],s['flow'],s['generation'])!=(d.root,c['flow'],c['generation']):
        raise ValueError('化龙千斩必须处于本次已付款有限施放中')


def adapt(e,plan,context):
    root=plan['spell']
    if e.profile['id']!=10 or root not in ROOTS:return plan
    if selected(e.profile)!=root:raise ValueError('实际选择的化龙千斩必需')
    from native_career_sequence import _stage
    body=11132003 if root==QISHA else 11132007;opening=body-1
    out=copy.deepcopy(plan);stages=[_stage(e,root,opening,hold=.2,delay=0)]
    for n in range(1,9):
        stage=_stage(e,root,body,hold=.25,delay=0);value=stage['row']
        if root==QISHA:
            value['words'][24:29]=copy.deepcopy(e.row(11112100)['words'][24:29])
            value['_local_career_damage_source']=dict(root=QISHA,skill=11112100,policy=POLICY)
        value['_hualong_fusion']=dict(policy=POLICY,blade=n)
        stage.update(semantic_ordinal=n,career_minimum_gap=0,career_actual_phase_precast_required=False,
            open_routine=0x101,default_routine=0x101)
        stages.append(stage)
    out['stages']=stages;out['_hualong_fusion']=dict(until=context['now']+3,policy=POLICY)
    return out


def select_targets(owner,e,packet,context,data):
    phase,row,registry,cast,origin=data
    if e.profile['id']!=10 or phase['root']not in ROOTS:return None
    from native_career_description_selection import _result
    meta=row.get('_hualong_fusion')
    if meta is None:return _result(owner,e,packet,context,data,[],origin,dict(shape='Hualong_original_opening'),policy=POLICY)
    # 原model4完整几何已具备，交给原area消费者保留偏移/宽高和距离交集。
    return None


def finish_phase(p):
    e=p.controller
    if e.profile['id']!=10 or p.issued['root']not in ROOTS:return
    status=(e.state or{}).get('career_semantics',{}).get('10',{}).get('statuses',{}).get(TAG)
    if not status or e.clock()>=status['until']:raise ValueError('化龙千斩施放在提交前已结束')
    if p.issued['ordinal']==9:
        p.builder.state['career_semantics']['10']['statuses'].pop(TAG,None)
        if p.issued['root']==POJUN:p.builder.actions.append(dict(kind='end_sequence_control_immunity',source_root=POJUN))


def outgoing(e,state):
    own=state.get('career_semantics',{}).get('10',{})
    old=own.get('statuses',{}).pop(TAG,None)
    if old and old['root']==POJUN:
        from native_career_sequence_immunity import end
        end(state['status'].get('career_effect_leases',{}),dict(source_root=POJUN),e.scope)
