"""冲盈和光三道的已付款来源；目标端只消费原 Request 的签名副本。"""
from contextvars import ContextVar
import hashlib,pickle,struct
from native_player_combat_skills import HEGUANG,DAFA,DAOSHENG,GUIXUAN,POJUN,SHANGSHAN,WEIMING,XUEYI_WEIMAN,SHENWEI_ARROW,CHANGSHENG_RIGHT,WUDU_ATTACK_ROOTS

FLAG='_career_zhenwu_heguang_empowered'
CAST_HEIGHT_CM=1000  # Original 18108001 and 18111001 selection.
EMPOWERED_IMPACT_RANGE_CM=3000  # Original 181111xx, 181112xx and 181114xx selection.
EMPOWERED_IMPACT_HEIGHT_CM=4000
POLICY='LOCAL three Heguang waves at 0.8s and final Dingli2x; original 181112 strike-0 HitUp status durations'
ORIGINAL_ROOT=18111001
POJUN_REPLACEMENT=18108005
# SkillLogicalZW 18111001, SHA-256 8f886d168e41ec825ace6cc61124e4ed33cc2fd0b164cc3074da84047affd7c5.
ORIGINAL_GCD = ((0, 1500, 1.), (9, 1000, 1.), (44, 10000, 1.))
# 原 18108005，行 SHA256 29f8a83fb307cc057deb2e041ab9a6f565cabed1b6d7bbb61060b882633c5963。
POJUN_REPLACEMENT_GCD = ((0, 1000, 1.), (9, 500, 1.), (44, 10000, 1.))
NATIVE_BRANCH='zhenwu_native_heguang'
POJUN_AREA_SHAPE='LOCAL_Heguang_Pojun_forward_rectangle'
POJUN_AREA_KEY='heguang-area:'
POJUN_AREA_RANGE_CM=2000
POJUN_AREA_WIDTH_CM=600
POJUN_AREA_HEIGHT_CM=1000
# 原18108105：分身前方2200，原标量上限3000，高度4000。
POJUN_SHADOW_RANGE_CM=2200
POJUN_SHADOW_MAX_CM=3000
POJUN_SHADOW_HEIGHT_CM=4000
# Broad phase covers the rectangle's far corner; height stays a separate bound.
POJUN_AREA_BROAD_PHASE_CM=2300
# The tooltip gives monotonic hit-count scaling, without a numerical coefficient.
LOCAL_POJUN_DAMAGE_PER_EXTRA_TARGET=.10
POJUN_AREA_POLICY='LOCAL Heguang Pojun: original 18108005 forward rectangle interpreted with 2000cm reach, 600cm total width and 1000cm height'
WIRE_STAGES=(18111101,18111401,18111201)
# 181112 defender strike 0, HitUp decorator 1 and behavior 5002.
LAST_HITUP_MS=(1200,2430)
FIRST_SLOW_BUFF=180115
FIRST_SLOW_MS=2500
FIRST_SLOW_SPEED_WALK=-.60
FIRST_SLOW_SPEED_BACK=-.45
# SkillLogicalZW: 18111401 supplies the early damage fields for the existing
# offline wave count. The declared terminal 18111201 supplies the final fields.
DAMAGE_WORDS=tuple(struct.unpack('<5I',struct.pack('<iifff',8,flat,factor,param,0.))
    for flat,factor,param in ((7,.1125,.140625),(7,.1125,.140625),(12,.3375,.421875)))
DAMAGE_FIELDS=('m_eLifeDamageType','m_nLifeDamageValue','m_fLifeDamageFactor',
               'm_fLifeDamageParam','m_fGongLiDamageFactor')

# 原18108005的直接剑气数值；在已学习主技能上投影，保留同一付款所有者。
POJUN_DAMAGE_WORDS=struct.unpack('<5I',struct.pack('<iifff',8,92,.225,1.125,0.))

def pojun_replacement_row(row):
    from copy import deepcopy
    row=deepcopy(row)
    row['words'][24:29]=POJUN_DAMAGE_WORDS
    row['selection'].update(distanceMax=POJUN_AREA_RANGE_CM,heightMax=POJUN_AREA_HEIGHT_CM)
    row['behaviorID']=182110
    return row


