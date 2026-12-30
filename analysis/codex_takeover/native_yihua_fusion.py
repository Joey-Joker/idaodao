"""醉笛梦花当前原文；醉心时长冲突按明确LOCAL逐层规则处理。"""
import math

QISHA=20013011;POJUN=20013016;ROOTS=frozenset((QISHA,POJUN))
LOCAL_RULES=dict(hold_seconds=16,decay_seconds=2.5,layers=7,crit_damage_per_layer=.1,
    duration_seconds=33.5,team_radius_cm=2500,image_seconds=5)
POLICY=('LOCAL 原文26秒与7层保持16秒、此后每2.5秒减1层冲突；优先逐层规则，'
    '首次减层在18.5秒，第7次在33.5秒消失；队伍范围沿原天地醉心2500cm。'
    '七杀幻象沿原解玉语独立RID/原模型5秒，本体防御与共享HP只结算一次；'
    '不宣称恢复原服务端参数或已验证原生动画。')


def selected(profile):
    f=profile.get('_fusion',{})
    return f.get('target')if f.get('effective_serial')and f.get('target')in ROOTS and f['target']in profile['skills']else None


def layers(start,now):
    if now<start:return 0
    return max(0,7-max(0,math.floor((now-start-16)/2.5)))


def cast(d):
    if d.root not in ROOTS:return False
    from native_yihua_mechanics import _target,_key,_roster,_delegate
    if selected(d.profile)!=d.root:raise ValueError('Actual selected Zuidi root required')
    if d.root==POJUN:raise ValueError('醉笛梦花破军需要实际敌方玩家链接，当前NPC通路不支持')
    c=d.context;target=_target(d)
    if c.get('target_is_player')is not False or c.get('target_is_owned_image')is True:
        raise ValueError('醉笛梦花七杀需要实际非玩家本体')
    if c['target_position'][3]!=c['position'][3]or c['distance_cm']>2000:
        raise ValueError('醉笛梦花原20米同层施放距离')
    d.action('allow_controlled_cast',feature='zuidi.controlled',states=['suppression'])
    d.action('clear_control',feature='zuidi.cleanse',target=d.actor,states=['suppression'])
    d.set_status('zuidi',33.5,start=d.now,allies=_roster(d,radius=2500),cast_key=_key(d),policy=POLICY)
    d.set_status('jieyu',5,target=target,cast_key=_key(d),image=None)
    _delegate(d,'jieyu.create_image','existing actual image identity/model/primary HP owner',subject=target,
        seconds=5,inherit_player_combo=False,local_policy=POLICY)
    return True


def before(d):
    s=d.status('zuidi')
    if not s:return
    d.modify('crit_damage_add',layers(s['start'],d.now)/10,operation='add')
    if s['source']==QISHA:
        if d.context.get('target_is_player')is True:d.modify('damage_multiplier',0.,operation='multiply')
        elif d.context.get('target_is_boss')is True:d.modify('damage_multiplier',1.1,operation='multiply')


def damage_stamp(e,state,now):
    s=(state or{}).get('career_semantics',{}).get('9',{}).get('statuses',{}).get('zuidi')if e.profile['id']==9 else None
    return (s['source'],s['cast_key'],layers(s['start'],now))if s and now<s['until']else None


def derived_values(owner,e,state,context,target,values):
    from native_yihua_team_source import sources,damage_values
    own=damage_stamp(e,state,context['now'])
    if not own and not any(s['variant']=='zuidi'for s in sources(owner,e,context)):return values,{}
    out=dict(values);facts=dict(context)
    if own:
        out['crit_damage_add']=out.get('crit_damage_add',0)+own[2]/10
        from native_career_owner_facts import _kind
        boss=_kind(target)[1]
        if boss is None and target.registry.private and target.node is owner.boss:boss=True
        if own[0]==QISHA and boss is True:out['damage_multiplier']*=1.1
    out=damage_values(owner,e,facts,out,state)
    return out,dict(yihua_fusion_damage_facts={k:facts[k]for k in(
        'now','scope','position','yihua_own_fusion_damage','yihua_team_damage_sources')if k in facts})


def validate_derived(p):
    from native_yihua_team_source import validate_damage
    for q in p.quotes:
        facts=q['damage_plan'].get('yihua_fusion_damage_facts')
        if facts is not None:validate_damage(p.owner,p.controller,facts)
