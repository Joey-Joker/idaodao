"""已获双方切磋授权的普通单主击报价；双方均保留真实player身份。

源owner已签发phase与付款，受方owner已投影本次pre_quote防护。
这里只密封该次计算器输入，不授予技能、不修改Entry或持久化资源。
伤害与概率沿现有明确标注的LOCAL离线数值规则。
"""
from dataclasses import dataclass,replace
import hashlib,pickle,copy
from native_dungeon_damage import Combatant,POLICY,node_from_profile,quote_attack,_resolve

from native_player_combat_skills import HEGUANG as ROOT,DAFA,WEIMING,DRIVER,DAOSHENG,WUJI,POJUN,SHANGSHAN,SHANGSHAN_COUNTER,GUIXUAN,CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_RUSH,CONGLONG_TAOTIE,CONGLONG_HUALONG,CONGLONG_BAXIA,XUEYI_WEIMAN,SHENWEI_DRAGON,SHENWEI_ARROW,LEAVES,check as check_skill
from native_player_combat_skills import TAIBAI_TIANFENG,TANGMEN_XINGYU,TAIBAI_XP,TAIBAI_FEIYAN,TAIBAI_CANGLONG,TAIBAI_YUNTAI,TAIBAI_YULUO,TAIBAI_HUIFENG,TAIBAI_FENGLEI,YIHUA_WUYUN
from native_player_combat_skills import CHANGSHENG_BLOOD,CHANGSHENG_HIGH
from native_player_combat_skills import CHANGSHENG_GUARD
from native_player_combat_skills import WUDU_BASIC,WUDU_SOUL_ROOTS,WUDU_BLACK,WUDU_BAOHUN,WUDU_FEIQUE
_SEAL=object()