def pojun_shadow_row(row):
    # SkillLogicalZW 18108105；e6ba524abc338e0c69d76668122f909bf655b79cb633050f91282dd235661985。
    row=pojun_replacement_row(row)
    row['selection'].update(distanceMax=POJUN_SHADOW_MAX_CM,heightMax=POJUN_SHADOW_HEIGHT_CM)
    row['behaviorID']=18108105
    return row


def damage_fields(ordinal):
    words=DAMAGE_WORDS[ordinal-1]
    return dict(zip(DAMAGE_FIELDS,struct.unpack('<iifff',struct.pack('<5I',*words)),strict=True))
_native_request=ContextVar('zhenwu_native_heguang_request',default=None)


def pojun_area_enabled(profile):
    from native_career_mechanic_state import selected_knack
    return (profile['id']==0 and profile.get('_description_semantics_enabled') is True
            and selected_knack(profile,18108300))


def pojun_area_phase(entry,phase):
    source=phase.get('career_sequence')
    return (phase['root']==HEGUANG and phase['kind']=='default' and source is not None
            and (not source.sequence.plan.get(FLAG) or source.sequence.plan.get('ack_spell')==POJUN_REPLACEMENT)
            and pojun_area_enabled(entry.profile))


def pojun_area_catalog(catalog, skill, *, maximum=POJUN_AREA_BROAD_PHASE_CM):
    nodes = catalog['nodes']
    key = str(skill)
    node = nodes[key]
    selection = dict(node['selection'], distanceMax=maximum)
    return dict(catalog, nodes={**nodes, key: dict(node, selection=selection)})


def pojun_area_multiplier(count):
    return 1+LOCAL_POJUN_DAMAGE_PER_EXTRA_TARGET*max(0,count-1)


def pojun_area_contains(geometry,origin,position):
    import math
    dx,dy,dz=(position[n]-origin[n] for n in range(3))
    direction=geometry['direction_radians']
    forward=dx*math.cos(direction)+dy*math.sin(direction)
    lateral=-dx*math.sin(direction)+dy*math.cos(direction)
    # 施法包朝向是单精度弧度，20米角点投影允许千分之一厘米的舍入差。
    tolerance=.001
    return (position[3]==origin[3] and -tolerance<=forward<=POJUN_AREA_RANGE_CM+tolerance
            and abs(lateral)<=POJUN_AREA_WIDTH_CM/2+tolerance and abs(dz)<=POJUN_AREA_HEIGHT_CM)


def prepare_player_slow(e,relation,transition,original,plan,source_facts):
    if (relation.root==18102001 and relation.driver is not None
            and relation.driver['parent']==HEGUANG and 'heguang_player_geometry' in relation.driver):
        # 原18108105受方180115：每次实际分身命中刷新2.5秒。
        request_facts(relation,source_facts)
    else:
        if relation.root!=HEGUANG or relation.heguang is None:return None
        facts=request_facts(relation,source_facts)
        if facts['zhenwu_empowered_heguang'] is not True or facts['ordinal']!=1:return None
    if (not original['hits'][0]['hit'] or plan['killed'] or plan['duel_defeat']
        or transition.modifiers.get('liyuan_prevent_dingli_damage') is True):
        return None
    from copy import copy,deepcopy
    from native_career_state_patch import make,apply
    base=transition.effects.state;state=deepcopy(base);clone=copy(e)
    allocator=transition.effects.primitive.after_serial
    clone.serial=allocator;packets=[]
    clone.add_buff(state,e.actor,FIRST_SLOW_BUFF,FIRST_SLOW_MS,packets,
                   source=relation.source.actor,at=original['quoted_at'])
    if clone.serial==allocator:return None
    buff=state['buffs'][str(e.actor)][str(FIRST_SLOW_BUFF)]
    if not buff['native']:raise ValueError('冲盈和光迟缓需要原 180115 状态定义')

    def install():
        if e.serial!=allocator:raise ValueError('冲盈和光迟缓的受方状态分配器改变')
        buff['until']=e.clock()+FIRST_SLOW_MS/1000
        e.state=apply(e.state,make(base,state))
        e.serial=clone.serial
    return tuple(packets),install


