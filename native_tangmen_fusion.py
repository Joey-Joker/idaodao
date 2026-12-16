"""霰雨翎华原文：已确认傀儡、原技能数值与同Store连续结算。"""
import copy
from native_career_mechanic_state import profile_fingerprint

QISHA=14405006;POJUN=14405009;ROOTS=frozenset((QISHA,POJUN))
STAR='linghua_star';MARK='_linghua_phase'
LOCAL_RULES=dict(qisha_ticks=100,qisha_seconds=10,qisha_interval=.1,
    qisha_tick_original_fraction=.1,pojun_charge_seconds=.3,pojun_second_delay_seconds=.3,
    radius_cm=1000,pojun_per_extra_player_damage=.2)
POLICY=('LOCAL 七杀首爆沿原14405006正数值；持续部分缺独立已证关联，每次取首爆原系数10%，'
    '非玩家额外200%另乘3；首爆后立即首次持续攻击，再每0.1秒，最多100次且10秒截止，迟到不补历史次数；'
    '破军缺正系数，两段各沿被替换爆天星14113001原数值/行为，蓄力0.3秒、两段间隔0.3秒；'
    '两形态沿七杀原1000cm傀儡中心球；破军每多一玩家LOCAL+20%，真实玩家来源仍待恢复；'
    '原破军Category9门槛仅在本融合真实已确认安置傀儡时替换，保留原条件证据')


def selected(profile):
    f=profile.get('_fusion',{})
    return f.get('target')if f.get('effective_serial')and f.get('target')in ROOTS and f['target']in profile['skills']else None


def tag(root):return 'linghua:'+str(root)


def cast(d):
    if d.root==14101001 and selected(d.profile)==QISHA:d.set_status(STAR,10)
    if d.root not in ROOTS:return False
    if selected(d.profile)!=d.root:raise ValueError('Actual selected learned Linghua required')
    from native_tangmen_mechanics import _snapshot,_placed,_key,_cancel_bind
    puppet=_placed(d)if d.root==POJUN else _snapshot(d)
    _cancel_bind(d,'accepted Linghua puppet skill')
    star=d.remove_status(STAR)if d.root==QISHA else None
    d.set_status(tag(d.root),10 if d.root==QISHA else 3,actor=puppet['actor'],cast_key=_key(d),
        mode='puppet_only',star=bool(star),started=d.now,policy=POLICY)
    d.modify('allow_low_airborne',1,operation='replace')
    return True


def project_row(e,root,row,context,mechanic):
    if e.profile['id']!=4 or root!=POJUN or row['id']!=root or mechanic is None:return row
    if selected(e.profile)!=POJUN or mechanic.profile_sha256!=profile_fingerprint(e.profile):
        raise ValueError('Actual Linghua Pojun cast proposal required')
    from native_career_tangmen_channels import _puppet
    puppet=_puppet(e._career_cast_owner,e,context)
    if puppet['mode']!='placed':raise ValueError('Actual placed Linghua Pojun puppet required')
    from native_entry_skills import args
    fn=row['functions']['NeedsStatusFunc'];frames=fn['frames']
    if(len(frames)!=1 or [o['operation_name']for o in frames[0]['conditions']]!=['IsHaveBuff','Not']
        or args(frames[0]['conditions'][0])!=['EventSource','Category','9','Stack','1','Source','All','>=','0','True']
        or [(o['operation_name'],args(o))for o in frames[0]['operations']]!=[('ErrorMsg',['25011']),('BlockEvent',['All'])]):
        raise ValueError('Exact original Linghua Pojun Category9 frame changed')
    out=copy.deepcopy(row);out['functions']['NeedsStatusFunc']['frames']=[]
    out['_linghua_guard_replacement']=dict(original=copy.deepcopy(fn),puppet=puppet['actor'],revision=puppet['revision'],policy=POLICY)
    return out


def adapt(e,plan,context):
    root=plan['spell']
    if e.profile['id']!=4 or root not in ROOTS:return plan
    from native_career_sequence import _stage
    from native_career_tangmen_channels import _puppet
    puppet=_puppet(e._career_cast_owner,e,context)
    if root==POJUN and puppet['mode']!='placed':raise ValueError('Linghua Pojun needs placed puppet')
    out=copy.deepcopy(plan);stages=[];count=101 if root==QISHA else 2
    for n in range(1,count+1):
        stage=_stage(e,root,root,hold=(0 if n==1 else .1)if root==QISHA else .3,
            delay=300 if root==POJUN and n==1 else 0)
        row=stage['row']
        if root==POJUN:
            source=e.row(14113001);row['words'][24:29]=source['words'][24:29]
            row['behaviorID']=stage['behavior']=source['behaviorID']
            row['_local_career_damage_source']=dict(root=14113001,skill=14113001,policy=POLICY)
        row['selection'].update(range=1000,distanceMax=1000)
        row[MARK]=dict(root=root,flow=plan['flow'],generation=plan['generation'],ordinal=n,
            puppet=copy.deepcopy(puppet),scope=tuple(context['scope']),profile=profile_fingerprint(e.profile),policy=POLICY)
        stage.update(semantic_ordinal=n,career_minimum_gap=0,career_actual_phase_precast_required=False,
            open_routine=3 if stage['delay']else 0x101,default_routine=0x101)
        stages.append(stage)
    out['stages']=stages;return out