def _sha(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


def _hualong_request_facts(relation,skill):
    request=relation.service._reservation(relation).request
    facts=request.payload['source']['facts']
    count=facts['target_player_count']
    if (request.payload['source_snapshot']!=relation.source_snapshot.signature
        or facts['root']!=CONGLONG_HUALONG or facts['phase']!=skill
        or facts['flow']!=relation.flow or facts['generation']!=relation.source_snapshot.generation
        or facts['scope']!=tuple(relation.source_snapshot.context['scope'])
        or facts['target']!=relation.target.actor or type(facts['ordinal'])is not int
        or not 2<=facts['ordinal']<=9 or type(facts['last_phase'])is not bool
        or facts['last_phase']!=(facts['ordinal']==9)
        or facts['hualong_stage'] not in('contact','apply') or type(count)is not int or count<1
        or type(facts['target_count'])is not int or facts['target_count']!=count
        or type(facts['player_target_count'])is not int or facts['player_target_count']!=count):
        raise ValueError('化龙真人伤害目录与人数必须绑定当前已签名阶段请求')
    return facts


@dataclass(frozen=True)
class CombatPermit:
    seal:object;relation:object;lease:object;skill:int
    caster:object;target:object;event:object;career:object;incoming:object;signature:str;drinking:object=None
    mowu_sources:tuple=();catalog_data:object=None


def _signature(p):
    return _sha((id(p.relation),id(p.lease),p.relation.token,p.relation.source_snapshot.signature,
        p.relation.target_snapshot.signature,p.skill,p.caster,p.target,p.event,p.career,p.incoming,p.drinking,
        p.mowu_sources,p.catalog_data))


def _actors(relation,lease,skill,caster,target,drinking=None):
    from native_player_combat_relation import Relation,Relations
    if type(relation)is not Relation or type(relation.service)is not Relations:
        raise ValueError('真人主击需要真实切磋关系凭据')
    relation.service.validate(relation,lease)
    check_skill(relation.root,skill,counter=relation.counter is not None)
    if lease is not relation.target:
        raise ValueError('真人主击只能由原普通主击指定受方owner报价')
    if(type(caster)is not Combatant or type(target)is not Combatant
       or caster.kind!='player'or target.kind!='player'
       or caster.actor_id!=relation.source.actor or target.actor_id!=relation.target.actor):
        raise ValueError('真人主击双方必须保留关系指定的真实player身份')
    for actor,snapshot in((caster,relation.source_snapshot),(target,relation.target_snapshot)):
        context=snapshot.context;powers=context['powers']
        position=(relation.driver['origin']if relation.root==DRIVER and actor is caster else context['position'])
        if relation.root==DRIVER and actor is target and 'heguang_contact' in relation.driver:
            position=relation.driver['heguang_contact_position']
        if relation.zhenwu_area is not None and actor is caster:position=relation.zhenwu_area[1]
        if relation.weiming_shadow is not None and actor is caster:position=relation.weiming_shadow[3]
        if relation.root==SHANGSHAN and relation.counter is None and actor is caster:
            from native_player_combat_shangshan_pursuit import origin
            position=origin(relation)
        if((actor.hp,actor.max_hp)!=tuple(powers[0])
           or(actor.dingli,actor.max_dingli)!=tuple(powers[3])
           or tuple(actor.position)!=tuple(position)or actor.level!=snapshot.profile['level']):
            raise ValueError('真人主击当前HP、定力、位置或等级与关系快照不符')
    if relation.root==DRIVER:
        if(relation.driver is None or relation.driver['skill']!=skill or relation.driver['parent']not in(WEIMING,DAOSHENG,ROOT,DAFA)
           or relation.driver['body_position']!=tuple(relation.source_snapshot.context['position'])
           or caster.attack_source_actor!=0):raise ValueError('真人驱影须使用已签发的原影子来源')
    elif relation.root==POJUN and relation.zhenwu_area is not None and relation.zhenwu_area[0]==0:
        if caster.attack_source_actor!=0:raise ValueError('破军阵伤须使用已提交阵法的影子来源')
    elif relation.weiming_shadow is not None:
        if (relation.root!=WEIMING or relation.weiming_shadow[1]!=skill
            or caster.attack_source_actor!=relation.weiming_shadow[2]):
            raise ValueError('真人微明影击必须来自已签发的原傀儡槽')
    elif caster.attack_source_actor not in(None,caster.actor_id):
        raise ValueError('真人主击首片不允许驱影或其他代理伤害源')
    root=relation.root
    if relation.wanxiang_counter is not None:
        from native_player_combat_wanxiang_counter import request_facts,expected_catalog
        from native_player_combat_wanxiang_pojun import LEAF
        request=relation.service._reservation(relation).request
        request_facts(relation,request.payload['source']['facts'])
        expected=expected_catalog(relation.source_snapshot.profile,caster.actor_id,
            relation.service.registry.clock,relation.wanxiang_counter['radius'],relation.wanxiang_counter['leaf'])
        if (skill!=relation.wanxiang_counter['leaf'] or root not in caster.learned_skills or skill not in caster.learned_skills
            or caster.skill_catalog!=expected
            or tuple(row['skill_id']for row in _resolve(skill,expected,skill,False)[0])!=(skill,)):
            raise ValueError('万象反击须使用已付款守势的原首普攻唯一数值叶')
        return
    if relation.counter is not None:
        from native_career_counter_owner import _catalog
        from native_player_combat_weiming import reader
        entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        catalog,leaf,_=_catalog(entry,root)
        if (root not in caster.learned_skills or caster.skill_catalog!=catalog
            or tuple(row['skill_id'] for row in _resolve(root,catalog,leaf,False)[0])!=(leaf,)):
            raise ValueError('上善反击缺少原同系唯一数值子段')
        return
    branches=(None,root)
    if root in(DAFA,TAIBAI_TIANFENG,TAIBAI_YUNTAI,WUJI,TANGMEN_XINGYU,YIHUA_WUYUN,SHENWEI_DRAGON,WUDU_BASIC):branches+=LEAVES[root][:1]
    if(root not in caster.learned_skills or caster.branches.get(root)not in branches
       or caster.skill_catalog is None):raise ValueError('真人主击缺少原普通主击单leaf来源')
    from native_zhenwu_shouzhong_swords import LEAVES as SWORD_LEAVES, entry_rows as sword_rows
    if root==DAFA and skill in SWORD_LEAVES:
        from native_dungeon_damage import _raw_node
        if relation.zhenwu_area is None:raise ValueError('道法天地·破军须使用已签发的剑气范围')
        expected=_raw_node(sword_rows(relation.source_snapshot.profile)[skill])
    elif root in (WUDU_BASIC,WUDU_BLACK) or root==WUDU_BAOHUN and relation.zhenwu_area is not None:
        from native_player_combat_weiming import reader
        from native_career_phase_sources import _node,catalog
        entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        row=entry.stage_row(root,skill)
        if root==WUDU_BASIC:
            from native_player_combat_wudu import request_facts
            from native_wudu_fusion import pojun_shadow_row
            paid=request_facts(relation,relation.service._reservation(relation).request.payload['source']['facts'])
            if paid['wudu_pojun_shadow']!=17109010:raise ValueError('影刺须使用已付款的原替换招')
            row=pojun_shadow_row(row)
        elif root==WUDU_BAOHUN:
            from native_wudu_description_source import baohun_pojun_row,feique_pojun
            if feique_pojun(entry.profile):row=baohun_pojun_row(row)
        else:
            from native_wudu_description_source import project_row
            row=project_row(entry,root,row,{},None)
        expected=_node(entry,row)
        if expected['has_logic'] or expected['declared_subskills']:
            expected=catalog(entry,row)[0]['nodes'][str(skill)]
    elif root==19170201:
        from native_player_combat_weiming import reader
        from native_career_phase_sources import catalog
        entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        expected=catalog(entry,entry.stage_row(root,skill))[0]['nodes'][str(skill)]
    elif root==13110001:
        from native_player_combat_weiming import reader
        from native_career_phase_sources import catalog
        from native_gaibang_zuiyin import project_row
        entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        expected=catalog(entry,project_row(entry,entry.row(root)))[0]['nodes'][str(root)]
    elif root==WUDU_FEIQUE:
        from native_player_combat_zhenwu_area import request_facts
        from native_player_combat_weiming import reader
        from native_career_phase_sources import catalog
        req=relation.service._reservation(relation).request
        request_facts(relation,req.payload['source']['facts'])
        entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        expected=catalog(entry,entry.row(skill))[0]['nodes'][str(skill)]
    elif root==CONGLONG_BAXIA:
        from native_conglong_description_source import player_baxia_row
        from native_career_phase_sources import catalog
        entry,row=player_baxia_row(relation)
        expected=catalog(entry,row)[0]['nodes'][str(skill)]
    elif root==CONGLONG_TAOTIE:
        request=relation.service._reservation(relation).request
        facts=request.payload['source']['facts']
        if (request.payload['source_snapshot']!=relation.source_snapshot.signature
            or facts['root']!=root or facts['phase']!=skill or facts['flow']!=relation.flow
            or facts['generation']!=relation.source_snapshot.generation or facts['ordinal']!=1
            or type(facts['conglong_second_cast'])is not bool):
            raise ValueError('镇饕餮目录须绑定当前已签名阶段请求')
        from native_player_combat_weiming import reader
        from native_conglong_description_source import project_row
        entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        row=entry.stage_row(root,skill)
        if not facts['conglong_second_cast']:
            row=project_row(entry,root,row,facts)
        from native_career_phase_sources import catalog
        expected=catalog(entry,row)[0]['nodes'][str(skill)]
    elif root==CONGLONG_HUALONG:
        facts=_hualong_request_facts(relation,skill)
        from native_player_combat_conglong_hualong import expected_node
        expected=expected_node(relation.source_snapshot.profile,caster.actor_id,
            relation.service.registry.clock,skill,facts)
    elif root==SHENWEI_DRAGON:
        request=relation.service._reservation(relation).request
        facts=request.payload['source']['facts']
        if (request.payload['source_snapshot']!=relation.source_snapshot.signature
            or facts['root']!=root or facts['phase']!=skill or facts['flow']!=relation.flow
            or facts['generation']!=relation.source_snapshot.generation or facts['ordinal']!=1):
            raise ValueError('断龙枪目录须绑定当前已签名阶段请求')
        from native_player_combat_weiming import reader
        from native_career_phase_sources import catalog
        entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        row=entry.stage_row(root,skill)
        expected=catalog(entry,row)[0]['nodes'][str(skill)]
    elif root==YIHUA_WUYUN:
        from native_player_combat_yihua_wuyun import request_facts,expected_node
        facts=request_facts(relation,relation.service._reservation(relation).request.payload['source']['facts'])
        expected=expected_node(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock,skill,facts)
    elif root==TANGMEN_XINGYU:
        request=relation.service._reservation(relation).request
        facts=request.payload['source']['facts']
        from native_player_combat_skills import check_xingyu_segment
        check_xingyu_segment(skill,facts['input_segment'])
        if (request.payload['source_snapshot']!=relation.source_snapshot.signature
            or facts['root']!=root or facts['phase']!=skill or facts['flow']!=relation.flow
            or facts['generation']!=relation.source_snapshot.generation
            or facts['ordinal']!=facts['input_segment']):
            raise ValueError('星雨飞花伤害目录须绑定当前签名输入段')
        from native_player_combat_weiming import reader
        from native_career_phase_sources import catalog
        entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        expected=catalog(entry,entry.stage_row(root,skill))[0]['nodes'][str(skill)]
    elif root==CHANGSHENG_BLOOD:
        from native_player_combat_changsheng_blood import request_facts,expected_node
        request=relation.service._reservation(relation).request
        facts=request_facts(relation,request.payload['source']['facts'])
        expected=expected_node(relation.source_snapshot.profile,caster.actor_id,
            relation.service.registry.clock,facts)
    elif root==CHANGSHENG_HIGH:
        from native_player_combat_changsheng_high import request_facts,expected_node
        request=relation.service._reservation(relation).request
        facts=request_facts(relation,request.payload['source']['facts'])
        expected=expected_node(relation.source_snapshot.profile,caster.actor_id,
            relation.service.registry.clock,facts)
    elif root==CHANGSHENG_RIGHT:
        from native_player_combat_changsheng_right import request_facts,expected_node
        request=relation.service._reservation(relation).request
        facts=request_facts(relation,request.payload['source']['facts'])
        expected=expected_node(relation.source_snapshot.profile,caster.actor_id,
            relation.service.registry.clock,facts)
    elif root==CHANGSHENG_GUARD:
        request=relation.service._reservation(relation).request
        facts=request.payload['source']['facts']
        snapshot=relation.source_snapshot
        statuses=snapshot.state.get('career_semantics',{}).get('12',{}).get('statuses',{})
        paid=statuses.get(f'cast:{root}:{relation.flow}:{snapshot.generation}')
        if (request.payload['source_snapshot']!=snapshot.signature
            or facts['root']!=root or facts['phase']!=skill or facts['flow']!=relation.flow
            or skill!=root or snapshot.profile['id']!=12
            or facts['generation']!=snapshot.generation or facts['scope']!=tuple(snapshot.context['scope'])
            or facts['target']!=relation.target.actor or facts['ordinal']!=1
            or facts.get('changsheng_guard_counter')is not True
            or facts['effect_owners'].get('missing_damage')!='existing'
            or 'LOCAL' not in facts['fact_origins']['effect_owners.missing_damage']
            or paid is None or paid.get('branch')!='counter' or paid['source']!=root
            or not paid['accepted_at']<=facts['now']<paid['until']):
            raise ValueError('长生反击真人目录须绑定已付款反击记录与原栖梧系数行')
        from native_changsheng_current_source import counter_row
        from native_career_phase_sources import catalog
        from native_player_combat_weiming import reader
        entry=reader(snapshot.profile,caster.actor_id,relation.service.registry.clock)
        expected=catalog(entry,counter_row(entry))[0]['nodes'][str(skill)]
    elif root==XUEYI_WEIMAN:
        from native_player_combat_xueyi_area import expected_node
        request=relation.service._reservation(relation).request
        expected=expected_node(relation.source_snapshot.profile,caster.actor_id,
            relation.service.registry.clock,skill,request.payload['source']['facts'])
    elif root==TAIBAI_TIANFENG:
        from native_taibai_player_tianfeng import expected_node
        expected=expected_node(relation,skill)
    elif root==TAIBAI_FENGLEI:
        from native_taibai_player_fenglei import expected_node
        expected=expected_node(relation)
    elif root in (TAIBAI_XP,TAIBAI_FEIYAN,TAIBAI_CANGLONG,TAIBAI_YUNTAI,TAIBAI_YULUO,TAIBAI_HUIFENG):
        from native_player_combat_taibai_area import expected_node
        if relation.zhenwu_area is None:raise ValueError('太白破军真人主击须使用已签发范围')
        expected=expected_node(relation,skill)
    elif root==19104001:
        from native_player_combat_shendao_xiao import expected_node
        expected=expected_node(relation)
    elif root==19290001:
        from native_player_combat_shendao_zhuo import expected_node
        expected=expected_node(relation)
    else:
        expected=node_from_profile(relation.source_snapshot.profile,skill)
    actual=caster
    if root==GUIXUAN and 18112100 in relation.source_snapshot.profile.get('_knack_deco_groups',()):
        from native_career_phase_sources import catalog
        from native_player_combat_weiming import reader
        entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        expected=catalog(entry,entry.stage_row(root,skill))[0]['nodes'][str(skill)]
    if root==ROOT:
        from native_player_combat_heguang import CAST_HEIGHT_CM,EMPOWERED_IMPACT_HEIGHT_CM,EMPOWERED_IMPACT_RANGE_CM,damage_fields
        expected['selection']['heightMax']=CAST_HEIGHT_CM
        if relation.zhenwu_area is not None:
            from native_player_combat_heguang import request_facts,pojun_replacement_row
            from native_player_combat_weiming import reader
            from native_dungeon_damage import _raw_node
            facts=request_facts(relation,relation.service._reservation(relation).request.payload['source']['facts'])
            if facts['heguang_replacement']:
                entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
                expected=_raw_node(pojun_replacement_row(entry.stage_row(root,skill)))
        if relation.heguang is not None and relation.heguang[2]:
            expected['selection'].update(distanceMax=EMPOWERED_IMPACT_RANGE_CM,heightMax=EMPOWERED_IMPACT_HEIGHT_CM)
            expected['fields']=damage_fields(relation.heguang[0])
    if root==SHANGSHAN:
        from native_career_phase_sources import shangshan_pursuit_damage_row
        from native_dungeon_damage import _raw_node
        from native_player_combat_weiming import reader
        entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        expected=_raw_node(shangshan_pursuit_damage_row(entry.stage_row(root,skill)))
    if root==DAOSHENG:
        from native_player_combat_daosheng import validate_drinking
        validate_drinking(drinking,relation,relation.service.registry.clock())
        if caster!=drinking.caster:raise ValueError('道生计算器必须使用本次受限饮血投影')
        actual=drinking.original_caster
        from native_player_combat_daosheng import expected_node
        expected=expected_node(relation.source_snapshot.profile,dict(zhenwu_empowered_daosheng=drinking.empowered))
    elif root==WUJI:
        from native_player_combat_wuji import expected_node,validate_drinking
        validate_drinking(drinking,relation,relation.service.registry.clock())
        if caster!=drinking.caster:raise ValueError('无迹计算器必须使用本次受限饮血投影')
        actual=drinking.original_caster
        expected=expected_node(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
    elif drinking is not None:raise ValueError('饮血投影只能属于已接入的原道生或无迹')
    if root==POJUN:
        from native_player_combat_weiming import reader
        from native_zhenwu_fusion import pulse_node,second_row
        from native_career_phase_sources import catalog
        if relation.zhenwu_area is None:raise ValueError('破军阵伤缺少本次实际阵法脉冲')
        entry=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        if relation.zhenwu_area[0]==0:expected=pulse_node(entry,root)
        else:expected=catalog(entry,second_row(root,entry.row(root)))[0]['nodes'][str(skill)]
    elif root==DRIVER and relation.driver['parent']==DAFA:
        from native_player_combat_weiming import reader
        from native_career_driver_parent import dafa_spec
        original=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        expected=dafa_spec(original).catalog['nodes'][str(skill)]
    elif relation.weiming_shadow is not None:
        from native_player_combat_weiming_shadow import expected_node
        expected=expected_node(relation)
    elif root in(WEIMING,DRIVER):
        from native_player_combat_weiming import reader
        from native_dungeon_damage import _raw_node
        original=reader(relation.source_snapshot.profile,caster.actor_id,relation.service.registry.clock)
        parent=relation.driver['parent']if root==DRIVER else WEIMING
        row=copy.deepcopy(original.stage_row(parent,skill))
        if root==WEIMING and relation.request_token is not None:
            from native_player_combat_weiming import (EMPOWERED,WUJI_RANGE_AT,extend_wuji_range,
                project_empowered,wuji_range_active)
            facts=relation.service._reservation(relation).request.payload['source']['facts']
            if facts[EMPOWERED] is True:project_empowered(row)
            if WUJI_RANGE_AT in facts:
                snapshot=relation.source_snapshot
                if (facts[WUJI_RANGE_AT]>facts['now']
                    or not wuji_range_active(snapshot.profile,snapshot.state,facts[WUJI_RANGE_AT])):
                    raise ValueError('微明增距缺少付款时无迹武曲状态')
                extend_wuji_range(row)
        if root==DRIVER:
            if parent==WEIMING:row['selection']['distanceMax']=6000
            elif parent==ROOT:
                from native_player_combat_heguang import pojun_area_enabled,pojun_shadow_row
                if pojun_area_enabled(original.profile):row=pojun_shadow_row(row)
            elif parent==DAOSHENG and relation.driver['daosheng']['daosheng_empowered']:row['selection']['distanceMax']+=500
        projected=_raw_node(row)
        if projected['has_logic']:projected['functions']=expected['functions']
        expected=projected
    if root in WUDU_SOUL_ROOTS:
        request=relation.service._reservation(relation).request
        if 'wudu_soul_burst' in request.payload['source']['facts']:
            from native_player_combat_wudu_soul import expected_node
            expected=expected_node(relation)
    actual_node=copy.deepcopy(actual.skill_catalog['nodes'][str(skill)])
    if root==CONGLONG_TAOTIE and facts['conglong_second_cast'] is True:
        expected_range=expected['selection']['range']
        actual_range=actual_node['selection']['range']
        expected_max=expected['selection']['distanceMax']
        actual_max=actual_node['selection']['distanceMax']
        if (expected_range>0 and actual_range==expected_range
            and ((expected_max==0 and actual_max==expected_range)
                 or (actual_max==0 and expected_max==expected_range))):
            expected=copy.deepcopy(expected)
            expected['selection']['distanceMax']=expected_range
            actual_node['selection']['distanceMax']=expected_range
    if root==SHENWEI_ARROW:
        from native_shenwei_description_source import frontal_selection
        expected=dict(expected,selection=frontal_selection(relation.source_snapshot.profile,root,expected['selection']))
    if root==CHANGSHENG_RUSH:
        expected_range=expected['selection']['range']
        if (expected_range>0 and expected['selection']['distanceMax']==0
            and actual_node['selection']['distanceMax']==expected_range):
            expected=copy.deepcopy(expected)
            expected['selection']['distanceMax']=expected_range
    if actual_node!=expected:
        raise ValueError('真人主击原普通主击系数或技能行改变')
    leaves,_=_resolve(skill,caster.skill_catalog,skill,False)
    if tuple(leaf['skill_id']for leaf in leaves)!=(skill,):
        raise ValueError('真人主击仅允许原普通主击唯一主击leaf')


def _modifiers(relation,skill,event,career,incoming):
    from native_player_combat_heguang import phase_identity
    identity=dict(actor=relation.source.actor,target=relation.target.actor,root=relation.root,skill=skill,
        scope=tuple(relation.source_snapshot.context['scope']),flow=relation.flow,
        generation=relation.source_snapshot.generation,
        phase=relation.driver['phase']if relation.root==DRIVER else phase_identity(relation))
    hualong_facts=None
    if relation.wanxiang_counter is not None:
        from native_player_combat_wanxiang_counter import modifiers
        request=relation.service._reservation(relation).request
        expected=modifiers(relation.source_snapshot.profile,relation.source_snapshot.before,request.payload['source']['facts'])
        if career!=expected or event is not None:
            raise ValueError('万象真人反击须使用本次原格挡与接触人数的密封修正')
    if relation.root==CHANGSHENG_BURST:
        request=relation.service._reservation(relation).request
        facts=request.payload['source']['facts']
        if facts['root']!=relation.root or facts['phase']!=skill:
            raise ValueError('惊尘寰伤害阶段必须绑定当前已签名请求')
        identity.update(generation=facts['generation'],phase='default:'+str(facts['ordinal']))
    if relation.root==CHANGSHENG_RIGHT:
        request=relation.service._reservation(relation).request
        facts=request.payload['source']['facts']
        from native_player_combat_changsheng_right import request_facts
        request_facts(relation,facts)
        identity.update(generation=facts['generation'],phase='default:'+str(facts['ordinal']))
    if relation.root==CHANGSHENG_HIGH:
        from native_player_combat_changsheng_high import request_facts
        request=relation.service._reservation(relation).request
        facts=request_facts(relation,request.payload['source']['facts'])
        identity.update(generation=facts['generation'],phase='default:'+str(facts['ordinal']))
    if relation.root==CONGLONG_HUALONG:
        hualong_facts=_hualong_request_facts(relation,skill)
        identity.update(generation=hualong_facts['generation'],phase='default:'+str(hualong_facts['ordinal']))
    if relation.counter is not None:
        from native_player_combat_counter import PHASE
        identity.update(skill=SHANGSHAN_COUNTER,phase=PHASE)
        if career is None or event is not None or career.damage_factor!=(2. if relation.counter['origin']['armor'] else 1.):
            raise ValueError('金刚碎必须使用原来袭时的霸体证据')
    elif relation.root==POJUN:
        from native_zhenwu_fusion import pojun_second_multiplier,pulse_multiplier
        request=relation.service._reservation(relation).request
        facts=request.payload['source']['facts']
        field=relation.zhenwu_area[0]==0
        if field:identity['generation']=facts['generation']
        players=facts['target_player_count']
        factor=pulse_multiplier(POJUN,players) if field else pojun_second_multiplier(players)
        if career is None or event is not None or career.damage_factor!=factor or field and career.dingli_factor!=0:
            raise ValueError('破军伤害须使用本次原作用范围的人数修正')
    elif relation.root==CONGLONG_HUALONG:
        from native_player_combat_conglong_hualong import damage_factor
        if career is None or event is not None or career.damage_factor!=damage_factor(hualong_facts['target_player_count']):
            raise ValueError('化龙破军伤害须使用本刀实际命中的真人数量修正')
    elif relation.root==GUIXUAN and 18112300 in relation.source_snapshot.profile.get('_knack_deco_groups',()):
        from native_zhenwu_mechanics import guixuan_pojun_multiplier
        request=relation.service._reservation(relation).request
        players=request.payload['source']['facts']['target_player_count']
        if career is None or event is not None or career.damage_factor!=guixuan_pojun_multiplier(players):
            raise ValueError('归玄·破军须使用本段已确认的玩家命中人数')
    from native_zhenwu_shouzhong_swords import LEAVES as SWORD_LEAVES
    if relation.root==DAFA and skill in SWORD_LEAVES:
        from native_zhenwu_fusion import pojun_second_multiplier
        request=relation.service._reservation(relation).request
        players=request.payload['source']['facts']['target_player_count']
        factor=pojun_second_multiplier(players)
        if career is None or event is not None or career.damage_factor!=factor:
            raise ValueError('道法天地·破军须使用本次确实命中的玩家人数')
    if relation.root in (TAIBAI_XP,TAIBAI_FEIYAN,TAIBAI_TIANFENG,TAIBAI_CANGLONG,TAIBAI_YUNTAI,TAIBAI_YULUO,TAIBAI_HUIFENG):
        request=relation.service._reservation(relation).request
        facts=request.payload['source']['facts']
        if facts['root']!=relation.root or facts['phase']!=skill:
            raise ValueError('太白伤害必须绑定本次签名范围阶段')
        from native_player_combat_taibai_area import modifiers
        expected=modifiers(relation.source_snapshot.profile,relation.source_snapshot.state,facts)
        if career is None or event is not None or career!=expected:
            raise ValueError('太白伤害修正必须按签名阶段和命中人数重算')
        identity.update(generation=facts['generation'],phase='default:'+str(facts['physical_ordinal']) if relation.root in (TAIBAI_FEIYAN,TAIBAI_XP) else 'default:1')
    if career is not None:
        from native_career_damage_modifiers import validate_binding
        validate_binding(career,**identity)
    if event is not None:
        from native_skill_event_modifiers import validate_binding
        validate_binding(event,**identity)
    if incoming is not None:
        from native_career_damage_modifiers import IncomingModifiers
        if(type(incoming)is not IncomingModifiers
           or incoming.scope!=tuple(relation.target_snapshot.context['scope'])or incoming.flow!=relation.flow):
            raise ValueError('真人受击修正场景或流水号改变')


def validate_quote(permit,skill,caster,target,*,incoming,event_modifiers,career_modifiers,
                   incoming_modifiers,catalog_data,resolved_spell,aggregate_combo,friendly_actor):
    if type(permit)is not CombatPermit or permit.seal is not _SEAL or permit.signature!=_signature(permit):
        raise ValueError('真人伤害计算需要未篡改的密封凭据')
    resolved=SHANGSHAN_COUNTER if permit.relation.counter is not None else skill
    if(incoming is not True or aggregate_combo is not False or resolved_spell!=resolved
       or friendly_actor is not None or catalog_data!=permit.catalog_data
       or skill!=permit.skill or _sha((caster,target,event_modifiers,career_modifiers,incoming_modifiers))
       !=_sha((permit.caster,permit.target,permit.event,permit.career,permit.incoming))):
        raise ValueError('真人伤害计算输入或完整incoming模式改变')
    if catalog_data is not None:
        expected=_heguang_area_catalog(permit.relation,skill,caster,target)
        if catalog_data!=expected:
            raise ValueError('破军范围报价只允许扩展矩形角点的标量检验')
    _actors(permit.relation,permit.lease,skill,caster,target,permit.drinking)
    if permit.drinking is not None and career_modifiers!=permit.drinking.career:
        raise ValueError('道生饮血修正与当前投影不符')
    _modifiers(permit.relation,skill,event_modifiers,career_modifiers,incoming_modifiers)
    return True


def _heguang_area_catalog(relation,skill,caster,target):
    if relation.root==ROOT and relation.zhenwu_area is not None:
        from native_player_combat_zhenwu_area import check_target,request_facts
        facts=relation.service._reservation(relation).request.payload['source']['facts']
        check_target(request_facts(relation,facts),target.position)
    elif relation.root==DRIVER and relation.driver['parent']==ROOT and 'heguang_player_geometry' in relation.driver:
        from native_player_combat_heguang_driver_area import contains
        if not contains(relation.driver['heguang_player_geometry'],target.position):
            raise ValueError('破军范围报价目标已离开签名矩形')
    else:
        return None
    from native_player_combat_heguang import pojun_area_catalog,POJUN_AREA_BROAD_PHASE_CM,POJUN_SHADOW_MAX_CM
    return pojun_area_catalog(caster.skill_catalog,skill,
                             maximum=POJUN_SHADOW_MAX_CM if relation.root==DRIVER else POJUN_AREA_BROAD_PHASE_CM)


def quote(relation,lease,skill,caster,target,*,policy=POLICY,rng=None,now=None,
          event_modifiers=None,career_modifiers=None,incoming_modifiers=None,drinking=None):
    _actors(relation,lease,skill,caster,target,drinking)
    _modifiers(relation,skill,event_modifiers,career_modifiers,incoming_modifiers)
    from native_conglong_team_source import pvp_qisha_sources
    mowu_sources=pvp_qisha_sources(relation)
    resolved=SHANGSHAN_COUNTER if relation.counter is not None else skill
    catalog_data=_heguang_area_catalog(relation,skill,caster,target)
    p=CombatPermit(_SEAL,relation,lease,skill,caster,target,event_modifiers,career_modifiers,incoming_modifiers,'',
                   drinking,mowu_sources,catalog_data)
    p=replace(p,signature=_signature(p))
    plan=quote_attack(skill,caster,target,policy=policy,rng=rng,now=now,
        resolved_spell=resolved,aggregate_combo=False,incoming=True,player_combat=p,catalog_data=catalog_data,
        event_modifiers=event_modifiers,career_modifiers=career_modifiers,incoming_modifiers=incoming_modifiers)
    plan['notes'].append('LOCAL original-duel ordinary primary hit; real player stats and current HP/dingli')
    plan['conglong_mowu_sources']=mowu_sources
    return plan
