"""剑荡九霄当前原文；数值缺口采用用户授权的显式离线规则。"""
QISHA=16130001;POJUN=16130002
ROOTS=frozenset((QISHA,POJUN))
QISHA_STATUS='jiandang_qisha';POJUN_STATUS='jiandang_pojun';GUARD='jiandang_counter'
LOCAL_RULES=dict(poxue_damage_multiplier=10,jiuxiao_damage_per_sword=.2,
    counter_radius_cm=500,jiuxiao_radius_cm=800,jiuxiao_forward_half_volume=True)
POLICY=('LOCAL 七杀天峰头目额外4倍按原基础1+4=5倍解释，替换普通强化2倍，再乘非玩家1.1；'
    '七杀破穴取当前原破穴10倍；九霄沿飞燕剑意2/3/4/6/11击、每剑意减1秒CD及连打25%，'
    '每剑意额外提高20%伤害，原800cm球取前方半球；化解沿无痕500cm半径，无额外反击伤害或剑意；'
    '周期剑意仅在状态存续的实际轮询增长一次，迟到不补历史次数；不宣称原服缺失系数已恢复')


def cast(d):
    from native_taibai_mechanics import ROOTS as skills,PASSIVE
    for root in sorted((skills-ROOTS-{PASSIVE})&set(d.profile['skills'])):d.cooldown(root,reset=True)
    cur,maximum=d.pair(9);d.change(9,maximum-cur)
    d.action('resource_restore',resource='neixi',amount=240,native_mapping_required=True,maximum_clamp_required=True)
    d.action('cleanse_control_request',kinds=['suppression'],skill=d.root)
    if d.root==QISHA:
        d.set_status(QISHA_STATUS,30,next_tick=d.now+3,interval=3)
    else:
        d.set_status(POJUN_STATUS,15,next_tick=d.now+2,interval=2)
        d.set_status(GUARD,5,flow=d.context['flow'],generation=d.context['generation'],
            counter_radius_cm=LOCAL_RULES['counter_radius_cm'])
    d.handled.add('jiandang.current_description.cast')


def empower(d):
    from native_taibai_mechanics import TIANFENG,FEIYAN,FENGLEI,POXUE,_save_cast
    if d.root not in(TIANFENG,FEIYAN,FENGLEI,POXUE):return False
    qisha=d.status(QISHA_STATUS);guard=d.status(GUARD)
    if qisha:
        _save_cast(d,empowered=True,fusion_source=QISHA);return True
    if d.root==FEIYAN and d.status(POJUN_STATUS):
        _save_cast(d,empowered=True,fusion_source=POJUN,jiuxiao=True);return True
    if d.root!=FEIYAN and guard:
        d.remove_status(GUARD);_save_cast(d,empowered=True,fusion_source=POJUN)
        return True
    return False


def tick(d):
    for tag in(QISHA_STATUS,POJUN_STATUS):
        status=d.status(tag)
        if status and d.now>=status['next_tick']:
            d.change(9,1)
            d.own['statuses'][tag]['next_tick']=d.now+status['interval']


def validate_tick(e,state,at):
    if e.profile['id']!=1:return
    own=state.get('career_semantics',{}).get('1',{}).get('statuses',{})
    for tag in(QISHA_STATUS,POJUN_STATUS):
        status=own.get(tag)
        if status and status['next_tick']<=at<status['until']<=e.clock():
            raise ValueError('Jiandang sword restore source expired before Store')


def before_damage(d,meta):
    from native_taibai_mechanics import POXUE,FEIYAN
    active=d.status(QISHA_STATUS)
    if active and d.context.get('target_is_player')is False:
        d.modify('damage_multiplier',1.1,operation='multiply')
    if (active or meta.get('fusion_source')==QISHA)and d.context.get('target_is_player')is True:
        d.modify('damage_multiplier',0,operation='multiply')
    if d.root==POXUE and meta.get('fusion_source')==QISHA and d.context.get('target_is_player')is False:
        d.modify('damage_multiplier',LOCAL_RULES['poxue_damage_multiplier'],operation='multiply')
    if d.root==FEIYAN and meta.get('jiuxiao'):
        d.modify('damage_multiplier',1+LOCAL_RULES['jiuxiao_damage_per_sword']*meta['sword_spent'],operation='multiply')
