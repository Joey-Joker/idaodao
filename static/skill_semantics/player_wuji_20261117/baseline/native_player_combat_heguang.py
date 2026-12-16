"""冲盈和光三道的已付款来源；目标端只消费原 Request 的签名副本。"""
import hashlib,pickle
from native_player_combat_skills import HEGUANG

FLAG='_career_zhenwu_heguang_empowered'
POLICY='LOCAL three original Heguang waves;0.8s original Entry gap;final Dingli2x;control2s'


def phase_facts(e,phase,context):
    from native_career_sequence import resolve_phase_row
    row=resolve_phase_row(e,phase,context)
    source=phase.get('career_sequence')
    empowered=bool(source is not None and source.sequence.plan.get(FLAG)is True)
    count=3 if empowered else 1
    ordinal=phase['ordinal']
    if(type(ordinal)is not int or not 1<=ordinal<=count or phase['last']is not(ordinal==count)
       or phase['root']!=HEGUANG or phase['skill']!=HEGUANG):
        raise ValueError('真人和光段号、末段或原技能身份改变')
    if empowered:
        stages=source.sequence.plan['stages']
        if(len(stages)!=3 or any(s['skill']!=HEGUANG or s.get('career_damage_multiplier')!=1 for s in stages)):
            raise ValueError('冲盈和光须沿原已付款三道计划')
    facts=dict(last_phase=ordinal==count,zhenwu_empowered_heguang=empowered,
               heguang_sequence_sha256=source.sequence.payload_sha256 if empowered else None)
    return row,facts


def bind_request(relation,request):
    """仅供 refresh_target 在原 _reservation 验证后签发冻结阶段身份。"""
    if relation.root!=HEGUANG:return None
    facts=request.payload['source']['facts']
    empowered=facts.get('zhenwu_empowered_heguang')
    ordinal=facts['ordinal'];count=3 if empowered else 1
    if(type(empowered)is not bool or type(ordinal)is not int or not 1<=ordinal<=count
       or facts['last_phase']is not(ordinal==count) or facts['root']!=HEGUANG or facts['phase']!=HEGUANG
       or facts['flow']!=relation.flow or facts['generation']!=relation.source_snapshot.generation
       or facts['scope']!=tuple(relation.source_snapshot.context['scope'])
       or facts['target']!=relation.target.actor
       or request.key!=f'player:{HEGUANG}:{relation.flow}:{facts["generation"]}:{ordinal}'):
        raise ValueError('真人和光Request与已签发段身份不符')
    marker=facts.get('heguang_sequence_sha256')
    if empowered and(type(marker)is not str or len(marker)!=64):
        raise ValueError('冲盈和光Request缺少原付款三道封印')
    return(ordinal,facts['last_phase'],empowered,marker,
           hashlib.sha256(pickle.dumps(facts,protocol=5)).hexdigest())


def request_facts(relation,source_facts):
    if relation.root==18102001:
        from native_player_combat_driver import request_facts as driver_facts
        return driver_facts(relation,source_facts)
    if relation.root==18105001:
        from native_player_combat_daosheng import request_facts as daosheng_facts
        return daosheng_facts(relation,source_facts)
    if relation.root!=HEGUANG:return
    if relation.heguang is None:
        if source_facts is not None:raise ValueError('真人和光事实须有原已付款Request')
        return
    if relation.heguang[4]!=hashlib.sha256(pickle.dumps(source_facts,protocol=5)).hexdigest():
        raise ValueError('真人和光来袭事实与原Request不符')
    return source_facts


def phase_identity(relation):
    return 'default:'+str(relation.heguang[0]if relation.heguang is not None else 1)


def incoming_facts(relation):
    from native_player_combat_skills import attack_facts
    facts=attack_facts(relation.root)
    if relation.root==18102001 and relation.driver is not None and relation.driver['parent']==18105001:
        facts.update(attack_has_control=True,incoming_control_ordinary=True)
    if relation.root!=HEGUANG:return facts
    source=relation.heguang
    controlled=bool(source is not None and source[2]and source[1])
    facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    return facts
