"""双翼残痕真实来源与描述规则；缺失数值明确采用授权LOCAL。"""
import copy

QISHA=11144068;POJUN=11144070;ROOTS=(QISHA,POJUN);SUMMON=11141068
LOCAL_RULES=dict(qisha_heal_maximum_percent=1,sister_guard_damage_multiplier=3,sister_guard_radius_cm=500)
POLICY=('LOCAL 七杀妹妹每次实际正伤害命中恢复最大HP1%；'
    '妹妹化梦同步姐姐每0.5秒原脉冲，以妹妹为中心500cm、沿本次已付化梦数值3倍；'
    '原七杀对非玩家额外180%按2.8倍；破军非单体入伤0.5，原七杀魅影入伤0.2；'
    '妹妹生命周期使用原terrain/Store/sendall与原实体，客户端表现和真实敌方玩家尚未验收')


def selected(profile):
    f=profile.get('_fusion',{})
    return f.get('target')if f.get('effective_serial')and f.get('target')in ROOTS and f['target']in profile['skills']else None


def summon_root(profile):return selected(profile)or SUMMON


def rest_seconds(profile):return 0 if selected(profile)==QISHA else 30


def area_multiplier(profile):return .5 if selected(profile)==POJUN else .2


def before(d):
    root=selected(d.profile)
    if not root or d.context.get('sister_attack_proven')is not True:return
    if root==QISHA:
        if d.context.get('target_is_player')is not False:d.modify('damage_multiplier',0,operation='replace')
        else:d.modify('damage_multiplier',2.8,operation='multiply')
    if d.root==11141032:d.modify('damage_multiplier',3.,operation='multiply')


def sync_guard(e,phase):
    if not(e.profile['id']==11 and selected(e.profile)and phase['root']==11141032):return False
    from native_career_sequence import resolve_phase_row
    return bool(resolve_phase_row(e,phase,dict(scope=e.scope)).get('_local_xueyi_guard_source'))


def hit(d,sister):
    if selected(d.profile)!=QISHA or d.context.get('sister_attack_proven')is not True:return
    if d.context.get('target_is_player')is not False or d.context.get('damage',0)<=0:return
    key=f'{d.root}:{d.context["generation"]}:{d.context["flow"]}:{d.context["ordinal"]}'
    if sister['hp'][0]<sister['hp'][1]and d.once('fusion_sister_heal:'+key):
        d.action('heal_owned_sister',feature='fusion.qisha_hit_heal',actor=sister['actor'],
            expected_hp=sister['hp'],expected_revision=sister['revision'],amount=max(1,sister['hp'][1]//100),policy=POLICY)


def apply_heals(service,row,actions):
    from native_dungeon_packets import build_unit_powers
    applied=[];packets=[]
    for a in actions:
        if a.get('kind')!='heal_owned_sister'or a.get('feature')!='fusion.qisha_hit_heal':continue
        entity=row['entity']
        if(selected(service.e.profile)!=QISHA or entity is None or row['pending']or a['actor']!=entity['actor']
            or tuple(a['expected_hp'])!=tuple(entity['hp'])or a['expected_revision']!=row['revision']
            or a['amount']!=max(1,entity['hp'][1]//100)or a['policy']!=POLICY):
            raise ValueError('双翼七杀回血必须绑定本次真实妹妹命中和生命期')
        hp,maximum=entity['hp'];amount=min(a['amount'],maximum-hp)
        entity['hp']=(hp+amount,maximum);packets.append(build_unit_powers(entity['actor'],hp=entity['hp']))
        applied.append(dict(a,actual_amount=amount))
    return applied,packets


def unclaimed(actions,applied):
    return [a for a in actions if not any(v.get('kind')=='heal_owned_sister'and all(v.get(k)==x for k,x in a.items())for v in applied)]


def heal_phase(p,state,store,proposal=None):
    if p.controller.profile['id']!=11:return proposal
    actions=p.builder.finish().actions
    if not any(a.get('kind')=='heal_owned_sister'for a in actions):return proposal
    service=p.owner.c.sister_owner
    state=copy.deepcopy(proposal.state if proposal else state);row=service.ledger(state)
    applied,packets=apply_heals(service,row,actions)
    return service._prepare(proposal.event if proposal else'fusion_heal',p.facts['event_id'],state,row,
        packets=(*(proposal.packets if proposal else()),*packets),store_draft=store,
        applied=(*(proposal.applied if proposal else()),*applied))


def adapt(e,plan,context):
    if e.profile['id']!=11:return plan
    if plan['spell']not in ROOTS:return plan
    if selected(e.profile)!=plan['spell']:raise ValueError('实际已选择的双翼残痕必需')
    out=copy.deepcopy(plan)
    for stage in out['stages']:
        stage['row']['_career_current_support_root']=plan['spell']
        stage['row']['_career_support_policy']='双翼残痕描述只创建妹妹与落地聚拢，无姐姐起手生命攻击'
    return out


