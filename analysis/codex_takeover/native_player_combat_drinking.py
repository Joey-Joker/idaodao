"""道生饮血纯投影；不授予关系、不计算伤害、不修改双方状态。"""
from dataclasses import dataclass,replace
import copy,hashlib,math,pickle
from native_dungeon_damage import Combatant,INT32_MAX,_resolve
from native_shenbing_passives import original_drinking_quote,resources
from native_career_damage_modifiers import bind,validate_binding
from native_player_combat_incoming import _checked as check_snapshot

ROOT=18105001
PROGRESS='daosheng_shenbing_progress'
POLICY=('LOCAL 原道生饮血条件；TotalDamage Mul1仅将原三伤害系数乘2；'
        'CritRatio Add999由typed force_crit与unblockable消费；不叠加额外伤害')
WUJI_POLICY='无迹对玩家使用原伤害阶段，精英终结由已注册 NPC 结算'
FIELDS=('m_nLifeDamageValue','m_fLifeDamageFactor','m_fGongLiDamageFactor')
OPERATIONS=tuple(dict(function='ModifyEventSkill',arguments=args)for args in(
    ['CritRatio','Add','999','None','0'],['TotalDamage','Mul','1','None','0']))
_SEAL=object()


def _sha(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


def _target_inputs(snapshot,target,now):
    check_snapshot(snapshot)
    if(type(now)not in(int,float)or not math.isfinite(now)or now<snapshot.observed_at):
        raise ValueError('道生饮血必须使用当前受方报价时刻')
    context=snapshot.context
    if(target.actor_id!=snapshot.lease.actor or target.actor_id!=context['scope'][0]
       or(target.hp,target.max_hp)!=tuple(context['powers'][0])
       or(target.dingli,target.max_dingli)!=tuple(context['powers'][3])
       or tuple(target.position)!=tuple(context['position'])or target.level!=snapshot.profile['level']):
        raise ValueError('道生饮血受方与当前快照不符')
    ids=[];groups=[]
    for buff in snapshot.state.get('buffs',{}).get(str(target.actor_id),{}).values():
        if buff['until']<=now:continue
        ids.append(buff['id'])
        if buff.get('definition_captured')is True and type(buff.get('group'))is int:
            groups.append(buff['group'])
    return(snapshot.signature,tuple(sorted(set(ids))),tuple(sorted(set(groups))))


@dataclass(frozen=True)
class Projection:
    seal:object;policy:str;request_digest:str;source_digest:str;progress_digest:str;profile_digest:str
    target_inputs:tuple;at:float;original_caster:object;caster:object;target:object
    gate:dict;career:object;qualified:bool;empowered:bool;signature:str

    def __deepcopy__(self,memo):return self


def _signature(p):
    return _sha((p.policy,p.request_digest,p.source_digest,p.progress_digest,p.profile_digest,
        p.target_inputs,p.at,p.original_caster,p.caster,p.target,p.gate,p.career,p.qualified,p.empowered))


def prepare(progress,caster,target,*,source_profile,source_facts,request_digest,
            target_snapshot,career_modifiers,now,policy):
    if policy!=POLICY:raise ValueError('道生饮血必须明确采用LOCAL三系数投影规则')
    if(type(caster)is not Combatant or type(target)is not Combatant
       or caster.kind!='player'or target.kind!='player'or caster.actor_id==target.actor_id
       or not caster.alive or caster.hp<=0 or not target.alive or target.hp<=0):
        raise ValueError('道生饮血只接受存活真实玩家双方')
    facts=source_facts;scope=tuple(facts['scope'])
    if(source_profile['id']!=0 or source_profile.get('_description_semantics_enabled')is not True
       or facts['root']!=ROOT or facts['phase']!=ROOT or facts['ordinal']!=1 or facts['last_phase']is not True
       or scope[0]!=caster.actor_id or facts['target']!=target.actor_id
       or ROOT not in source_profile['skills']or ROOT not in caster.learned_skills
       or caster.branches.get(ROOT)not in(None,ROOT)):
        raise ValueError('道生饮血需要原已付款单主击事实')
    if(type(request_digest)is not str or len(request_digest)!=64
       or any(ch not in'0123456789abcdef'for ch in request_digest)):
        raise ValueError('道生饮血需要原Request事实摘要')
    if request_digest!=_sha(facts):raise ValueError('道生饮血原Request事实摘要不符')
    if progress!=facts[PROGRESS]:raise ValueError('道生饮血神兵进度与原付款事实不符')
    target_inputs=_target_inputs(target_snapshot,target,now)
    definition=resources()['drinking_native']['definitions'][str(ROOT)]
    callbacks=definition['functions']
    if(set(callbacks)!={'PreCastFunc'}or len(callbacks['PreCastFunc'])!=3
       or [row['ordinal']for row in callbacks['PreCastFunc']]!=[1,2,3]
       or any(row['operations']!=list(OPERATIONS)for row in callbacks['PreCastFunc'])):
        raise ValueError('道生饮血原回调或操作schema超出已审计范围')
    gate=original_drinking_quote(progress,root_skill=ROOT,resolved_skill=ROOT,
        learned_skills=caster.learned_skills,target=target.actor_id,target_hp=(target.hp,target.max_hp),
        target_rage=None,target_buff_ids=target_inputs[1],target_buff_groups=target_inputs[2],
        owned_decorators=source_profile.get('deco_ids',()))
    selected=gate['selected_frames']
    if(set(selected)!={'PreCastFunc'}or len(selected['PreCastFunc'])>1
       or gate['logic_operations']or gate['precast_operations']not in([],list(OPERATIONS))):
        raise ValueError('道生饮血原条件结果或操作schema超出已审计范围')
    qualified=bool(gate['precast_operations'])
    from native_player_combat_daosheng import expected_node
    expected=expected_node(source_profile,facts)
    if caster.skill_catalog is None or caster.skill_catalog['nodes'][str(ROOT)]!=expected:
        raise ValueError('道生饮血必须从原技能系数开始投影')
    leaves,_=_resolve(ROOT,caster.skill_catalog,ROOT,False)
    if tuple(leaf['skill_id']for leaf in leaves)!=(ROOT,):raise ValueError('道生饮血仅允许原唯一主击leaf')
    identity=dict(actor=caster.actor_id,target=target.actor_id,root=ROOT,skill=ROOT,
        scope=scope,flow=facts['flow'],generation=facts['generation'],phase='default:1')
    if career_modifiers is not None:validate_binding(career_modifiers,**identity)
    projected=caster;career=career_modifiers
    if qualified:
        data=copy.deepcopy(caster.skill_catalog);fields=data['nodes'][str(ROOT)]['fields']
        for name in FIELDS:
            value=fields[name]*2
            if type(value)not in(int,float)or not math.isfinite(value)or not 0<=value<=INT32_MAX:
                raise ValueError('道生饮血投影系数超出原数值范围')
            fields[name]=value
        projected=replace(caster,skill_catalog=data)
        career=replace(career,force_crit=True,unblockable=True)if career is not None else bind(
            dict(force_crit=True,unblockable=True),**identity)
        validate_binding(career,**identity)
    p=Projection(_SEAL,POLICY,request_digest,_sha(facts),_sha(progress),_sha(source_profile),
        target_inputs,float(now),caster,projected,target,gate,career,qualified,
        facts.get('zhenwu_empowered_daosheng')is True,'')
    return replace(p,signature=_signature(p))


def prepare_wuji(caster,target,*,source_profile,source_facts,request_digest,target_snapshot,career_modifiers,now):
    from native_player_combat_wuji import ROOT as root,HIT,expected_node
    facts=source_facts;scope=tuple(facts['scope'])
    if(type(caster)is not Combatant or type(target)is not Combatant or caster.kind!='player'or target.kind!='player'
       or facts['root']!=root or facts['phase']!=HIT or facts['ordinal']!=2 or facts['last_phase']is not True
       or facts['target']!=target.actor_id or scope[0]!=caster.actor_id or request_digest!=_sha(facts)
       or caster.skill_catalog['nodes'][str(HIT)]!=expected_node(source_profile,caster.actor_id,lambda:now)):
        raise ValueError('无迹饮血必须绑定原付款第二段及当前受方')
    inputs=_target_inputs(target_snapshot,target,now)
    identity=dict(actor=caster.actor_id,target=target.actor_id,root=root,skill=HIT,scope=scope,
        flow=facts['flow'],generation=facts['generation'],phase='default:2')
    if career_modifiers is not None:validate_binding(career_modifiers,**identity)
    p=Projection(_SEAL,WUJI_POLICY,request_digest,_sha(facts),None,_sha(source_profile),inputs,float(now),
        caster,caster,target,{},career_modifiers,False,False,'')
    return replace(p,signature=_signature(p))


def validate_bound(p,*,source_profile,source_digest,request_digest,target_snapshot,now):
    if(type(p)is not Projection or p.seal is not _SEAL or p.policy not in(POLICY,WUJI_POLICY)or p.signature!=_signature(p)):
        raise ValueError('道生饮血投影封印或内容改变')
    if(request_digest!=p.request_digest or source_digest!=p.source_digest
       or source_digest!=request_digest or _sha(source_profile)!=p.profile_digest):
        raise ValueError('道生饮血原Request、进度或源事实改变')
    if now<p.at or _target_inputs(target_snapshot,p.target,now)!=p.target_inputs:
        raise ValueError('道生饮血受方快照或有效Buff条件改变，须重新报价')
    return True


def validate(p,*,source_profile,source_facts,request_digest,target_snapshot,now):
    return validate_bound(p,source_profile=source_profile,source_digest=_sha(source_facts),
        request_digest=request_digest,target_snapshot=target_snapshot,now=now)
