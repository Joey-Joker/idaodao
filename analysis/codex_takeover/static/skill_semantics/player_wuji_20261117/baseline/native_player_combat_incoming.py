"""真人首片受击事实与扣费前检查；不签发关系、不跨线程读取Entry。

Snapshot/Relation仍由原连接owner签发。这里只投影副本与列出尚无接收方的
跨角色动作；Bianfu/God仍使用目标连接原防御报价和原Store。
"""
from dataclasses import dataclass
import copy,math
from fashion_youyu_effects import _check as check_snapshot

from native_player_combat_skills import HEGUANG as ROOT,check as check_skill,attack_facts
POLICY='LOCAL signed player primary damage; ordinary body or authenticated Weiming driver origin'
ATTACK_FACTS=dict(counterable=True,attack_is_ranged=True,pierces_immunity=False,
    pierces_control_immunity=False,attack_has_control=False,incoming_unblockable=False)
_SEAL=object()


class Unsupported(ValueError):
    def __init__(self,reasons):
        self.reasons=tuple(reasons)
        super().__init__('first_slice_unsupported: '+', '.join(self.reasons))


@dataclass(frozen=True)
class PlayerSource:
    seal:object
    relation:object
    skill:int
    flow:int
    drinking:object=None

    def __deepcopy__(self,memo):return self


def bind_source(relation,*,actor,skill,flow,drinking=None):
    from native_player_combat_relation import Relation
    if type(relation)is not Relation:raise ValueError('真人来袭须有原Relation授权')
    relation.service.validate(relation,relation.target,check_snapshots=True)
    check_skill(relation.root,skill)
    if relation.flow!=flow or relation.source.actor!=actor:
        raise ValueError('真人首片仅接受原授权普通主击/流水/攻击者')
    if relation.driver is not None and relation.driver['skill']!=skill:
        raise ValueError('真人驱影来袭子段与原签发来源不符')
    if drinking is not None:
        from native_player_combat_daosheng import validate_drinking
        validate_drinking(drinking,relation,relation.service.registry.clock())
    elif relation.root==18105001:raise ValueError('道生来袭缺少当前受方饮血条件投影')
    return PlayerSource(_SEAL,relation,skill,flow,drinking)


def validate_source(source,*,check_snapshots=True):
    if type(source)is not PlayerSource or source.seal is not _SEAL:
        raise ValueError('真人来袭来源封印无效')
    r=source.relation
    check_skill(r.root,source.skill)
    if source.flow!=r.flow:
        raise ValueError('真人来袭技能或流水改变')
    r.service.validate(r,r.target,check_snapshots=check_snapshots)
    if r.driver is not None and r.driver['skill']!=source.skill:
        raise ValueError('真人驱影来袭子段改变')
    return r.source_snapshot


def _checked(snapshot):
    # 原签名检查也复核已发布视图、连接生命期和时效；不读取远端Entry。
    from fashion_youyu_effects import Snapshot
    if type(snapshot)is not Snapshot:raise ValueError('真人受击须有原签名Snapshot')
    with snapshot.service.registry.lock:check_snapshot(snapshot)