def _cast_marker(entry,scope,spell=ORIGINAL_ROOT):
    from native_zhenwu_self_request import armed_marker,CHONGYING
    from native_zhenwu_visual_resources import CHONGYING_BUFF,CHONGYING_POJUN_BUFF
    from native_player_combat_weiming import native_combo
    if entry._buff(entry.fresh_state(scope),entry.actor,180102,entry.clock()) or native_combo(entry,scope):
        return None
    proof=armed_marker(entry,scope)
    if proof is None or spell!=POJUN_REPLACEMENT:return proof
    if not pojun_area_enabled(entry.profile):return None
    rows=entry.fresh_state(scope)['buffs'].get(str(entry.actor),{})
    marker=rows.get(str(CHONGYING_POJUN_BUFF))
    if (marker and marker['until']==rows[str(CHONGYING_BUFF)]['until']
        and (marker['source'],marker['group'],marker.get('career_effect_source'),marker.get('career_effect_scope'))
            ==(entry.actor,CHONGYING_POJUN_BUFF,CHONGYING,scope)):
        return proof,marker['serial']
    return None


def dispatch(coordinator,mid,raw,normal):
    if mid!=0x172 or len(raw)<36:return normal(mid,raw)
    spell=int.from_bytes(raw[32:36],'big')
    if spell not in (ORIGINAL_ROOT,POJUN_REPLACEMENT):return normal(mid,raw)
    from skill_protocol import decode_cast_request
    from skill_support import build_cast_failure
    flow=decode_cast_request(raw)['request_flow']
    entry=coordinator.active[0].entry_skills if coordinator.active else None
    if (entry is None or coordinator.profile is not entry.profile or entry.profile['id']!=0
        or entry.profile.get('_description_semantics_enabled') is not True or not entry.handles(HEGUANG)
        or int.from_bytes(raw[16:24],'big')!=entry.actor or not coordinator.scene_ready):
        return [build_cast_failure(spell,flow)]
    scope=entry.scope
    if scope is None or scope[:3]!=(entry.actor,coordinator.npcs.map_id,coordinator.npcs.scene):
        return [build_cast_failure(spell,flow)]
    if (HEGUANG,flow) in entry.seen:
        return []
    marker=_cast_marker(entry,scope,spell)
    if marker is None:
        return [build_cast_failure(spell,flow)]
    token=_native_request.set((entry,scope,flow,marker,spell))
    try:
        packets=normal(mid,raw[:32]+HEGUANG.to_bytes(4,'big')+raw[36:])
    finally:
        _native_request.reset(token)
    entry.emit('zhenwu_original_heguang_request',spell=spell,flow=flow,marker=marker,
        request_sha256=hashlib.sha256(raw).hexdigest())
    if packets is None:return None
    return [packet[:12]+spell.to_bytes(4,'big')+packet[16:]
        if len(packet)==22 and int.from_bytes(packet[4:8],'big')==0x17d
        and int.from_bytes(packet[12:16],'big')==HEGUANG and int.from_bytes(packet[16:18],'big')==flow
        else packet for packet in packets]


def routed(entry,scope,flow):
    request=_native_request.get()
    if request is None or request[:3]!=(entry,scope,flow):return False
    if _cast_marker(entry,scope,request[4])!=request[3]:
        raise ValueError('冲盈·和光的原强化实例已失效')
    return request[4]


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
        if len(stages)!=3 or any(s['skill']!=HEGUANG or s.get('career_damage_multiplier')!=1
               or s['row']['selection']['distanceMax']!=EMPOWERED_IMPACT_RANGE_CM
               or s['row']['selection']['heightMax']!=EMPOWERED_IMPACT_HEIGHT_CM
               or tuple(s['row']['words'][24:29])!=words for s,words in zip(stages,DAMAGE_WORDS)):
            raise ValueError('冲盈和光须沿已付款三道计划及原剑气选敌和伤害字段')
    native=bool(empowered and source.sequence.plan.get(NATIVE_BRANCH) is True)
    if native and stages[ordinal-1]['wire_skill']!=WIRE_STAGES[ordinal-1]:
        raise ValueError('冲盈·和光原表技能表现编号改变')
    facts=dict(last_phase=ordinal==count,zhenwu_empowered_heguang=empowered,
               heguang_sequence_sha256=source.sequence.payload_sha256 if empowered else None,
               zhenwu_native_heguang=native)
    return row,facts


