"""神龙曳尾原文效果；未捕获的数值/路径明确采用授权LOCAL规则。"""
import copy,math

QISHA=13130001;POJUN=13130003;ROOTS=frozenset((QISHA,POJUN))
LOCAL_RULES=dict(pojun_full_force_multiplier=1.5,pojun_forward_cm=500,
    pojun_width_cm=600,pojun_height_cm=300,launch_seconds=2,disorder_seconds=3)
POLICY=('LOCAL 七杀满力沿既有满力技能支付100力，醉饮免耗保留；满力1.5、非玩家额外100%=2、'
    '七杀额外300%=4三个命名增益相乘，满力总12倍；破军满力缺系数沿七杀1.5；'
    '破军地形前进500cm，原前方1000cm区域使用LOCAL总宽600/高差300cm与同层球界；'
    '七杀击飞2秒/真气紊乱3秒；这些不是已恢复原服缺失系数或原垂直跳跃曲线')


def cast(d):
    if d.root not in ROOTS:return False
    from native_gaibang_mechanics import _full,_save
    selected=d.profile['_fusion']
    if selected['target']!=d.root or not selected['effective_serial']:raise ValueError('Actual learned Shenlong fusion required')
    d.modify('allow_while_suppressed',1,operation='replace')
    d.action('cleanse_control_request',kinds=['suppression'],skill=d.root)
    if d.root==QISHA:
        if not d.context.get('target')or d.context.get('target_is_player')is not False:
            raise ValueError('Shenlong Qisha requires selected actual nonplayer')
    else:
        if d.context['controlled']is False:d.modify('cooldown_delta_ms',-15000)
        d.action('movement',mode='rush_forward',distance_cm=500,feature='shenlong.pojun',policy=POLICY)
    wine=d.status('zongjiu')
    _save(d,full_force=_full(d,9),fusion_source=d.root,
          zongjiu=d.root==POJUN and bool(wine and wine.get('players',0)>=2))
    return True


def before_damage(d):
    if d.root not in ROOTS:return
    from native_gaibang_mechanics import _meta
    if _meta(d).get('full_force'):
        d.modify('damage_multiplier',1.5,operation='multiply')
        if d.root==QISHA and d.context.get('target_is_player')is False:d.modify('damage_multiplier',2,operation='multiply')
    if d.root==POJUN and _meta(d).get('zongjiu'):
        from native_gaibang_zuiyin import LOCAL_RULES as zuiyin_rules
        d.modify('damage_multiplier',zuiyin_rules['zongjiu_damage_multiplier'],operation='multiply')
    if d.root==QISHA:
        d.modify('damage_multiplier',4 if d.context.get('target_is_player')is False else 0,operation='multiply')


def hit(d):
    from native_gaibang_mechanics import _key,_meta,_target,_segment,BENLEI
    if d.context['damage']<=0:return False
    if d.root in ROOTS:
        if d.once('shenlong_force:'+_key(d)):d.change(9,100)
        if d.root==QISHA:
            d.action('control',control='knockup',target=_target(d),seconds=2)
            if _meta(d).get('full_force'):
                d.action('target_status_request',target=_target(d),status='true_qi_disorder',seconds=3,policy=POLICY)
        return True
    if d.root==BENLEI:
        fusion=d.profile.get('_fusion',{});root=fusion.get('target');segment=_segment(d,BENLEI)
        if(root in ROOTS and fusion.get('effective_serial')and segment in(1,2,3)
            and(root==POJUN or d.context.get('target_is_player')is False)
            and d.once('shenlong_benlei_cd:'+_key(d)+':'+str(segment))):
            d.cooldown(root,delta_ms=-1000 if segment==3 else-500)
    return False


def fallback(e,root,source,context,plan):
    """融合移除虎尾入口后，醉饮二按仍沿原虎尾数值，不授予虎尾施放权。"""
    from native_gaibang_mechanics import ZUIYIN,HUWEI
    fusion=e.profile.get('_fusion',{})
    if(e.profile['id']!=3 or root!=ZUIYIN or source!=HUWEI or HUWEI in e.profile['skills']
        or fusion.get('target')not in ROOTS or not fusion.get('effective_serial')):return None
    from native_fusion import binding
    if HUWEI not in binding(fusion['effective_serial'],3)['source_skills']:raise ValueError('Actual replaced Huwei fusion source required')
    from native_career_sequence import _stage
    stage=_stage(e,root,root);leaf=13122001
    stage['row']['words'][24:29]=e.row(leaf)['words'][24:29]
    stage['row']['_local_career_damage_source']=dict(root=HUWEI,skill=leaf,
        policy='LOCAL keep original Huwei normal leaf13122001 for already learned Zuiyin second;actual fusion replaced Huwei;no hidden cast grant')
    stage['career_local_fallback']=True
    return stage


def adapt(e,plan,context):
    if e.profile['id']!=3 or plan['spell']!=POJUN:return plan
    status=(e.state or {}).get('career_semantics',{}).get('3',{}).get('statuses',{}).get('zongjiu')
    if not status or status.get('players',0)<2 or context['now']>=status['until']:return plan
    from native_gaibang_zuiyin import LOCAL_RULES as zuiyin_rules
    for stage in plan['stages']:
        row=stage['row']
        row['_shenlong_zongjiu']=zuiyin_rules['zongjiu_range_multiplier']
        row['selection']['range']*=row['_shenlong_zongjiu']
        row['selection']['distanceMax']=max(row['selection']['distanceMax'],row['selection']['range'])
    return plan


def select_targets(owner,e,packet,context,data):
    phase,row,registry,cast,origin=data
    if e.profile['id']!=3 or phase['root']!=POJUN:return None
    from native_career_motion_bridge import Bridge,Prepared,validate
    bridge=getattr(e,'_career_motion_bridge',None)
    if type(bridge)is not Bridge or bridge.owner is not owner:raise ValueError('Shenlong Pojun needs prepared actual ground path')
    found=[v['prepared']for v in bridge.rows.values()if v.get('prepared')is not None
        and v['prepared'].phase is phase and v['prepared'].raw==packet]
    if len(found)!=1 or type(found[0])is not Prepared:raise ValueError('Actual Shenlong ground path unavailable')
    prepared=found[0];validate(prepared)
    factor=row.get('_shenlong_zongjiu',1)
    length=1000*factor;width=600*factor
    if row['selection']['range']!=length:raise ValueError('神龙曳尾范围与本次纵酒状态不符')
    from native_career_target_registry import within
    from native_career_description_selection import _result
    kept=[];excluded=[];direction=cast['request']['caster_direction']
    for target in within(registry,origin,length):
        if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:
            excluded.append((target.actor,'not_in_accepted_generation_lock'));continue
        dx=target.physical[0]-origin[0];dy=target.physical[1]-origin[1];dz=target.physical[2]-origin[2]
        forward=dx*math.cos(direction)+dy*math.sin(direction);side=-dx*math.sin(direction)+dy*math.cos(direction)
        if not(0<=forward<=length and abs(side)<=width/2 and abs(dz)<=300):
            excluded.append((target.actor,'outside_LOCAL_forward_rectangle'));continue
        kept.append(target)
    return _result(owner,e,packet,context,data,kept,origin,
        dict(shape='LOCAL_Shenlong_forward_rectangle',length=length,width=width,height=300,zongjiu=factor>1,
             source_motion_payload=prepared.proposal.payload_sha256,native_arrival_verified=False),excluded,policy=POLICY)