def preflight_snapshot(snapshot,at,skill_facts):
    """返回blocked/required_quotes；ready才可进入原技能扣费。

    incoming_quote是目标owner完整未截断伤害报价；bianfu_transition是该owner
    在职业减伤之后的原盾报价。此检查不替代原quote的owner验证和提交前CAS。
    """
    _checked(snapshot)
    if type(at)not in(int,float)or not math.isfinite(at)or at<snapshot.observed_at:
        raise ValueError('真人防御检查时刻早于原快照')
    for key in ATTACK_FACTS:
        if type(skill_facts.get(key))is not bool:raise ValueError('真人招式事实须明确：'+key)
    profile=snapshot.profile;career=profile['id'];state=snapshot.state
    statuses=state.get('career_semantics',{}).get(str(career),{}).get('statuses',{})
    live={k:v for k,v in statuses.items()if at<v['until']}
    blocked=[];required=[]
    if profile.get('_description_semantics_enabled')is True:
        guarded={0:'shangshan_guard',3:'drinking_parry',8:'parry',13:'guard'}
        tag=guarded.get(career)
        if tag in live and not skill_facts['pierces_immunity']:
            blocked.append('active_'+tag+'_needs_player_counter_receiver')
        if career==5 and 'baohun_armed'in live and at<live['baohun_armed']['incoming_until']:
            ghost=live.get('stealth')
            immune=('retreat_immunity'in live or 'baohun_immunity'in live
                    or ghost is not None and at<ghost['ghost_until'])
            if not immune or skill_facts['pierces_immunity']:
                blocked.append('active_baohun_armed_needs_player_followup_receiver')
        if career==9 and 'huajian'in live and not skill_facts['pierces_immunity']:
            blocked.append('active_huajian_needs_player_control_receiver')
        if career==4 and 43002 in profile.get('_knack_deco_groups',()):
            baoyu=live.get('baoyu')
            if baoyu and not baoyu.get('transferred')and baoyu['mode']!='puppet_only'and not skill_facts['pierces_immunity']:
                blocked.append('active_baoyu_wuqu_needs_player_control_and_injury_receiver')
        if career==7:
            import native_tianxiang_mechanics as tx
            if 'sushou_counter'in live:
                blocked.append('active_sushou_counter_needs_player_damage_receiver')
            if(tx.PASSIVE in profile['skills']and 'passive_lock'not in live
               and 'passive_immunity'not in live and 'windwall'not in live and 'sushou_counter'not in live):
                quote=skill_facts.get('incoming_quote')
                if quote is None:required.append('tianxiang_threshold_requires_complete_incoming_quote')
                else:
                    _check_quote(snapshot,quote)
                    hp,mx=snapshot.context['powers'][0];damage=quote['incoming_damage']
                    if damage>0 and 5*(hp-damage)<mx:
                        blocked.append('tianxiang_threshold_control_area_needs_player_control_receiver')
    from native_wudu_bianfu import SHIELD,WUQU,Transition
    marker=state.get('buffs',{}).get(str(snapshot.lease.actor),{}).get(str(SHIELD))
    if career==5 and WUQU in profile.get('_knack_deco_groups',())and marker and at<marker['until']:
        shield=skill_facts.get('bianfu_transition')
        if shield is None:required.append('bianfu_wuqu_break_requires_original_shield_quote')
        else:
            if(type(shield)is not Transition or shield.before.scope!=tuple(snapshot.context['scope'])
               or shield.before.variant!=WUQU or shield.at!=at or shield.expected_hp!=tuple(snapshot.context['powers'][0])):
                raise ValueError('武曲破盾检查须对应本方原盾/时刻/气血报价')
            if shield.control:blocked.append('bianfu_wuqu_break_needs_player_control_receiver')
    return dict(policy=POLICY,blocked=tuple(blocked),required_quotes=tuple(required),ready=not blocked and not required)


def _check_quote(snapshot,quote):
    if(quote.get('incoming_complete')is not True or quote.get('incoming_quote_mode')is not True
       or quote['target']!=snapshot.lease.actor or tuple(quote['expected_hp'])!=tuple(snapshot.context['powers'][0])):
        raise ValueError('真人防御检查须有本方完整未截断伤害报价')
    damage=quote['incoming_damage']
    if type(damage)is not int or not 0<=damage<2**31:raise ValueError('真人原来袭伤害无效')
    if sum(h['incoming_damage']for h in quote['hits'])!=damage:
        raise ValueError('真人原来袭总伤害与实际命中叶不符')


_DAMAGE_ACTIONS=frozenset(('counter_attack','followup_damage','owned_reflected_damage','owned_periodic_damage',
    'owned_after_defense','soul_damage','damage_request','scheduled_damage','periodic_damage',
    'periodic_area_damage','area_damage_request','authorized_followup','sequence_request','entry_branch',
    'additional_hit_request','lifesteal','life_steal','reflect_damage','delegate_mechanic'))
_SELF_ACTIONS=frozenset(('cancel_incoming_damage','prevent_damage','prevent_control','cancel_incoming_control',
    'control_immunity_request','clear_control','combat_stat_modifier','stat_lease','cooldown','set_cooldown',
    'cooldown_set','cooldown_reduce','allow_recast','movement_speed_lease','stealth','heal_target',
    'shield_target','add_buff_request','clear_buff_request','requires_fact','require_fact','defer_mechanic','delegate'))


def check_actions(actions,*,actor,source_actor,before_powers=None,after_powers=None):
    """目标自身防护可继续；跨owner伤害/控制/回血不得被当成diagnostic丢弃。"""
    reasons=[]
    if before_powers is not None or after_powers is not None:
        if before_powers is None or after_powers is None:raise ValueError('来源资源检查须有完整前后快照')
        if actor==source_actor and tuple(before_powers[0])!=tuple(after_powers[0]):
            reasons.append('source_hp_change_requires_source_owner_settlement')
    for action in actions:
        kind=action['kind']
        if(kind=='counter_skill_request'and action.get('no_extra_damage_guessed')is True
           and action.get('cause_skill')in(16102001,16130002)and action.get('attacker')==source_actor):
            continue
        if kind in _DAMAGE_ACTIONS:
            reasons.append(kind+'_requires_player_secondary_receiver');continue
        target=action.get('target','self')
        if target not in('self',actor):
            reasons.append(kind+'_cross_owner_target');continue
        if kind not in _SELF_ACTIONS:reasons.append(kind+'_has_no_first_slice_owner')
    if reasons:raise Unsupported(reasons)
    return True