def bind_request(relation,request):
    """仅供 refresh_target 在原 _reservation 验证后签发冻结阶段身份。"""
    if relation.root!=HEGUANG:return None
    if request.key.startswith(POJUN_AREA_KEY):return None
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
    native=facts.get(NATIVE_BRANCH,False)
    if type(native)is not bool or native and not empowered:
        raise ValueError('原冲盈·和光请求须绑定已付款剑气')
    return(ordinal,facts['last_phase'],empowered,marker,
           hashlib.sha256(pickle.dumps(facts,protocol=5)).hexdigest(),native)


def request_facts(relation,source_facts):
    if relation.root in WUDU_ATTACK_ROOTS:
        from native_player_combat_wudu import request_facts as wudu_facts
        return wudu_facts(relation,source_facts)
    if relation.root==15322450:
        from native_player_combat_shenwei_pojun import request_facts as shenwei_pojun_facts
        return shenwei_pojun_facts(relation,source_facts)
    if relation.wanxiang_counter is not None:
        from native_player_combat_wanxiang_counter import request_facts as wanxiang_facts
        return wanxiang_facts(relation,source_facts)
    if relation.zhenwu_area is not None:
        from native_player_combat_zhenwu_area import request_facts as area_facts
        return area_facts(relation,source_facts)
    if relation.root==SHANGSHAN and relation.counter is None:
        from native_player_combat_shangshan_pursuit import request_facts as pursuit_facts
        return pursuit_facts(relation,source_facts)
    if relation.root==18114001:
        from native_player_combat_wuji import request_facts as wuji_facts
        return wuji_facts(relation,source_facts)
    if relation.root==18102001:
        from native_player_combat_driver import request_facts as driver_facts
        return driver_facts(relation,source_facts)
    if relation.root==18105001:
        from native_player_combat_daosheng import request_facts as daosheng_facts
        return daosheng_facts(relation,source_facts)
    if relation.root==XUEYI_WEIMAN:
        request=relation.service._reservation(relation).request
        if source_facts is None or request.payload['source']['facts']!=source_facts:
            raise ValueError('雪衣真人事实必须来自原已付款范围请求')
        return source_facts
    if relation.root==CHANGSHENG_RIGHT:
        from native_player_combat_changsheng_right import request_facts as right_facts
        return right_facts(relation,source_facts)
    if relation.root==SHENWEI_ARROW:
        request=relation.service._reservation(relation).request
        if (source_facts is None or request.payload['source']['facts']!=source_facts
            or request.payload['source_snapshot']!=relation.source_snapshot.signature
            or source_facts['root']!=SHENWEI_ARROW or source_facts['phase']!=SHENWEI_ARROW
            or source_facts['flow']!=relation.flow
            or source_facts['generation']!=relation.source_snapshot.generation
            or source_facts['target']!=relation.target.actor):
            raise ValueError('贯甲箭真人效果必须来自原已付款且签名的主击请求')
        return source_facts
    if relation.root==WEIMING:
        if relation.weiming_shadow is not None:
            from native_player_combat_weiming_shadow import request_facts as shadow_facts
            return shadow_facts(relation,source_facts)
        from native_player_combat_weiming import final_body_status_ms
        if source_facts is None or final_body_status_ms(source_facts) is None:return None
        request=relation.service._reservation(relation).request
        if request.payload['source']['facts']!=source_facts:
            raise ValueError('微明第五段浮空必须来自原已付款Request')
        return source_facts
    if relation.root!=HEGUANG:return
    if relation.heguang is None:
        if source_facts is not None:raise ValueError('真人和光事实须有原已付款Request')
        return
    if relation.heguang[4]!=hashlib.sha256(pickle.dumps(source_facts,protocol=5)).hexdigest():
        raise ValueError('真人和光来袭事实与原Request不符')
    return source_facts


