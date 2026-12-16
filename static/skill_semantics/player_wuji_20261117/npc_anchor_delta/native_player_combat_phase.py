"""真武普通和光/微明真人主击的源方纯提案；关系授权、受方结算及安装属于上层owner。"""
from dataclasses import dataclass,replace
import copy,hashlib,math,pickle
from native_career_mechanic_dispatch import Builder
from native_career_mechanic_state import NAMESPACE
from native_career_damage_modifiers import bind as bind_math
from native_career_phase_sources import caster as source_caster,resolution
from native_dungeon_damage import player_from_profile
from native_career_target_registry import point

from native_player_combat_skills import HEGUANG as ROOT,WEIMING,DRIVER,DAOSHENG,WUJI,LEAVES,check as check_skill
POLICY='LOCAL player ordinary Heguang/Weiming issued primary phase v2'
_SEAL=object()
_TARGET_FACTS=frozenset(('target_position','target_powers','target_hp','target_hp_before',
    'target_broken','target_dingli_broken','target_alive','target_state','target_native_status',
    'target_generation','target_scope','target_wire_position','distance','distance_cm','target_distance','attack_distance',
    'target_control_immune','target_super_armor'))


def _sha(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


def _live(owner,e,context,*,stage='prepare',root=ROOT,skill=ROOT,phase=None):
    check_skill(root,skill)
    if stage not in('prepare','settle'):raise ValueError('真人主击源方校验阶段无效')
    if (e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=0
        or root not in e.profile['skills']or not e.handles(root)
        or getattr(e,'_career_cast_owner',None)is not owner
        or owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile
        or owner.mall.actor!=e.actor or not owner.active()):
        raise ValueError('真人主击源方必须属于当前已绑定Entry owner')
    scope=(e.actor,owner.map_id,owner.scene,0)
    if context['scope']!=scope:raise ValueError('真人主击源方场景改变')
    position=point(context['position'])
    if stage=='prepare':
        sample=owner._sample()
        if sample is None:raise ValueError('真人主击源方新鲜姿态不可用')
        current=tuple(sample['physical_position'])+(sample['position'][3],)
        if position!=point(current):raise ValueError('真人主击源方姿态改变')
    powers=dict(owner.c.active[1].bag.effect_handler.powers);powers.update(owner.store.state.powers)
    powers={i:tuple(v)for i,v in powers.items()}
    if powers!={i:tuple(v)for i,v in context['powers'].items()}or powers[0][0]<=0:
        raise ValueError('真人主击源方资源改变或已死亡')
    target=context['target']
    if type(target)is not int or target==e.actor or target<=0 or (target>>48)&15!=1:
        raise ValueError('真人主击需要另一个真实玩家RID；此检查不授予敌对关系')
    target_position=point(context['target_position'])
    row=e.stage_row(root,skill)
    if root==DAOSHENG:
        from native_player_combat_daosheng import preview_row,phase_facts
        row=preview_row(e,context)if phase is None else phase_facts(e,phase,context)[0]
    if root==WUJI and phase is not None:
        from native_player_combat_wuji import phase_facts
        row=phase_facts(e,phase,context)[0]
    if resolution(e,row)[0]!=(skill,):raise ValueError('真人主击只支持原单一主击leaf')
    minimum=row['selection']['distanceMin'];maximum=row['selection']['distanceMax']
    distance=math.dist(position[:3],target_position[:3])
    if position[3]!=target_position[3]or not minimum<=distance<=maximum:
        raise ValueError('真人主击目标超出原范围或物理层')
    return scope,powers,row,distance


def _plain(e,state,flow,generation,now,root=ROOT):
    own=state.get(NAMESPACE,{}).get('0',{}).get('statuses',{})
    if root not in(ROOT,WEIMING,DAOSHENG):
        for key in('chongying_armed',f'empowered:{root}:{generation}:{flow}'):
            if own.get(key,{}).get('until',0)>now:raise ValueError('真人首片不支持冲盈强化')
    if root==WEIMING:
        buffs=state.get('buffs',{}).get(str(e.actor),{})
        if any(b['until']>now and b['id']==180201 for b in buffs.values()):
            raise ValueError('真人微明普通主击不支持原驱影Buff')
    driver=getattr(e,'_career_driver_parent',None)
    if driver is not None and driver.active is not None:
        active=driver.active
        completed=(root==WUJI and active['pending']is None and active['index']==len(active['window'].specs))
        if not completed:raise ValueError('真人首片不支持驱影阶段')


def _facts(e,context,powers,flow,generation,ordinal,distance,now,root=ROOT,skill=ROOT,phase=None):
    # 仅投影本切片需要的字段，候选context不能覆盖原技能身份或跳过被动效果。
    facts=dict(scope=context['scope'],powers=powers,now=now,root=root,phase=skill,
        flow=flow,generation=generation,ordinal=ordinal,accepted=True,
        event_id=f'player-main:{root}:{flow}:{generation}:{ordinal}',position=point(context['position']),
        target=context['target'],target_position=point(context['target_position']),
        target_powers=copy.deepcopy(context['target_powers']),target_is_player=True,
        target_count=1,target_player_count=1,player_target_count=1,target_is_enemy=True,
        attack_distance=distance,distance=distance,distance_cm=distance,
        damage_source='owner',damage_source_actor=e.actor,last_phase=True,private=False)
    if root==WEIMING and phase is not None:
        from native_career_manual_groups import phase_facts
        facts=phase_facts(e._career_cast_owner,e,phase,e.stage_row(root,skill),facts)
    if root==ROOT:
        facts.update(zhenwu_empowered_heguang=False,heguang_sequence_sha256=None)
        if phase is not None:
            from native_player_combat_heguang import phase_facts
            _,heguang=phase_facts(e,phase,facts);facts.update(heguang)
    if root==DAOSHENG:
        from native_player_combat_daosheng import PROGRESS,phase_facts
        dp=facts['target_powers'][3]
        facts.update(target_dingli_broken=bool(dp[1]>0 and dp[0]==0),target_control_immune=False,
            target_is_elite=False,player_daosheng_wuqu_receiver=True)
        facts[PROGRESS]=copy.deepcopy(e._career_cast_owner.store.state.shenbing)
        if phase is not None:facts.update(phase_facts(e,phase,facts)[1])
    if root==WUJI:
        from native_player_combat_wuji import FLAG,phase_facts
        proof=context[FLAG]if phase is None else phase_facts(e,phase,context)[1]['player_wuji_admission']
        facts.update(player_wuji_admission=copy.deepcopy(proof),player_wuji_qualified=True,
            target_airborne=proof['reason']=='knockup',wuji_hit_gain_owner=True,legacy_yin_gain_applied=False)
        from native_career_drinking_owner import context_owners
        facts=context_owners(e.profile,root,facts)
        if phase is not None:facts.update(phase_facts(e,phase,context)[1])
        if phase is not None:
            from native_player_combat_wuji_area import source_facts
            facts=source_facts(e,phase,facts)
    return facts


def _allowed(batch,*,cast=False,root=ROOT,facts=None,preview=False):
    changes=batch.power_changes();chongying=cast and root in(ROOT,WEIMING,DAOSHENG) and 10 in changes
    consumed=(dict(kind='status',feature='chongying.consume',active=False,status='chongying',source_root=root),
        dict(kind='delegate_mechanic',feature='chongying.delegate',
             owner='native_zhenwu_window/native_zhenwu_shadow/native_entry owned phases',
             root=root,mode='empowered',new_child_permission=False,source_root=root))
    if root==ROOT:
        consumed+= (dict(kind='sequence_request',feature='chongying.heguang_waves',hits=3,per_hit_multiplier=1,
            policy='LOCAL three original18108001 sword-energy phases;retain existing0.8s Entry interval;not recovered official count',
            source_root=ROOT),)
    if root==DAOSHENG:
        consumed+=(dict(kind='selection_range_add',feature='chongying.daosheng_range',distance_cm=500,
            source_root=DAOSHENG),)
    if chongying:
        before={i:(cur,mx)for i,cur,mx in batch.before_powers}
        if changes[10]!=(before[10][0]-3,before[10][1])or any(batch.actions.count(a)!=1 for a in consumed):
            raise ValueError('真人冲盈施放必须精确消费三阳及原强化动作')
    allowed={10}if root==DRIVER else{3,9,10}if chongying else{3,9}
    if set(changes)-allowed:raise ValueError('真人主击源方出现未接入的资源变化')
    for action in batch.actions:
        kind=action['kind'];feature=action.get('feature')
        if preview and root==WUJI and action==dict(kind='delegate_mechanic',feature='wuji.qisha',
            owner='existing real eligible-area damage owner',mode='area',new_child_permission=False,source_root=WUJI):continue
        if chongying and action in consumed:continue
        if kind=='delegate_mechanic'and(cast and feature=='base.root:'+str(root)
           or root==WEIMING and feature=='weiming.base_combo'):continue
        if root==DRIVER and facts is not None and facts.get('driver_parent_root')==DAOSHENG:
            if action==dict(kind='delegate_mechanic',feature='driver.coefficients',
                owner='existing authorized original leaf/damage quote',extra_synthetic_hit=False,source_root=DRIVER):continue
            if action==dict(kind='status',feature='daosheng.qisha',target=facts['target'],
                status='wuji_eligible',seconds=5.,source_root=DRIVER):continue
        if root==WEIMING and kind=='stat_lease'and feature=='longzhu.hit_rate':continue
        if root==WUJI and cast and facts is not None:
            if action==dict(kind='movement',feature='wuji.approach',mode='rush_to_target',target=facts['target'],
                maximum_range_cm=1000,stop_distance_cm=0,source_root=WUJI):continue
            if action==dict(kind='resource_owner_claim',pools=[9],suppress_duplicate_cost_extra=True,source_root=WUJI):continue
        if root==DAOSHENG:
            if action==dict(kind='delegate_mechanic',feature='daosheng.drinking',
                owner='existing original20percent HP/100percent extra/critical admission owner',
                do_not_duplicate_drinking=True,source_root=DAOSHENG):continue
            if cast and facts is not None and action==dict(kind='movement',feature='daosheng.approach',
                mode='rush_to_target',target=facts['target'],maximum_range_cm=2500 if chongying else 2000,
                stop_distance_cm=200,source_root=DAOSHENG):continue
            if not cast and facts is not None:
                if action==dict(kind='debuff',feature='daosheng.wuqu',target=facts['target'],
                    effect='cannot_block',seconds=3,source_root=DAOSHENG):continue
                if action==dict(kind='clear_control',feature='daosheng.pojun',target=facts['scope'][0],
                    states=['dingli_broken'],source_root=DAOSHENG):continue
                if type(facts.get('target_control_immune'))is bool and action==dict(
                    kind='control_resisted'if facts['target_control_immune']else'control',
                    feature='chongying.daosheng_suppress'if facts.get('zhenwu_empowered_daosheng')is True else'daosheng.suppress',
                    target=facts['target'],control='suppression',seconds=2.,owner_must_revalidate=True,
                    source_root=DAOSHENG):continue
        if(root==ROOT and not cast and facts is not None and facts.get('zhenwu_empowered_heguang')is True
           and facts.get('ordinal')==3 and facts.get('last_phase')is True
           and type(facts.get('target_control_immune'))is bool
           and action==dict(kind='control_resisted'if facts['target_control_immune']else'control',
               feature='chongying.heguang_last',target=facts['target'],control='knockup',seconds=2.,
               owner_must_revalidate=True,source_root=ROOT)):continue
        raise ValueError('真人主击源方出现额外伤害、吸血、反伤或其他未接入动作')


def rebase_target(source_facts,target_snapshot):
    """仅以已封印受方副本更新目标事实；连接与关系时效由调用方owner校验。"""
    from fashion_youyu_effects import Snapshot,_SEAL as snapshot_seal,_snapshot_hash
    s=target_snapshot
    if type(s)is not Snapshot or s.seal is not snapshot_seal or s.signature!=_snapshot_hash(s):
        raise ValueError('真人重新报价需要已封印目标Snapshot')
    context=s.context;scope=tuple(context['scope']);position=point(context['position'])
    if (source_facts['target']!=s.lease.actor or scope[0]!=s.lease.actor
        or (source_facts['scope'][1],source_facts['scope'][3])!=(scope[1],scope[3])
        or point(source_facts['position'])[3]!=position[3]):
        raise ValueError('真人重新报价目标身份、场景或物理层改变')
    facts=copy.deepcopy(source_facts);powers=copy.deepcopy(context['powers'])
    hp=tuple(powers[0]);dp=tuple(powers[3]);broken=dp[0]==0 if dp[1]>0 else None
    distance=math.dist(facts['position'][:3],position[:3])
    facts.update(target_position=position,target_powers=powers,target_hp=hp,target_hp_before=hp,
        target_broken=broken,target_dingli_broken=broken,target_alive=hp[0]>0,
        target_state=copy.deepcopy(s.state),target_native_status=copy.deepcopy(context['native_status']),
        target_generation=s.entry_id,target_scope=scope,distance=distance,distance_cm=distance,
        target_distance=distance,attack_distance=distance)
    if source_facts['root']==DRIVER:facts['target_wire_position']=tuple(context['wire_position'])
    return facts


def quote_source(profile,before_state,facts):
    """冻结源状态上重算本次目标条件；不读取源Entry、不消费资源或RNG。"""
    root=facts['root'];skill=facts['phase'];check_skill(root,skill)
    if profile['id']!=0:
        raise ValueError('真人源方重新报价只支持原普通主击主击')
    builder=Builder(profile,before_state,facts);builder.add('before_damage')
    batch=builder.finish();_allowed(batch,root=root,facts=facts)
    modifiers=batch.modifiers
    if root==DRIVER and facts['driver_parent_root']==DAOSHENG:
        modifiers['damage_multiplier']=modifiers.get('damage_multiplier',1)*.5
    return bind_math(modifiers,actor=facts['scope'][0],target=facts['target'],root=root,skill=skill,
        scope=facts['scope'],flow=facts['flow'],generation=facts['generation'],
        phase='LOCAL-driver:'+str(facts['ordinal'])if root==DRIVER else'default:'+str(facts['ordinal']if root in(ROOT,WUJI)else 1))


def _validate_target_facts(source,facts):
    original=source.facts
    if ({k:v for k,v in facts.items()if k not in _TARGET_FACTS}
        !={k:v for k,v in original.items()if k not in _TARGET_FACTS}):
        raise ValueError('真人重新报价不能替换源方资源、技能或事件事实')
    position=point(facts['target_position']);distance=math.dist(facts['position'][:3],position[:3])
    selection=source.row['selection']
    if(position[3]!=facts['position'][3]
       or not selection['distanceMin']<=distance<=selection['distanceMax']
       or any(facts[key]!=distance for key in('distance','distance_cm','attack_distance'))):
        raise ValueError('真人重新报价目标超出原范围或物理层')
    if 'target_scope'in facts:
        scope=facts['target_scope']
        if(scope[0],scope[1],scope[3])!=(facts['target'],facts['scope'][1],facts['scope'][3]):
            raise ValueError('真人重新报价目标地图或实例改变')
    if 'target_distance'in facts and facts['target_distance']!=distance:
        raise ValueError('真人重新报价目标距离事实不符')


def preflight_source(owner,entry,context):
    """扣费前调用；只检查源方组合，不选择或授权真人目标。"""
    root=context.get('root',ROOT);skill=LEAVES[root][0]
    scope,powers,row,distance=_live(owner,entry,context,root=root,skill=skill)
    state=entry.fresh_state(scope);now=entry.clock()
    flow=context['flow'];generation=entry.generation+1
    _plain(entry,state,flow,generation,now,root)
    ordinal=2 if root==WUJI else 1
    facts=_facts(entry,context,powers,flow,generation,ordinal,distance,now,root,skill)
    preview=Builder(entry.profile,state,facts);preview.add('cast');_allowed(preview.finish(),cast=True,root=root,facts=facts,preview=True)
    preview=Builder(entry.profile,state,facts);preview.add('before_damage');_allowed(preview.finish(),root=root,facts=facts,preview=True)
    # 纯试算覆盖命中分支，绝不安装once或把它当实际命中。
    preview.add('hit',hit=True,damage=1,killed=False,actual_hit_count=1,critical=False,blocked=False)
    _allowed(preview.finish(),root=root,facts=facts,preview=True)
    from native_entry_event_bridge import has_events
    if has_events(entry,root,skill):
        from native_skill_event_modifiers import prepare,require_complete
        event=prepare(entry,root,skill,state,facts,flow=flow,generation=generation,phase='default:'+str(ordinal))
        require_complete(event)
    return dict(root=root,leaf=skill,maximum_range=row['selection']['distanceMax'],policy=POLICY)


@dataclass(frozen=True)
class Source:
    seal:object;owner:object;entry:object;phase:object;cast:object;store:object
    scope:tuple;before_state:dict;before_powers:dict;profile: str;serial:int;generation:int
    facts:dict;row:dict;caster:object;career_modifiers:object;event_modifiers:object
    phase_identity:tuple;cast_identity:tuple;signature:str
    def __deepcopy__(self,memo):return self


def _phase_identity(p):
    return tuple(p.get(k)for k in('root','skill','flow','generation','kind','ordinal','last','valid','expires'))


def _cast_identity(c):
    return (c['serial'],c['charged'],c.get('entry_controller'),c.get('entry_generation'),
        _sha(c.get('entry_scope')),_sha(c['request']))


def _signature(s):
    return _sha((id(s.owner),id(s.entry),id(s.phase),id(s.cast),id(s.store),s.scope,
        s.before_state,s.before_powers,s.profile,s.serial,s.generation,s.facts,s.row,
        s.caster,s.career_modifiers,s.event_modifiers,s.phase_identity,s.cast_identity))


def _issued(owner,e,phase,context,*,stage='prepare'):
    root=phase.get('root');skill=phase.get('skill')
    if (not any(p is phase for p in e.issued.values())or phase.get('valid')is not True
        or phase.get('done')or phase.get('kind')!='default'or root not in LEAVES
        or skill not in LEAVES[root] or root!=ROOT and(phase.get('ordinal')!=(2 if root==WUJI else 1)or phase.get('last')is not True)
        or phase.get('generation')!=e.generation or(stage=='prepare'and e.clock()>phase['expires'])
        or e.scope!=context['scope']):
        raise ValueError('真人主击需要当前Entry签发的唯一DEFAULT主击')
    cast=owner.casts.get((root,phase['flow']))
    if (cast is None or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
        or cast.get('entry_generation')!=e.generation or cast.get('hit')):
        raise ValueError('真人主击需要当前已付款且未结算的cast')
    from world_mob_combat import request_target
    locked=cast['entry_scope']
    if (request_target(cast['request'])!=context['target']or locked['boss']!=context['target']
        or (locked['actor'],locked['map_id'],locked['scene'],locked['instance'])!=context['scope']):
        raise ValueError('真人主击原选中目标或cast场景改变')
    if root==WEIMING:
        from native_career_sequence import resolve_phase_row
        from native_career_manual_groups import phase_facts
        row=resolve_phase_row(e,phase,context)
        phase_facts(owner,e,phase,row,context)
    if root==ROOT:
        from native_player_combat_heguang import phase_facts
        phase_facts(e,phase,context)
        if phase['ordinal']!=cast.get('player_heguang_completed',0)+1:
            raise ValueError('真人和光必须依原ACK顺序逐道提交')
    if root==WUJI:
        from native_player_combat_wuji import phase_facts
        phase_facts(e,phase,context)
        if cast.get('player_wuji_lead')is not True:raise ValueError('无迹必须先完成原追空起手')
    return cast


def prepare_source(owner,entry,phase,context):
    cast=_issued(owner,entry,phase,context);root=phase['root'];skill=phase['skill']
    scope,powers,row,distance=_live(owner,entry,context,root=root,skill=skill,phase=phase)
    state=entry.fresh_state(scope);now=entry.clock()
    _plain(entry,state,phase['flow'],phase['generation'],now,root)
    facts=_facts(entry,context,powers,phase['flow'],phase['generation'],phase['ordinal'],distance,now,root,skill,phase)
    modifiers=quote_source(entry.profile,state,facts)
    caster=player_from_profile(entry.profile,entry.actor,hp=powers[0],dingli=powers[3],position=facts['position'])
    caster=entry.modify_combatant(caster,context=facts);caster,leaves,_=source_caster(entry,caster,row)
    if leaves!=(skill,):raise ValueError('真人主击源方leaf投影改变')
    from native_entry_event_bridge import has_events
    from native_skill_event_modifiers import prepare,require_complete,validate_binding
    event=phase.get('event_modifiers')
    if event is None and has_events(entry,root,skill):
        event=prepare(entry,root,skill,state,facts,flow=phase['flow'],generation=phase['generation'],phase='default:'+str(phase['ordinal']if root in(ROOT,WUJI)else 1))
    if event is not None:
        require_complete(event)
        validate_binding(event,actor=entry.actor,target=context['target'],root=root,skill=skill,scope=scope,
            flow=phase['flow'],generation=phase['generation'],phase='default:'+str(phase['ordinal']if root in(ROOT,WUJI)else 1))
    s=Source(_SEAL,owner,entry,phase,cast,owner.store.state,scope,copy.deepcopy(entry.state),powers,
        _sha(entry.profile),entry.serial,entry.generation,facts,copy.deepcopy(row),caster,modifiers,event,
        _phase_identity(phase),_cast_identity(cast),'')
    return replace(s,signature=_signature(s))


def validate_source(source,*,stage='prepare'):
    from native_player_combat_driver import DriverSource,validate as validate_driver
    if type(source)is DriverSource:return validate_driver(source,stage=stage)
    if type(source)is not Source or source.seal is not _SEAL or source.signature!=_signature(source):
        raise ValueError('真人主击源方提案签名改变')
    s=source;e=s.entry;owner=s.owner
    root=s.facts['root'];skill=s.facts['phase']
    if root==DAOSHENG:
        from native_player_combat_daosheng import PROGRESS
        if owner.store.state.shenbing!=s.facts[PROGRESS]:raise ValueError('道生源方真实神兵进度改变')
    _,_,row,_=_live(owner,e,s.facts,stage=stage,root=root,skill=skill,phase=s.phase)
    if (_issued(owner,e,s.phase,s.facts,stage=stage)is not s.cast or owner.store.state is not s.store
        or e.state!=s.before_state or e.serial!=s.serial or e.generation!=s.generation
        or _sha(e.profile)!=s.profile or _phase_identity(s.phase)!=s.phase_identity
        or _cast_identity(s.cast)!=s.cast_identity or row!=s.row):
        raise ValueError('真人主击源方状态在提交前改变')
    _plain(e,e.state,s.phase['flow'],s.generation,e.clock(),root)
    return True


@dataclass(frozen=True)
class SourceResult:
    seal:object;source:Source;batch:object;state:dict;changes:dict;hit:bool;facts:dict;signature:str
    def __deepcopy__(self,memo):return self


def _result_signature(r):return _sha((r.source.signature,r.batch,r.state,r.changes,r.hit,r.facts))


def finish_source(source,plan,*,stage='settle',target_facts=None):
    """受方已验证的结算plan进入；返回的changes仍须上层成功ACK后安装。"""
    validate_source(source,stage=stage);s=source;root=s.facts['root'];skill=s.facts['phase']
    facts=copy.deepcopy(s.facts if target_facts is None else target_facts)
    _validate_target_facts(s,facts)
    if (plan['caster']!=s.entry.actor or plan['target']!=s.facts['target']or plan['skill_id']!=skill
        or plan.get('resolved_spell')not in(None,skill)or len(plan['hits'])!=1
        or plan['hits'][0]['skill_id']!=skill or type(plan['hits'][0]['hit'])is not bool
        or tuple(plan['expected_hp'])!=tuple(facts['target_powers'][0])
        or tuple(plan['expected_dingli'])!=tuple(facts['target_powers'][3])):
        raise ValueError('真人主击源方命中结果身份或单leaf不符')
    hit=plan['hits'][0]['hit']
    if not hit and(plan['damage']or plan['dingli_damage']):raise ValueError('未命中不能携带伤害')
    builder=Builder(s.entry.profile,s.before_state,facts);builder.add('before_damage')
    if root==WEIMING:
        from native_career_manual_groups import completion
        completion(s.entry,s.phase,builder.state,facts,plan)
    if hit:
        extra={}
        if root==DAOSHENG:
            from native_player_combat_daosheng import hit_facts
            extra=hit_facts(source,plan)
        if root==DRIVER and facts['driver_parent_root']==DAOSHENG:
            extra['now']=plan['quoted_at']
        builder.add('hit',hit=True,damage=plan['damage'],killed=plan['killed'],actual_hit_count=1,
            critical=plan['hits'][0]['critical'],blocked=plan['hits'][0]['blocked'],
            target_new_hp=tuple(plan['new_hp']),target_new_dingli=tuple(plan['new_dingli']),**extra)
    batch=builder.finish();_allowed(batch,root=root,facts=facts)
    result=SourceResult(_SEAL,s,batch,copy.deepcopy(builder.state),batch.power_changes(),hit,facts,'')
    return replace(result,signature=_result_signature(result))


def validate_result(result,*,stage='settle'):
    if type(result)is not SourceResult or result.seal is not _SEAL or result.signature!=_result_signature(result):
        raise ValueError('真人主击源方结果签名改变')
    validate_source(result.source,stage=stage)
    _validate_target_facts(result.source,result.facts)
    result.batch.validate(result.source.entry.profile,result.source.before_state,result.facts)
    _allowed(result.batch,root=result.source.facts['root'],facts=result.facts)
    return True