def augment_player_source(source,defender_context):
    """同一Registry锁内验证本次PlayerSource并投影；不授予后续免检权限。"""
    if type(source)is not PlayerSource or source.seal is not _SEAL:
        raise ValueError('真人来袭来源封印无效')
    relation=source.relation
    with relation.service.registry.lock:
        snapshot=validate_source(source)
        from native_player_combat_heguang import incoming_facts
        facts=incoming_facts(relation)
        if source.drinking is not None:
            from native_player_combat_daosheng import validate_drinking
            validate_drinking(source.drinking,relation,relation.service.registry.clock())
            facts['incoming_unblockable']=source.drinking.career is not None and source.drinking.career.unblockable
        return _project_player_facts(snapshot,defender_context,facts,relation)


def augment_player_facts(source_snapshot,defender_context,skill_facts,*,relation=None):
    """只投影原快照；敌对授权由调用方的Relation在源/目标owner分别校验。"""
    if relation is None:_checked(source_snapshot)
    else:
        relation.service.validate(relation,relation.target)
        if relation.source_snapshot is not source_snapshot:raise ValueError('玩家来袭事实不是当前保留来源快照')
    return _project_player_facts(source_snapshot,defender_context,skill_facts,relation)


def _project_player_facts(source_snapshot,defender_context,skill_facts,relation):
    for key in ATTACK_FACTS:
        if type(skill_facts.get(key))is not bool:raise ValueError('真人招式事实须明确：'+key)
    out=copy.deepcopy(defender_context);source=source_snapshot.context
    actor=source_snapshot.lease.actor;generation=source_snapshot.entry_id
    physical=tuple(source['position']);position=tuple(out['position']);origin=physical
    if relation is not None and relation.driver is not None:
        from native_career_target_registry import point
        driver=relation.driver
        if tuple(driver['body_position'])!=physical:
            raise ValueError('真人驱影本体位置与原来源快照不符')
        origin=point(driver['origin'])
        if origin[3]!=position[3]:raise ValueError('真人驱影来袭不在相同物理层')
    if physical[3]!=position[3]:raise ValueError('真人来袭来源不在相同物理层')
    if actor==out['scope'][0]:raise ValueError('真人来袭来源不能是受击者本人')
    powers=copy.deepcopy(source['powers']);hp=tuple(powers[0])
    if hp[0]<=0:raise ValueError('倒地真人不能签发新来袭')
    distance=math.dist(position[:3],physical[:3])
    out.update(attacker=actor,attacker_generation=generation,attacker_is_player=True,
        attacker_is_enemy=True,attacker_position=origin,incoming_source_is_other=True,
        target=actor,target_generation=generation,target_is_player=True,target_is_enemy=True,
        target_is_boss=False,target_is_elite=False,target_is_head=False,target_alive=True,
        target_position=physical,target_powers=powers,target_hp_before=hp,target_hp=hp,
        target_count=1,target_player_count=1,player_target_count=1,distance=distance,distance_cm=distance,
        target_distance=distance,attack_distance=math.dist(position[:3],origin[:3]),
        **{k:skill_facts[k]for k in ATTACK_FACTS})
    # 技能类型来自原批准首片映射；距离仅用于范围判断，不据距离猜远程/近战。
    out['incoming_control_ordinary']=skill_facts.get('incoming_control_ordinary',False)
    if type(out['incoming_control_ordinary'])is not bool:raise ValueError('真人普通控制事实须明确')
    out['bypass_immunity']=out['pierces_immunity']
    out['incoming_front']=None
    angle=out.get('original_native_facing_radians')
    if angle is not None:
        if type(angle)not in(int,float)or not math.isfinite(angle):raise ValueError('本方真实朝向无效')
        out['incoming_front']=math.cos(angle)*(origin[0]-position[0])+math.sin(angle)*(origin[1]-position[1])>=0
    origins=out.setdefault('fact_origins',{})
    origins.update(incoming='signed actual player Snapshot;Relation checked separately by both owners',
        attacker_generation='actual published player Entry identity;not cast generation',
        target_position='signed actual player body position;never substituted with driver origin',
        attack_distance='actual defender position and source-owner sealed driver origin'if relation is not None and relation.driver is not None else'signed actual player body position',
        incoming_front='actual defender pose;LOCAL front half-plane'if angle is not None else'actual defender facing unavailable')
    for key in ATTACK_FACTS:origins[key]=POLICY
    return out