def phase_identity(relation):
    if relation.zhenwu_area is not None and relation.zhenwu_area[0]==0:return 'field'
    if relation.zhenwu_area is not None:return 'default:'+str(relation.zhenwu_area[0])
    if relation.root==18114001:return 'default:2'
    if relation.root==XUEYI_WEIMAN:
        facts=relation.service._reservation(relation).request.payload['source']['facts']
        return 'default:'+str(facts['ordinal'])
    if relation.root==CHANGSHENG_RIGHT:
        facts=relation.service._reservation(relation).request.payload['source']['facts']
        return 'default:'+str(facts['ordinal'])
    return 'default:'+str(relation.heguang[0]if relation.heguang is not None else 1)


def incoming_facts(relation,*,attack_quote=None):
    from native_player_combat_skills import attack_facts,SHENWEI_ARROW,WUDU_BLACK
    facts=attack_facts(relation.root)
    if relation.root==19104001:
        from native_player_combat_shendao_xiao import request_facts,has_hongchen
        paid=request_facts(relation,relation.service._reservation(relation).request.payload['source']['facts'])
        controlled=has_hongchen(relation.source_snapshot,paid)
        facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    if relation.root==19290001 and relation.zhenwu_area is not None:
        paid=relation.service._reservation(relation).request.payload['source']['facts']
        controlled=relation.target.actor==paid['area_geometry']['anchor'][0]
        facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    if relation.root in WUDU_ATTACK_ROOTS:
        from native_player_combat_wudu import request_facts as wudu_request_facts,control_kind
        request=relation.service._reservation(relation).request
        paid=wudu_request_facts(relation,request.payload['source']['facts'])
        controlled=control_kind(relation,paid)is not None
        if relation.root==WUDU_BLACK and attack_quote is not None:
            current,maximum=attack_quote['new_dingli']
            controlled=attack_quote['hits'][0]['hit'] and not attack_quote['killed'] and maximum>0 and current==0
        facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    if relation.wanxiang_counter is not None and relation.wanxiang_counter['leaf']==11160201:
        facts.update(attack_is_ranged=False,attack_has_control=True,incoming_control_ordinary=True)
    if relation.root==SHENWEI_ARROW:
        from native_shenwei_player_armor import active_pojun_armor
        controlled=active_pojun_armor(relation,SHENWEI_ARROW,relation.target_snapshot.state,
            relation.service.registry.clock()) is not None
        facts.update(attack_is_ranged=True,attack_has_control=controlled,incoming_control_ordinary=controlled)
    if relation.root==SHANGSHAN and relation.counter is None:
        facts['counterable']=True
    if relation.root==CHANGSHENG_RIGHT:
        from native_player_combat_changsheng_right import request_facts
        request=relation.service._reservation(relation).request
        source_facts=request_facts(relation,request.payload['source']['facts'])
        controlled=source_facts['changsheng_right_fengling']
        facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    if relation.root==POJUN and relation.zhenwu_area is not None and relation.zhenwu_area[0]!=0:
        facts['counterable']=True
    if relation.root==GUIXUAN:
        from native_player_combat_zhenwu_area import control_kind
        request=relation.service._reservation(relation).request
        source_facts=request.payload['source']['facts']
        controlled=source_facts['qisha'] or control_kind(source_facts) is not None
        facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    if relation.root==18102001 and relation.driver is not None and relation.driver['parent']in(DAFA,DAOSHENG):
        facts.update(attack_has_control=True,incoming_control_ordinary=True)
    if relation.root==18102001 and relation.driver is not None and relation.driver['parent']==HEGUANG:
        controlled=relation.driver['ordinal']==1
        facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    if relation.weiming_shadow is not None:
        from native_zhenwu_visual_resources import WEIMING_SHADOW_DEFENDER_BUFFS
        controlled=relation.weiming_shadow[0] in WEIMING_SHADOW_DEFENDER_BUFFS
        facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    elif relation.root==WEIMING and relation.request_token is not None:
        from native_player_combat_weiming import final_body_status_ms
        request=relation.service._reservation(relation).request
        if final_body_status_ms(request.payload['source']['facts']) is not None:
            facts.update(attack_has_control=True,incoming_control_ordinary=True)
    if relation.root!=HEGUANG:return facts
    source=relation.heguang
    controlled=bool(source is not None and source[2]and source[1])
    facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    return facts