def facts(owner,e,phase,row,facts):
    marker=row.get(MARK)
    if not marker:return facts
    if(e.profile['id']!=4 or selected(e.profile)!=phase['root']or marker['root']!=phase['root']
        or marker['flow']!=phase['flow']or marker['generation']!=phase['generation']
        or marker['ordinal']!=phase['ordinal']or tuple(marker['scope'])!=e.scope
        or marker['profile']!=profile_fingerprint(e.profile)):
        raise ValueError('Actual issued Linghua phase binding changed')
    from native_career_tangmen_channels import _puppet
    puppet=_puppet(owner,e,facts)
    status=e.state['career_semantics']['4']['statuses'].get(tag(phase['root']))
    if(not status or e.clock()>=status['until']or status['actor']!=puppet['actor']
        or status['cast_key']!=f'{phase["root"]}:{phase["generation"]}:{phase["flow"]}'):
        raise ValueError('Actual active Linghua puppet source expired')
    if phase['root']==POJUN and puppet['mode']!='placed':raise ValueError('Linghua Pojun placed puppet revoked')
    out=copy.deepcopy(facts);out.update(puppet=copy.deepcopy(puppet),puppet_attack_proven=True,
        damage_source='puppet',damage_source_actor=puppet['actor'],tangmen_damage_origin=tuple(puppet['position']),linghua_phase=marker)
    return out


def validate_cast(owner,e,context):
    if e.profile['id']!=4 or context['root']not in ROOTS:return
    from native_career_tangmen_channels import _puppet
    current=_puppet(owner,e,context);before=context['puppet']
    if any(current[k]!=before[k]for k in('actor','revision','position','mode')):
        raise ValueError('Linghua cast puppet changed before Store')
    star=(e.state or{}).get('career_semantics',{}).get('4',{}).get('statuses',{}).get(STAR)
    if context['root']==QISHA and star and context['now']<star['until']<=e.clock():
        raise ValueError('Linghua Xingyu source expired before Store')


def validate_phase(owner,e,facts):
    if e.profile['id']!=4 or facts['root']not in ROOTS:return
    from native_career_tangmen_channels import _puppet
    current=_puppet(owner,e,facts);before=facts['puppet']
    if any(current[k]!=before[k]for k in('actor','revision','position','mode')):
        raise ValueError('Linghua phase puppet changed before Store')
    status=e.state['career_semantics']['4']['statuses'].get(tag(facts['root']))
    if not status or e.clock()>=status['until']:raise ValueError('Linghua phase source expired before Store')


def before_damage(d):
    if d.root not in ROOTS:return
    marker=d.context['linghua_phase'];ordinal=marker['ordinal'];status=d.status(tag(d.root))
    if d.root==QISHA:
        if d.context.get('target_is_player')is True:d.modify('damage_multiplier',0,operation='multiply');return
        if ordinal==1:
            if d.context.get('target_super_armor')is True:d.modify('damage_multiplier',1.44,operation='multiply')
            if d.context['target_count']==1:d.modify('damage_multiplier',2,operation='multiply')
            if status['star']:d.modify('damage_multiplier',2,operation='multiply')
        else:d.modify('damage_multiplier',.3,operation='multiply')
    elif d.context.get('target_super_armor')is True:d.modify('damage_multiplier',1.44,operation='multiply')


def hit(d):
    if d.root not in ROOTS:return False
    if d.root==POJUN and d.context.get('hit')is True and d.context.get('damage',0)>0 and d.context['linghua_phase']['ordinal']==2:
        from native_tangmen_mechanics import _key,_reduce_ruyan
        if d.once('linghua_second:'+_key(d)+':'+str(d.context['target'])):_reduce_ruyan(d,2,'linghua.pojun_ruyan')
    return True


def select_targets(owner,e,packet,context,data):
    phase,row,registry,cast,origin=data
    if e.profile['id']!=4 or phase['root']not in ROOTS:return None
    actual=facts(owner,e,phase,row,dict(context,now=e.clock()))
    center=actual['tangmen_damage_origin']
    from native_career_target_registry import within
    from native_career_description_selection import _result
    targets=[t for t in within(registry,center,1000)if registry.private or cast['generation_map'].get(t.actor)==t.generation]
    return _result(owner,e,packet,context,data,targets,center,
        dict(shape='Linghua_actual_puppet_sphere',radius=1000,puppet_actor=actual['puppet']['actor']),policy=POLICY)
