"""真武真人控制：原来袭或范围施放提交后，由受方安装。

1004 仅采用已捕获 StatusBind 标记；不声称复原垂直击飞动画。
"""
from dataclasses import dataclass,replace
from functools import lru_cache
import copy,hashlib,math,pickle
from native_career_mechanic_state import profile_fingerprint
from native_player_combat_skills import TAIBAI_CANGLONG,TAIBAI_TIANFENG,TAIBAI_FEIYAN,TAIBAI_YUNTAI,TAIBAI_YULUO,TAIBAI_HUIFENG,DAFA,SHANGSHAN,GUIXUAN,GUIXUAN_ENERGY,WEIMING,CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_BLOOD,SHENWEI_ARROW,TAIBAI_POXUE,TAIBAI_FENGLEI,YIHUA_WUYUN,WUDU_ATTACK_ROOTS
from native_player_combat_skills import SHENDAO_XIAO,SHENDAO_ZHUO,CHANGSHENG_HIGH,TIANXIANG_BLOOD,XUEYI_WEIMAN
from native_taibai_player_poxue import SEAL as POXUE_SEAL
from native_career_state_patch import make,apply,validate_native_instances
from native_player_combat_shangshan_pursuit import CONTROL_SLOT as PURSUIT
from native_zhenwu_visual_resources import (SHANGSHAN_PURSUIT_BUFF as PURSUIT_BUFF,
    SHANGSHAN_PURSUIT_CONTROL_MS as PURSUIT_MS,SHANGSHAN_COUNTER_TARGET_BUFFS,SHANGSHAN_BRACE_TARGET_BUFFS)

ROOT=18108001;BUFF=1004;SECONDS=2.;_SEAL=object()
DAOSHENG=18105001
DRIVER=18102001
POLICY='LOCAL player control from authenticated receiver Store installation; native animation unverified'
ATTR='_player_heguang_control'
SUPPRESSION_ATTR='_player_daosheng_control';LAYERS='player_control_layers'
COUNTER_DOWN='shangshan_counter_down'
BRACE_RELATED='shangshan_brace_related'
# 风雷、云台、雨落的受方 1002 共用原槽，重入只替换同一条定身。
TAIBAI_BIND_SLOT='taibai_fenglei_bind'
YULUO_GRAB_SLOT='taibai_yuluo_grab'
TAIBAI_MARKERS={TAIBAI_FEIYAN:(1050,),TAIBAI_YULUO:(1011,1129),TAIBAI_HUIFENG:(1011,)}
BRACE_GRAPPLE='shangshan_brace_grapple'
WEIMING_HITDOWN='weiming_shadow_hitdown'
# Packed Category=28 for learned roots whose live row can omit the vector.
BRACE_CATEGORY_ROOTS=frozenset((14405006,14405009,14122001,14109001,14110001,
    14111001,14112001,14113001,18102001,18109001))
# Verified learned roots with the packed Category vector; some live rows only retain fixed slots.
COUNTER_DOWN_CATEGORY_ROOTS=frozenset((11005000,11010000,11114000,11127001,11141076,
    11150901,11160701,11160801,11161601,12111001,13106001,14111001,14113001,
    15310001,15311001,15322441,15322450,16111001,16112001,17103001,18106001,
    18109501,18150001,18150010,19190001,20006001,20009001,1114001,*range(1107001,1107009)))
CONTROL_ATTRS={'knockup':ATTR,'suppression':SUPPRESSION_ATTR,'knockdown':'_player_heguang_driver_control',
               'bind':'_player_rumeng_control',PURSUIT:'_player_shangshan_pursuit_control',
               'tangmen_bind':'_player_tangmen_bind_control',TAIBAI_BIND_SLOT:'_player_fenglei_bind',
               YULUO_GRAB_SLOT:'_player_yuluo_grab',
               COUNTER_DOWN:'_player_shangshan_counter_down',BRACE_RELATED:'_player_shangshan_brace_related',
               BRACE_GRAPPLE:'_player_shangshan_brace_grapple',WEIMING_HITDOWN:'_player_weiming_shadow_hitdown',
               'blind':'_player_shendao_zhuo_blind','knockback':'_player_wuji_knockback',POXUE_SEAL:'_player_taibai_poxue_seal',
               'hit_stun':'_player_wudu_feique_hit_stun','huanding':'_player_yihua_huajian_control'}


def _sha(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


def _slot(row):return row.get('slot',row['control'])


def _movement_only(row):return row['control']=='bind'


@dataclass(frozen=True)
class Control:
    seal:object;token:object;owner:object;entry:object;relation:object;transition:object;incoming:object
    original:dict;plan:dict;facts:dict;store:object;store_snapshot:object;before_store:object
    before_state:object;before_scope:object;generation:int;before_serial:int;allocator:int;after_serial:int
    state_base:dict;state_after:dict;scope:tuple;profile:str;nonce:object;at:float
    slots:tuple;resisted:bool;packets:tuple;signature:str
    def __deepcopy__(self,memo):return self


@dataclass(frozen=True)
class Lease:
    seal:object;owner:object;entry:object;scope:tuple;profile:str;nonce:object
    row:dict;buff:dict|None;wire_position:tuple;signature:str
    def __deepcopy__(self,memo):return self


@dataclass(frozen=True)
class ShouzhongCounter:
    duel:str|None
    battlefield:tuple|None
    source:object
    target:object
    source_key:tuple
    target_key:tuple
    flow:int
    event:str
    until:float
    origin:tuple
    radius:float


def _lease_signature(p):
    return _sha((id(p.owner),id(p.entry),p.scope,p.profile,p.nonce,p.row,p.buff,p.wire_position,POLICY))


def _signature(p):
    return _sha((id(p.token),id(p.owner),id(p.entry),id(p.relation),p.relation.token,
        id(p.transition),p.transition.payload_sha256,id(p.incoming),p.original,p.plan,p.facts,
        id(p.store),p.store_snapshot,id(p.before_store),p.before_state,p.before_scope,p.generation,
        p.before_serial,p.allocator,p.after_serial,p.state_base,p.state_after,p.scope,p.profile,p.nonce,
        p.at,p.slots,p.resisted,p.packets,POLICY))


def _sealed(p):
    if type(p)is not Control or p.seal is not _SEAL or p.signature!=_signature(p):
        raise ValueError('玩家末段控制提案封印改变')


def superarmor(e,state,scope,at):
    """受方当前已安装霸体；普通免控、来袭中新增免控不授予七杀资格。"""
    from native_career_sequence_immunity import active as sequence_active
    from native_zhenwu_visual_resources import SHANGSHAN_COUNTER_ARMOR,counter_attacker_buff
    if counter_attacker_buff(e,state,SHANGSHAN_COUNTER_ARMOR,scope,at):return True
    for lease in state.get('status',{}).get('career_effect_leases',{}).values():
        if lease['kind']!='superarmor' or lease['target']!=e.actor or tuple(lease['scope'])!=scope:continue
        if lease.get('sequence_owner'):
            if sequence_active(e,lease,at):return True
        elif at<lease['until']:return True
    return False


def _resisted(e,transition,incoming,at):
    for stage in incoming.stages:
        modifiers=getattr(stage.transition,'modifiers',{})
        if modifiers.get('immune_control')or modifiers.get('immune_all'):return True
    if any(a['kind']in('prevent_control','cancel_incoming_control')for a in transition.batch.actions):return True
    return _immune_lease(e,transition.effects.state,incoming.scope,at)


def _immune_lease(e,state,scope,at,*,liyuan_lightness=False):
    from native_career_sequence_immunity import active as sequence_active
    from native_zhenwu_fusion import ROOTS as fusion_armor_roots
    for lease in state.get('status',{}).get('career_effect_leases',{}).values():
        if (lease['target']!=e.actor or tuple(lease['scope'])!=scope
            or not lease.get('modifiers',{}).get('immune_control')):continue
        if liyuan_lightness and lease['kind']=='superarmor' and lease['source'] in fusion_armor_roots:continue
        if lease.get('sequence_owner'):
            if sequence_active(e,lease,at):return True
        elif at<lease['until']:return True
    return False


@lru_cache(maxsize=14)
def _lightness_roots(career):
    from native_offline_learning import catalog
    from native_career_flight import HOP,roots
    from native_jump_request import SELF_IDS,DIRECTION_IDS
    from native_jump_cleanup import STOP
    from native_common_skills import SERVER_ROOTS,INTRINSIC
    from native_special_jump import ALTERNATE,ROOT as MODE_SWITCH
    common={sid for sid,row in catalog()['rows'].items()
        if row['original_category_id'] in(2000010,2000020) and sid in SERVER_ROOTS|INTRINSIC}
    return frozenset((*common,*roots(career),*SELF_IDS,*DIRECTION_IDS,HOP,ALTERNATE))-{STOP,MODE_SWITCH}


def _liyuan_position(player,e,*,lightness=False):
    # 181072/181551 impose the ordinary pressure, while 181555 seals lightness separately.
    for source,area in player.manager.relations.liyuan_opponents(player.lease):
        position=_liyuan_sample(player,e,source,area,lightness=lightness)
        if position is not None:return position
    return None


def _array_ward(host,e,scope,position,now):
    from native_career_guard_owner import liyuan_active
    from native_career_team_effects import _sources as team_sources
    from native_zhenwu_mechanics import ARRAY_RADIUS
    context=dict(scope=scope,position=position,now=now)
    if liyuan_active(host,e,context):
        center=e.state['career_semantics']['0']['statuses']['liyuan_area']['position']
        if center[3]==position[3] and math.dist(center[:3],position[:3])<=ARRAY_RADIUS:return True
    return bool(team_sources(host,e,context,18106001))


def _liyuan_sample(player,e,source,area,*,lightness=False):
    if (source.profile['id']!=0 or source.context['powers'][0][0]<=0
        or source.profile.get('_description_semantics_enabled')is not True or 18106001 not in source.profile['skills']):return None
    from native_zhenwu_mechanics import ARRAY_RADIUS
    own=source.state.get('career_semantics',{}).get('0',{})
    now=e.clock()
    from native_taibai_player_poxue_effects import suppresses_control_output
    if suppresses_control_output(source.state,source.lease.actor,source.context['scope'],now):return None
    if (area['source']!=18106001 or now>=area['until']
        or tuple(own['scope'])!=tuple(source.context['scope'])
        or own['profile_sha']!=profile_fingerprint(source.profile)):return None
    host=player.host;sample=host._sample()
    if sample is None or source.context['scope'][1]!=host.map_id or host.store.state.powers[0][0]<=0:return None
    position=tuple(sample['physical_position'])+(sample['position'][3],)
    scope=(e.actor,host.map_id,host.scene,0)
    center=area['position']
    if position[3]!=center[3] or math.dist(position[:3],center[:3])>ARRAY_RADIUS:return None
    state=e.state if e.scope==scope else {}
    from native_zhenwu_visual_resources import active_shangshan_guard
    if not lightness and active_shangshan_guard(e,state,scope,now) is not None:return None
    # 原181555封禁的第一分类为0，原1023、181540、181544只拦外来第一分类1、4、5。
    if _immune_lease(e,state,scope,now,liyuan_lightness=lightness):return None
    if not lightness and superarmor(e,state,scope,now):return None
    if _array_ward(host,e,scope,position,now):return None
    return tuple(sample['position'])


def _knockup_buff(clone,state,attacker,at,packets,*,duration=2000):
    previous_serial=clone.serial
    clone.add_buff(state,clone.actor,BUFF,duration,packets,source=attacker,at=at)
    if clone.serial==previous_serial:return None
    floating=state['buffs'].get(str(clone.actor),{}).get(str(BUFF))
    if (floating is None or floating.get('native')is not True or floating['source']!=attacker
        or floating['serial']!=clone.serial or floating['until']!=at+duration/1000):
        raise ValueError('玩家击飞要求本次准确的原1004实例')
    from native_career_enhancements import buff_material
    from native_buff_protocol import build_buff_add
    from literal_skill_books import NATIVE_STATUSES
    definition=buff_material(BUFF)['definition'];frames=definition['functions']['PersistFunc']['frames']
    if (any(definition[k]!=v for k,v in(('id',BUFF),('group',BUFF),('behavior',0),('param',0)))
        or len(frames)!=1 or frames[0]['conditions']
        or [(op['operation_name'],[a['value']for a in op['arguments']])for op in frames[0]['operations']]
            !=[('ModifyStatus',['StatusBind','1']),('ModifyProperty',['EvadeRate','Add','-1000'])]):
        raise ValueError('原1004常驻 StatusBind 定义改变')
    expected=build_buff_add(clone.actor,BUFF,attacker,floating['serial'],duration)
    if not packets or packets[-1]!=expected:raise ValueError('原1004发包与本次分配器不符')
    packets[-1]=build_buff_add(clone.actor,BUFF,attacker,floating['serial'],duration,
        statuses=((NATIVE_STATUSES['StatusBind'],1),))
    return floating


def _brace_specs():
    (related,related_ms),(grapple,grapple_ms)=SHANGSHAN_BRACE_TARGET_BUFFS
    return ((BRACE_RELATED,'bind',related,related_ms,':shangshan-brace-related'),
            (BRACE_GRAPPLE,'grapple',grapple,grapple_ms,':shangshan-brace-grapple'))


def _stage_spec(clone,state,packets,relation,scope,at,event_id,spec):
    slot,control,buff,duration,suffix=spec
    floating=None;cap=event_id+suffix
    if buff==BUFF:
        floating=_knockup_buff(clone,state,relation.source.actor,at,packets,duration=duration)
        if floating is None:return False
    elif buff is not None:
        previous_serial=clone.serial
        clone.add_buff(state,clone.actor,buff,duration,packets,source=relation.source.actor,at=at)
        if clone.serial==previous_serial:return False
        floating=state['buffs'][str(clone.actor)][str(buff)]
    if floating is not None:
        floating.update(career_effect_source=relation.root,career_effect_scope=scope,player_control_cap=cap)
    status=state.setdefault('status',{});controls=status.setdefault('career_controls',{})
    layers=status.setdefault(LAYERS,{})
    old=controls.get(str(clone.actor))
    if old is not None and old.get('policy')==POLICY:layers.setdefault(_slot(old),copy.deepcopy(old))
    row=dict(
        control=control,until=at+duration/1000,source=relation.root,scope=scope,generation=relation.target_snapshot.entry_id,
        source_actor=relation.source.actor,source_flow=relation.flow,source_event=event_id,
        buff_serial=floating['serial']if floating is not None else None,cap=cap,native_animation_verified=False,policy=POLICY)
    if slot!=control or slot==POXUE_SEAL:row.update(slot=slot,buff_id=buff)
    layers[slot]=row;controls[str(clone.actor)]=copy.deepcopy(row)
    return True


def prepare_brace_without_hit(owner,e,relation,state,packets):
    # 18110401 can attach its receiver states when 18110501 is vetoed.
    origin=relation.counter['origin']
    context=relation.target_snapshot.context
    scope=tuple(context['scope']);at=e.clock();clone=copy.copy(e)
    from native_taibai_player_poxue_effects import suppresses_control_output
    snapshot=relation.source_snapshot
    if suppresses_control_output(snapshot.state,relation.source.actor,snapshot.context['scope'],at):return None
    if (not origin['brace'] or not origin['suppress']
        or superarmor(e,state,scope,at) or _immune_lease(e,state,scope,at)
        or _array_ward(owner,e,scope,context['position'],at)):
        return None
    after=copy.deepcopy(state)
    slots=tuple(spec[0] for spec in _brace_specs()
                if _stage_spec(clone,after,packets,relation,scope,at,relation.request_token,spec))
    if not slots:return None
    wire=tuple(context['wire_position'])
    from native_raid_actor_protocol import build_stop
    packets.append(build_stop(e.actor,tuple(round(v)for v in wire[:3])+(wire[3],),0.))
    validate_native_instances(after,e.actor)

    def install():
        _install_layers(e,owner,scope,state,after,clone.serial,slots,at,wire)

    return install


def prepare(owner,e,relation,transition,incoming,original,plan,proposed,source_facts,event_id):
    from native_player_combat_heguang import request_facts
    root=relation.root
    if root==TAIBAI_TIANFENG:
        from native_taibai_player_tianfeng import request_facts
        facts=request_facts(relation,source_facts)
    elif root in (TAIBAI_CANGLONG,TAIBAI_FEIYAN,TAIBAI_YUNTAI,TAIBAI_YULUO,TAIBAI_HUIFENG):
        from native_player_combat_zhenwu_area import request_facts
        facts=request_facts(relation,source_facts)
    elif root==YIHUA_WUYUN:
        from native_player_combat_yihua_wuyun import request_facts
        facts=request_facts(relation,source_facts)
    elif root==SHENDAO_XIAO:
        from native_player_combat_shendao_xiao import request_facts
        facts=request_facts(relation,source_facts)
    elif root==SHENDAO_ZHUO:
        from native_player_combat_shendao_zhuo import request_facts
        facts=request_facts(relation,source_facts)
    elif root in (TAIBAI_POXUE,TAIBAI_FENGLEI):
        from native_taibai_player_poxue import request_facts as single_facts
        facts=single_facts(relation,source_facts,root=root)
    elif root==CHANGSHENG_BURST:
        from native_player_combat_changsheng_burst import wuqu_facts
        facts=wuqu_facts(relation,source_facts)
    elif root==CHANGSHENG_BLOOD:
        from native_player_combat_changsheng_blood import request_facts
        facts=request_facts(relation,source_facts)
    elif root==CHANGSHENG_RIGHT:
        from native_player_combat_changsheng_right import request_facts
        facts=request_facts(relation,source_facts)
    elif root==CHANGSHENG_HIGH:
        from native_player_combat_changsheng_high import request_facts
        facts=request_facts(relation,source_facts)
    elif root==13110001:
        from native_player_combat_zhenwu_area import request_facts
        facts=request_facts(relation,source_facts)
    elif root in WUDU_ATTACK_ROOTS:
        from native_player_combat_wudu import request_facts
        facts=request_facts(relation,source_facts)
    else:
        facts=(dict(root=SHANGSHAN,phase=SHANGSHAN) if relation.counter is not None
               else request_facts(relation,source_facts))
    if facts is None:return None
    from native_taibai_player_poxue_effects import suppresses_control_output
    snapshot=relation.source_snapshot
    output_suppressed=suppresses_control_output(snapshot.state,relation.source.actor,snapshot.context['scope'],original['quoted_at'])
    counter=relation.counter
    pursuit=root==SHANGSHAN and counter is None
    if root==SHANGSHAN:
        kind='suppression'
    elif root==XUEYI_WEIMAN:
        from native_player_combat_xueyi_area import wuqu_suppression
        if not wuqu_suppression(snapshot.profile,facts) or plan['killed'] or plan['duel_defeat']:return None
        kind='suppression'
    elif root==13110001:
        if plan['killed'] or plan['duel_defeat']:return None
        kind='knockup'
    elif root==TIANXIANG_BLOOD:
        from native_tianxiang_current_source import blood_wuqu_requested
        if not blood_wuqu_requested(snapshot.profile,facts) or plan['killed'] or plan['duel_defeat']:return None
        kind='knockup'
    elif relation.wanxiang_counter is not None:
        if relation.wanxiang_counter['leaf']!=11160201 or plan['killed'] or plan['duel_defeat']:return None
        kind='suppression'
    elif root in (TAIBAI_YUNTAI,TAIBAI_YULUO,TAIBAI_HUIFENG):
        from native_taibai_current_source import input_defender_statuses
        defender=input_defender_statuses(root,facts['phase'],facts['phase_behavior'],facts['phase_strike_type'],plan)
        if not defender:return None
        kind='bind'
    elif root==TAIBAI_CANGLONG:
        from native_taibai_current_source import dash_control_contact
        if not dash_control_contact(plan):return None
        kind='knockup'
    elif root==TAIBAI_TIANFENG:
        if plan['killed'] or plan['duel_defeat']:return None
        kind='knockup' if facts['input_segment']==5 else 'suppression'
    elif root==TAIBAI_FEIYAN:
        from native_taibai_current_source import feiyan_defender_statuses
        defender=feiyan_defender_statuses(facts['phase_behavior'],facts['phase_strike_type'])
        if not defender or plan['killed'] or plan['duel_defeat']:return None
        kind='suppression'
    elif root==YIHUA_WUYUN:
        if facts['input_segment']!=5 or facts['last_phase'] is not True or plan['killed'] or plan['duel_defeat']:return None
        kind='suppression'
    elif root==SHENDAO_XIAO:
        from native_player_combat_shendao_xiao import suppression_requested
        if not suppression_requested(relation,facts,plan) or plan['killed'] or plan['duel_defeat']:return None
        kind='suppression'
    elif root==TAIBAI_FENGLEI:
        from native_taibai_player_fenglei import requested_controls
        bind,pressure=requested_controls(relation,facts,plan)
        if not (bind or pressure):return None
        kind='suppression' if pressure else 'bind'
    elif root==SHENDAO_ZHUO:
        from native_career_mechanic_state import selected_knack
        if selected_knack(snapshot.profile,19112200):return None
        if relation.zhenwu_area is not None and relation.target.actor!=facts['area_geometry']['anchor'][0]:return None
        if plan['killed'] or plan['duel_defeat']:return None
        kind='blind'
    elif root==TAIBAI_POXUE:
        from native_taibai_player_poxue import seal_requested
        if not seal_requested(relation,facts) or plan['killed'] or plan['duel_defeat']:return None
        kind=POXUE_SEAL
    elif root==CHANGSHENG_BURST:
        from native_player_combat_changsheng_burst import immediate_wuqu
        kind='suppression' if immediate_wuqu(e,relation,facts,original['quoted_at']) else None
    elif root==CHANGSHENG_BLOOD:
        kind='suppression' if facts['changsheng_blood_fengling'] else None
    elif root==CHANGSHENG_RIGHT:
        kind='knockup' if facts['changsheng_right_fengling'] else None
    elif root in WUDU_ATTACK_ROOTS:
        from native_player_combat_wudu import control_kind
        kind=control_kind(relation,facts,plan)
        if kind is None:return None
    elif root==15322450:
        from native_player_combat_shenwei_pojun import control_kind
        kind=control_kind(relation,facts,plan)
    elif root==CHANGSHENG_HIGH:
        from native_player_combat_changsheng_high import control_kind
        final_dingli=tuple(plan['new_dingli'])
        plan['target_dingli_broken']=final_dingli[1]>0 and final_dingli[0]==0
        kind=control_kind(relation,facts,plan)
    elif root==GUIXUAN:
        from native_player_combat_zhenwu_area import control_kind
        kind=control_kind(facts)
        if kind is None:return None
    elif root==SHENWEI_ARROW:
        from native_shenwei_player_armor import active_pojun_armor
        if active_pojun_armor(relation,SHENWEI_ARROW,relation.target_snapshot.state,original['quoted_at']) is None:
            return None
        if plan['killed'] or plan['duel_defeat']:return None
        kind='knockup'
    elif root==ROOT:
        if facts.get('heguang_replacement') is True:return None
        if facts['zhenwu_empowered_heguang']is not True or facts['last_phase']is not True:return None
        if facts['ordinal']!=3:raise ValueError('和光击飞必须来自原末道')
        if plan['killed'] or plan['duel_defeat']:return None
        kind='knockup'
    elif root==WEIMING:
        if plan['killed'] or plan['duel_defeat']:return None
        if relation.weiming_shadow is not None:
            from native_zhenwu_visual_resources import WEIMING_SHADOW_DEFENDER_BUFFS
            if relation.weiming_shadow[0] not in WEIMING_SHADOW_DEFENDER_BUFFS:return None
        kind='knockup'
    elif root==DAOSHENG:
        if not(facts['zhenwu_empowered_daosheng']or plan['target_dingli_broken']):return None
        if facts['ordinal']!=1 or facts['last_phase']is not True:raise ValueError('道生压制必须来自原单主击')
        kind='suppression'
    elif root==DRIVER and facts['driver_parent_root']==DAOSHENG:
        if facts['phase']!=DAOSHENG or facts['ordinal']!=1 or facts['last_phase']is not True:
            raise ValueError('道生驱影击飞必须来自原唯一追加主击')
        kind='knockup'
    elif root==DRIVER and facts['driver_parent_root']==DAFA:
        kind='knockup'
    elif root==DRIVER and facts['driver_parent_root']==ROOT:
        from native_player_combat_heguang import pojun_area_enabled
        if facts['ordinal']!=1 or pojun_area_enabled(snapshot.profile):return None
        kind='knockdown'
    else:return None
    from native_career_incoming import Controller,Transition,_SEAL as incoming_seal,_fingerprint,protect_incoming_dingli
    from native_career_action_owner import ActionsProposal
    skill=(relation.driver['skill'] if root==DRIVER else GUIXUAN_ENERGY if root==GUIXUAN
           else facts['phase'] if relation.wanxiang_counter is not None or root in(TAIBAI_TIANFENG,TAIBAI_YUNTAI,TAIBAI_YULUO,WEIMING,CHANGSHENG_BURST,CHANGSHENG_BLOOD,YIHUA_WUYUN,TIANXIANG_BLOOD,*WUDU_ATTACK_ROOTS) else root)
    if (facts['root']!=root or facts['phase']!=skill
        or type(transition)is not Transition or transition.seal is not incoming_seal
        or transition.payload_sha256!=_fingerprint(transition)or type(transition.effects)is not ActionsProposal
        or type(transition.controller)is not Controller or transition.controller.owner is not owner
        or transition.controller.entry is not e or transition.controller.player_source.relation is not relation
        or not any(s.controller is transition.controller and s.transition is transition for s in incoming.stages)
        or incoming.scope!=transition.scope or incoming.event_id!=event_id or relation.request_token!=event_id
        or original!=transition.controller.attack_quote or original.get('incoming_complete')is not True
        or original['caster']!=relation.source.actor or original['target']!=e.actor or original['skill_id']!=skill
        or len(original['hits'])!=1 or type(original['hits'][0]['hit'])is not bool
        or plan['hits']!=protect_incoming_dingli(original,transition)['hits']
        or plan['caster']!=original['caster']or plan['target']!=e.actor
        or plan['skill_id']!=skill or tuple(plan['new_hp'])!=incoming.hp_after
        or tuple(proposed.powers[0])!=incoming.hp_after):
        raise ValueError('玩家控制必须绑定本次受方原来袭与最终同一 Store')
    at=original['quoted_at'];resisted=(output_suppressed or _resisted(e,transition,incoming,at)
        or (relation.wanxiang_counter is not None or root in(SHENDAO_XIAO,SHENDAO_ZHUO,13110001,XUEYI_WEIMAN,CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_BLOOD,CHANGSHENG_HIGH,TAIBAI_CANGLONG,TAIBAI_YUNTAI,TAIBAI_YULUO,TAIBAI_HUIFENG,TAIBAI_TIANFENG,TAIBAI_FEIYAN,TAIBAI_POXUE,TAIBAI_FENGLEI,YIHUA_WUYUN,TIANXIANG_BLOOD,*WUDU_ATTACK_ROOTS)) and (superarmor(e,transition.controller._base_state,incoming.scope,at)
            or _array_ward(owner,e,incoming.scope,transition.controller.context['position'],at))
        or counter is not None and (not counter['origin']['suppress']
                                    or superarmor(e,transition.controller._base_state,incoming.scope,at)))
    base=copy.deepcopy(transition.effects.state);state=copy.deepcopy(base);packets=[]
    allocator=transition.effects.primitive.after_serial;clone=copy.copy(e);clone.serial=allocator
    connected=not plan['killed'] if counter is not None else original['hits'][0]['hit']
    if root in(CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_BLOOD,CHANGSHENG_HIGH,*WUDU_ATTACK_ROOTS):
        connected=connected and not(plan['killed']or plan['duel_defeat'])
    slots=[]
    if connected and not resisted and kind is not None:
        if counter is not None:
            (short_buff,short_ms),(down_buff,down_ms)=SHANGSHAN_COUNTER_TARGET_BUFFS
            specs=((PURSUIT,'suppression',short_buff,short_ms,':shangshan-control'),
                   (COUNTER_DOWN,'knockdown',down_buff,down_ms,':shangshan-counter-down'))
        elif pursuit:
            specs=((PURSUIT,kind,PURSUIT_BUFF,PURSUIT_MS,':shangshan-control'),)
        elif relation.wanxiang_counter is not None:
            from native_career_mechanic_state import selected_knack
            milliseconds=1000 if selected_knack(snapshot.profile,11414300) else 2000
            specs=((kind,kind,None,milliseconds,':wanxiang-guizhen-local-suppression'),)
        elif root==XUEYI_WEIMAN:
            specs=((kind,kind,None,2000,':xueyi-weiman-wuqu'),)
        elif root==YIHUA_WUYUN:
            from native_yihua_mechanics import LOCAL_WUYUN_SUPPRESSION
            specs=((kind,kind,None,LOCAL_WUYUN_SUPPRESSION*1000,':yihua-wuyun-local-suppression'),)
        elif root==SHENDAO_XIAO:
            from native_shendao_mechanics import LOCAL_RULES
            specs=((kind,kind,None,1000*LOCAL_RULES['hongchen_suppression_seconds'],':shendao-xiao-hongchen'),)
        elif root==TAIBAI_CANGLONG:
            from native_taibai_current_source import CANGLONG_FLOAT_MS,CANGLONG_SUPPRESSION,CANGLONG_SUPPRESSION_MS
            specs=((PURSUIT,'suppression',CANGLONG_SUPPRESSION,CANGLONG_SUPPRESSION_MS,':canglong-suppression'),
                   (kind,kind,BUFF,CANGLONG_FLOAT_MS,':canglong-hitup'))
        elif root==TAIBAI_TIANFENG:
            from native_taibai_current_source import tianfeng_defender_statuses
            (pressure,pressure_ms),(related,related_ms)=tianfeng_defender_statuses(facts['ordinal'])
            specs=((BRACE_RELATED,'bind',related,related_ms,':tianfeng-related'),
                   (PURSUIT,'suppression',pressure,pressure_ms,':tianfeng-pressure'))
            if kind=='knockup':
                from native_taibai_mechanics import LOCAL_RULES
                airborne_ms=round(1000*LOCAL_RULES['generic_control_seconds'])
                specs+=((kind,kind,BUFF,airborne_ms,':taibai-tianfeng-hitup'),)
        elif root==TAIBAI_FEIYAN:
            (pressure,pressure_ms),_=defender
            specs=((PURSUIT,kind,pressure,pressure_ms,':feiyan-pressure'),)
        elif root in (TAIBAI_YUNTAI,TAIBAI_YULUO,TAIBAI_HUIFENG):
            specs=tuple((TAIBAI_BIND_SLOT if buff==1002 else YULUO_GRAB_SLOT,kind,buff,ms,f':taibai-bind-{buff}')
                        for buff,ms in defender if buff in (1002,1054))
        elif root==TAIBAI_FENGLEI:
            from native_taibai_mechanics import LOCAL_RULES
            from native_taibai_current_source import FENGLEI_BIND,FENGLEI_DEFENDER_MS
            specs=()
            if bind:specs+=((TAIBAI_BIND_SLOT,'bind',FENGLEI_BIND,FENGLEI_DEFENDER_MS,':taibai-fenglei-bind'),)
            if pressure:specs+=((kind,kind,None,1000*LOCAL_RULES['fenglei_suppression_seconds'],':taibai-fenglei-suppression'),)
        elif root==SHENDAO_ZHUO:
            from native_player_combat_shendao_zhuo import blind_seconds
            distance=math.dist(facts['position'][:3],relation.target_snapshot.context['position'][:3])
            specs=((kind,kind,None,round(blind_seconds(distance)*1000),':shendao-zhuo-blind'),)
        elif root==TAIBAI_POXUE:
            from native_taibai_player_poxue import SEAL_SECONDS
            specs=((kind,kind,161090,SEAL_SECONDS*1000,':taibai-poxue-seal'),)
        elif root==CHANGSHENG_BURST:
            from native_changsheng_mechanics import LOCAL_RULES
            specs=((kind,kind,None,1000*LOCAL_RULES['control_seconds'],':changsheng-burst-wuqu'),)
        elif root==CHANGSHENG_BLOOD:
            from native_changsheng_mechanics import LOCAL_RULES
            specs=((kind,kind,None,1000*LOCAL_RULES['control_seconds'],':changsheng-blood-fengling'),)
        elif root==13110001:
            from native_gaibang_zuiyin import LOCAL_RULES
            specs=((kind,kind,BUFF,round(LOCAL_RULES['control_seconds']*1000),':gaibang-zuiyin-pojun'),)
        elif root==TIANXIANG_BLOOD:
            from native_tianxiang_current_source import BLOOD_CONTROL_SECONDS
            specs=((kind,kind,BUFF,1000*BLOOD_CONTROL_SECONDS,':tianxiang-blood-wuqu'),)
        elif root==CHANGSHENG_RIGHT:
            from native_changsheng_mechanics import LOCAL_RULES
            specs=((kind,kind,None,1000*LOCAL_RULES['control_seconds'],':changsheng-right-fengling'),)
        elif root in WUDU_ATTACK_ROOTS:
            from native_player_combat_wudu import CONTROL_SECONDS
            specs=((kind,kind,None,round(CONTROL_SECONDS*1000),':wudu-player-control'),)
        elif root==CHANGSHENG_HIGH:
            from native_changsheng_mechanics import LOCAL_RULES
            high_controls=[]
            if kind is not None and facts['changsheng_high_fengling'] and facts['last_phase']:
                high_controls.append(('knockup',LOCAL_RULES['fengling_high_final_knockup_seconds']))
            if kind=='suppression':
                high_controls.append(('suppression',LOCAL_RULES['control_seconds']))
            status=state.get('status',{})
            existing=tuple(status.get(LAYERS,{}).values())
            previous=status.get('career_controls',{}).get(str(e.actor))
            if previous is not None:existing=(*existing,previous)
            specs=tuple((control,control,None,1000*seconds,':changsheng-high-'+control)
                for control,seconds in high_controls
                if not any(tuple(row['scope'])==tuple(incoming.scope)
                    and row['generation']==relation.target_snapshot.entry_id and at<row['until']
                    and (row['control']=='space_seal'
                         or row['control']==control and row['until']>=at+seconds)
                    for row in existing))
        elif root==WEIMING and relation.weiming_shadow is not None:
            from native_zhenwu_visual_resources import WEIMING_SHADOW_DEFENDER_BUFFS
            slots_by_buff={1001:(COUNTER_DOWN,'knockdown'),1004:('knockup','knockup'),
                1051:(WEIMING_HITDOWN,'bind'),1005:(PURSUIT,'suppression'),1006:(BRACE_GRAPPLE,'grapple')}
            specs=tuple((*slots_by_buff[buff],buff,ms,f':weiming-shadow-{buff}')
                        for buff,ms in WEIMING_SHADOW_DEFENDER_BUFFS[relation.weiming_shadow[0]])
        elif root==WEIMING:
            from native_player_combat_weiming import final_body_status_ms
            from native_zhenwu_visual_resources import SHANGSHAN_COUNTER_DOWN
            floating,downed=final_body_status_ms(facts)
            specs=((COUNTER_DOWN,'knockdown',SHANGSHAN_COUNTER_DOWN,downed,':weiming-final-body-down'),
                   (kind,kind,BUFF,floating,':weiming-final-body-control'))
        elif root==ROOT:
            from native_player_combat_heguang import LAST_HITUP_MS
            from native_zhenwu_visual_resources import SHANGSHAN_COUNTER_DOWN
            floating,downed=LAST_HITUP_MS
            specs=((COUNTER_DOWN,'knockdown',SHANGSHAN_COUNTER_DOWN,downed,':heguang-final-down'),
                   (kind,kind,BUFF,floating,':heguang-control'))
        elif root==SHENWEI_ARROW:
            from native_shenwei_player_armor import POJUN_CONTROL_SECONDS
            specs=((kind,kind,BUFF,POJUN_CONTROL_SECONDS*1000,':shenwei-pojun-arrow'),)
        elif kind=='knockup':
            suffix=':dafa-driver-control' if relation.driver['parent']==DAFA else ':daosheng-driver-control'
            specs=((kind,kind,BUFF,2000,suffix),)
        else:
            suffix=(':guixuan-control' if root==GUIXUAN else ':heguang-driver-control'
                    if kind=='knockdown' else ':daosheng-control')
            specs=((kind,kind,None,2000,suffix),)
        if counter is not None and counter['origin']['brace']:
            specs=(*_brace_specs(),*specs)
        for spec in specs:
            if _stage_spec(clone,state,packets,relation,incoming.scope,at,event_id,spec):slots.append(spec[0])
            else:resisted=True
        # 受方附带标记不增加控制层，1011 对真人无定身、禁招回调。
        marker_slot=PURSUIT if root==TAIBAI_FEIYAN else TAIBAI_BIND_SLOT
        if root in TAIBAI_MARKERS and (marker_slot in slots or root==TAIBAI_HUIFENG):
            cap=event_id+':huifeng-1011' if root==TAIBAI_HUIFENG else state['status'][LAYERS][marker_slot]['cap']
            for related,related_ms in defender:
                if related not in TAIBAI_MARKERS[root]:continue
                before=clone.serial
                clone.add_buff(state,e.actor,related,related_ms,packets,source=relation.source.actor,at=at)
                if clone.serial!=before:
                    row=state['buffs'][str(e.actor)][str(related)]
                    row.update(career_effect_source=root,career_effect_scope=incoming.scope,player_control_cap=cap)
    if slots:
        from native_raid_actor_protocol import build_stop
        position=transition.controller.context['wire_position']
        packets.append(build_stop(e.actor,tuple(round(v)for v in position[:3])+(position[3],),0.))
        validate_native_instances(state,e.actor)
    p=Control(_SEAL,object(),owner,e,relation,transition,incoming,copy.deepcopy(original),copy.deepcopy(plan),facts,
        proposed,copy.deepcopy(proposed),owner.store.state,copy.deepcopy(e.state),e.scope,e.generation,e.serial,
        allocator,clone.serial,base,state,tuple(incoming.scope),profile_fingerprint(e.profile),owner.c.session_nonce,
        at,tuple(slots),resisted,tuple(packets),'')
    p=replace(p,signature=_signature(p));validate(p);return p


def validate(p):
    if p is None:return True
    _sealed(p);e=p.entry
    if (p.owner.store.state is not p.before_store or p.store!=p.store_snapshot
        or e.state!=p.before_state or e.scope!=p.before_scope or e.serial!=p.before_serial
        or e.generation!=p.generation or profile_fingerprint(e.profile)!=p.profile
        or p.owner.c.active[0].entry_skills is not e or p.owner.c.session_nonce!=p.nonce):
        raise ValueError('玩家控制受方准备态改变')
    from native_player_combat_heguang import request_facts
    if p.relation.root==TAIBAI_TIANFENG:
        from native_taibai_player_tianfeng import request_facts
        facts=request_facts(p.relation,p.facts)
    elif p.relation.root==YIHUA_WUYUN:
        from native_player_combat_yihua_wuyun import request_facts
        facts=request_facts(p.relation,p.facts)
    elif p.relation.root==SHENDAO_XIAO:
        from native_player_combat_shendao_xiao import request_facts
        facts=request_facts(p.relation,p.facts)
    elif p.relation.root==SHENDAO_ZHUO:
        from native_player_combat_shendao_zhuo import request_facts
        facts=request_facts(p.relation,p.facts)
    elif p.relation.root in (TAIBAI_POXUE,TAIBAI_FENGLEI):
        from native_taibai_player_poxue import request_facts as single_facts
        facts=single_facts(p.relation,p.facts,root=p.relation.root)
    elif p.relation.root==CHANGSHENG_BURST:
        from native_player_combat_changsheng_burst import wuqu_facts
        facts=wuqu_facts(p.relation,p.facts)
    elif p.relation.root==CHANGSHENG_BLOOD:
        from native_player_combat_changsheng_blood import request_facts
        facts=request_facts(p.relation,p.facts)
    elif p.relation.root==CHANGSHENG_RIGHT:
        from native_player_combat_changsheng_right import request_facts
        facts=request_facts(p.relation,p.facts)
    elif p.relation.root==CHANGSHENG_HIGH:
        from native_player_combat_changsheng_high import request_facts
        facts=request_facts(p.relation,p.facts)
    elif p.relation.root in WUDU_ATTACK_ROOTS:
        from native_player_combat_wudu import request_facts
        facts=request_facts(p.relation,p.facts)
    else:
        facts=p.facts if p.relation.counter is not None else request_facts(p.relation,p.facts)
    if facts!=p.facts:raise ValueError('玩家控制原Request改变')
    return True


def installed(p,*,committed_store):
    if p is None:return False
    _sealed(p);e=p.entry;t=p.transition
    receipt=getattr(e,'_career_incoming_receipts',{}).get(t.receipt)
    if (committed_store is not p.store or p.owner.store.state is not p.store or p.store!=p.store_snapshot
        or e.scope!=p.scope or e.generation!=p.generation or profile_fingerprint(e.profile)!=p.profile
        or p.owner.c.active[0].entry_skills is not e or p.owner.c.session_nonce!=p.nonce
        or not receipt or receipt['token']is not t.token or receipt.get('installed')is not True
        or t.effects.token not in getattr(e,'_career_action_installed',{})
        or receipt.get('player_control_installed')):raise ValueError('玩家控制须在准确唯一 Store 与职业效果安装之后')
    if not p.slots:
        # 回风只有 1011 标记，真人受方无控制层、停步包或施法打断。
        if p.relation.root==TAIBAI_HUIFENG and p.after_serial!=p.allocator:
            if e.serial!=p.allocator:raise ValueError('回风受方 Buff 分配器续号改变')
            state=copy.deepcopy(p.state_after)
            marker=state['buffs'][str(e.actor)]['1011']
            marker['until']=e.clock()+marker['original_lifetime_literal']/1000
            e.state=apply(e.state,make(p.state_base,state))
            e.serial=p.after_serial
        receipt['player_control_installed']=True
        return False
    if e.serial!=p.allocator:raise ValueError('玩家控制 Buff 分配器续号改变')
    interrupt=_install_layers(e,p.owner,p.scope,p.state_base,p.state_after,p.after_serial,p.slots,p.at,
                              tuple(t.controller.context['wire_position']))
    receipt['player_control_installed']=True
    if interrupt is not None:e.cancel('player_'+interrupt)
    return True


def _install_layers(e,owner,scope,base,state,after_serial,slots,at,wire):
    # 慢 Store 不消耗控制时长。每条原状态从同一提交时刻独立计时。
    state=copy.deepcopy(state);now=e.clock()
    layers=state['status'][LAYERS];leases=[];interrupt=None
    for slot in slots:
        row=layers[slot];buff_id=row.get('buff_id',BUFF)
        floating=state['buffs'][str(e.actor)][str(buff_id)]if row['buff_serial'] is not None else None
        row['until']=now+(row['until']-at)
        if floating is not None:floating['until']=row['until']
        for related in TAIBAI_MARKERS.get(row['source'],()):
            marker=state['buffs'][str(e.actor)].get(str(related))
            if marker is not None and marker.get('player_control_cap')==row['cap']:
                marker['until']=now+(marker['until']-at)
        lease=Lease(_SEAL,owner,e,scope,profile_fingerprint(e.profile),owner.c.session_nonce,copy.deepcopy(row),
                    copy.deepcopy(floating),wire,'')
        leases.append((slot,replace(lease,signature=_lease_signature(lease))))
        if not _movement_only(row) and slot!=BRACE_GRAPPLE:interrupt=row['control']
    state['status']['career_controls'][str(e.actor)]=copy.deepcopy(
        max(layers.values(),key=lambda r:(r['until'],r['control']=='suppression')))
    e.state=apply(e.state,make(base,state));e.serial=after_serial
    for slot,lease in leases:setattr(e,CONTROL_ATTRS[slot],lease)
    return interrupt


def _liyuan_longzhu(state,actor,scope,now):
    from native_career_effects import POLICY as STATS_POLICY
    tag=str(actor)+':zhenwu.longzhu.external_defense'
    state.setdefault('status',{}).setdefault('career_effect_leases',{})[tag]=dict(target=actor,until=now+6,
        source=18106001,scope=scope,generation=None,modifiers={'external_defense_multiplier':.91},kind='stats',policy=STATS_POLICY)


def authorizes_liyuan_motion_state(owner,e,before,after):
    """Allow only the real Liyuan contact lease to join a pending Wuji approach."""
    from native_career_effects import POLICY as STATS_POLICY
    tag=str(e.actor)+':zhenwu.longzhu.external_defense'
    old=(before or{}).get('status',{}).get('career_effect_leases',{}).get(tag)
    new=(after or{}).get('status',{}).get('career_effect_leases',{}).get(tag)
    if new is None or old==new:return False
    restored=copy.deepcopy(after)
    if old is None:restored['status']['career_effect_leases'].pop(tag)
    else:restored['status']['career_effect_leases'][tag]=copy.deepcopy(old)
    if restored!=before:return False
    if(new.get('target')!=e.actor or new.get('source')!=18106001 or tuple(new.get('scope',()))!=e.scope
       or new.get('generation')is not None or new.get('modifiers')!={'external_defense_multiplier':.91}
       or new.get('kind')!='stats' or new.get('policy')!=STATS_POLICY
       or old is not None and (set(old)!=set(new) or any(old.get(k)!=new.get(k)for k in new if k!='until')
           or new['until']<=old['until'])):
        return False
    player=getattr(owner.c,'player_combat',None)
    if(player is None or player.host is not owner or player.entry is not e or player.blocked):return False
    contacts=player.liyuan_contacts
    return any((source.lease.token,source.entry_id,area['cast_key'])in contacts
        and contacts[source.lease.token,source.entry_id,area['cast_key']][2] is True
        and contacts[source.lease.token,source.entry_id,area['cast_key']][1]==area['until']
        for source,area in player.manager.relations.liyuan_opponents(player.lease))


def record_shouzhong_counter(owner,e,proposal,prepared):
    """把已付款的守中强化上善交给各实际敌对受方安装。"""
    player=getattr(owner.c,'player_combat',None)
    if player is None or player.entry is not e or player.host is not owner:return
    action=next((a for a in prepared.cast.batch.actions if a.get('feature')=='shangshan.array'
                 and a['kind']=='control_area'),None)
    if action is None:return
    from native_player_combat_relation import Rejected
    from native_raid_team import TeamRejected
    relations=player.manager.relations
    with relations.registry.lock:
        center=tuple(action['origin'])
        radius=action['radius_cm']
        flow=proposal['flow']
        until=e.clock()+action['seconds']
        for peer,duel,battlefield in relations.combat_opponents(player.lease):
            try:source,target=relations._pair(player.lease,peer,battlefield=battlefield is not None)
            except (Rejected,TeamRejected):continue
            if center[3]!=target.physical[3] or math.dist(center[:3],target.physical[:3])>radius:continue
            event=f'shouzhong-counter:{e.actor}:{source.scope[2]}:{prepared.cast.generation}:{flow}'
            relations.shouzhong_counters.setdefault(peer.token,{})[event]=ShouzhongCounter(duel,battlefield,player.lease,peer,
                source.key(player.lease),target.key(peer),flow,event,until,center,radius)


def poll_shouzhong_counter(player):
    relations=player.manager.relations
    queue=relations.shouzhong_counters.get(player.lease.token)
    if not queue:return []
    e=player.entry;host=player.host;now=e.clock()
    from native_player_combat_relation import Rejected
    from native_raid_team import TeamRejected
    from native_taibai_player_poxue_effects import suppresses_control_output
    packets=[]
    for event,pulse in tuple(queue.items()):
        if (now>=pulse.until or pulse.battlefield is None
            and relations.members.get(player.lease.token)!=pulse.duel):
            queue.pop(event)
            continue
        if player.blocked or player.c.fashion_youyu.blocked:continue
        try:
            if pulse.battlefield is not None and relations._battlefield(pulse.source,pulse.target)!=pulse.battlefield:
                queue.pop(event)
                continue
            source,target=relations._pair(pulse.source,pulse.target,battlefield=pulse.battlefield is not None)
            snapshot=relations._snapshot(pulse.source)
        except (Rejected,TeamRejected):continue
        if (source.key(pulse.source),target.key(pulse.target))!=(pulse.source_key,pulse.target_key):
            queue.pop(event)
            continue
        if suppresses_control_output(snapshot.state,pulse.source.actor,snapshot.context['scope'],now):
            queue.pop(event)
            continue
        sample=host._sample()
        if sample is None or sample['position'][3]!=target.physical[3]:continue
        queue.pop(event)
        position=tuple(sample['physical_position'])+(sample['position'][3],)
        if position[3]!=pulse.origin[3] or math.dist(position[:3],pulse.origin[:3])>pulse.radius:continue
        scope=(*target.scope[:3],0);state=e.fresh_state(scope)
        if (host.store.state.powers[0][0]<=0 or _immune_lease(e,state,scope,now) or superarmor(e,state,scope,now)
            or _array_ward(host,e,scope,position,now)):
            continue
        packets.extend(install_suppression(player,state,scope,tuple(sample['position']),source=pulse.source.actor,root=SHANGSHAN,
                                           flow=pulse.flow,event=pulse.event,until=pulse.until))
    if not queue:relations.shouzhong_counters.pop(player.lease.token)
    return packets


def movement_lock(player,state,scope,wire,*,control,source,root,flow,event,until):
    e=player.entry;host=player.host
    status=state.setdefault('status',{});controls=status.setdefault('career_controls',{})
    layers=status.setdefault(LAYERS,{})
    prior=controls.get(str(e.actor))
    if prior is not None and prior.get('policy')==POLICY:layers.setdefault(_slot(prior),prior)
    old=layers.get(control)
    if old is not None and old['until']>=until:return None
    row=dict(control=control,until=until,source=root,scope=scope,generation=id(e),
        source_actor=source,source_flow=flow,source_event=event,buff_serial=None,
        cap=event,native_animation_verified=False,policy=POLICY)
    layers[control]=row;controls[str(e.actor)]=copy.deepcopy(max(layers.values(),key=lambda r:r['until']))
    lease=Lease(_SEAL,host,e,scope,profile_fingerprint(e.profile),host.c.session_nonce,copy.deepcopy(row),None,wire,'')
    return replace(lease,signature=_lease_signature(lease))


def tangmen_bind_lock(player,state,scope,wire,*,source,flow,event,until):
    """禁移动、禁技能的唐门控制；入梦引的bind只禁移动，不能复用。"""
    e=player.entry;host=player.host;control='tangmen_bind'
    status=state.setdefault('status',{});controls=status.setdefault('career_controls',{})
    layers=status.setdefault(LAYERS,{})
    prior=controls.get(str(e.actor))
    if prior is not None and prior.get('policy')==POLICY:layers.setdefault(_slot(prior),prior)
    old=layers.get(control)
    if old is not None and old['until']>=until:return None
    row=dict(control=control,until=until,source=14112001,scope=scope,generation=id(e),
        source_actor=source,source_flow=flow,source_event=event,buff_serial=None,
        cap=event,native_animation_verified=False,policy=POLICY)
    layers[control]=row;controls[str(e.actor)]=copy.deepcopy(max(layers.values(),key=lambda r:r['until']))
    lease=Lease(_SEAL,host,e,scope,profile_fingerprint(e.profile),host.c.session_nonce,copy.deepcopy(row),None,wire,'')
    return replace(lease,signature=_lease_signature(lease))


def install_movement_lock(e,state,lease):
    if lease is None:return
    control=lease.row['control']
    e.state=state;e.scope=lease.scope
    setattr(e,CONTROL_ATTRS[control],lease)
    if control=='suppression':e.cancel('player_suppression')


def install_suppression(player,state,scope,wire,*,source,root,flow,event,until):
    lease=movement_lock(player,state,scope,wire,control='suppression',source=source,root=root,flow=flow,event=event,until=until)
    if lease is None:return []
    e=player.entry;install_movement_lock(e,state,lease)
    from native_raid_actor_protocol import build_stop
    return [build_stop(e.actor,tuple(round(v)for v in wire[:3])+(wire[3],),0.)]


def poll_liyuan(player):
    """由受方逐个结算已提交的敌对离渊阵。"""
    if player.blocked or player.c.fashion_youyu.blocked:return []
    from native_zhenwu_mechanics import LIYUAN_DELIVERY

    relations=player.manager.relations;e=player.entry;host=player.host
    now=e.clock();scope=(e.actor,host.map_id,host.scene,0)
    contacts=player.liyuan_contacts
    for key,(_,until,_) in tuple(contacts.items()):
        if now>=until+LIYUAN_DELIVERY:contacts.pop(key)
    for source,area in relations.liyuan_opponents(player.lease):
        key=(source.lease.token,source.entry_id,area['cast_key'])
        prior=contacts.get(key)
        if player.host._sample() is None:
            # 可见性暂缺时保留已经确认的入阵事实；不能把未知位置改写成阵外。
            continue
        inside=_liyuan_sample(player,e,source,area) is not None
        pulse=area['next_tick']
        if inside and (prior is None or not prior[2] or prior[0]!=pulse):
            state=e.fresh_state(scope);_liyuan_longzhu(state,e.actor,scope,now)
            e.scope=scope;e.state=state
        contacts[key]=(pulse,area['until'],inside)
    packets=[]
    for source,area in relations.liyuan_opponents(player.lease,'liyuan_finished'):
        key=(source.lease.token,source.entry_id,area['cast_key'])
        if key not in contacts or area['triggered']>source.observed_at:continue
        pulse,until,inside=contacts[key]
        if not inside:continue
        # 阵末交付窗口内暂缺受方位置样本时保留已确认接触，恢复后重试；
        # 有样本时才把阵外、免控等结果视为最终取消。
        if player.host._sample() is None:continue
        contacts.pop(key)
        position=_liyuan_sample(player,e,source,area)
        if position is not None:packets.extend(_finish_liyuan(player,source,area,scope,now,position))
    return packets


def _finish_liyuan(player,source,area,scope,now,position):
    e=player.entry;host=player.host
    root=18106001;state=e.fresh_state(scope)
    attacker=source.lease.actor;event=f'liyuan:{attacker}:{area["cast_key"]}'
    packets=[];clone=copy.copy(e);floating=_knockup_buff(clone,state,attacker,now,packets)
    if floating is None:return []
    floating.update(career_effect_source=root,career_effect_scope=scope,player_control_cap=event)
    row=dict(control='knockup',until=now+SECONDS,source=root,scope=scope,generation=id(e),
        source_actor=attacker,source_flow=int(area['cast_key'].rsplit(':',1)[1]),source_event=event,
        buff_serial=floating['serial'],cap=event,native_animation_verified=False,policy=POLICY)
    status=state.setdefault('status',{});controls=status.setdefault('career_controls',{})
    layers=status.setdefault(LAYERS,{})
    prior=controls.get(str(e.actor))
    if prior is not None and prior.get('policy')==POLICY:layers.setdefault(_slot(prior),prior)
    layers['knockup']=row;controls[str(e.actor)]=copy.deepcopy(max(layers.values(),key=lambda r:r['until']))
    _liyuan_longzhu(state,e.actor,scope,now)
    validate_native_instances(state,e.actor)
    from native_raid_actor_protocol import build_stop
    packets.append(build_stop(e.actor,tuple(round(v)for v in position[:3])+(position[3],),0.))
    lease=Lease(_SEAL,host,e,scope,profile_fingerprint(e.profile),host.c.session_nonce,
        copy.deepcopy(row),copy.deepcopy(floating),position,'')
    e.state=state;e.scope=scope;e.serial=clone.serial
    setattr(e,ATTR,replace(lease,signature=_lease_signature(lease)))
    e.cancel('player_knockup')
    return packets


def _row(e,state,kind):
    status=(state or{}).get('status',{})
    if LAYERS in status:return status[LAYERS].get(kind)
    row=status.get('career_controls',{}).get(str(e.actor))
    return row if row is not None and _slot(row)==kind else None


def _live_one(e,state,scope,now,attr,kind):
    row=_row(e,state,kind);p=getattr(e,attr,None)
    if not row or row.get('policy')!=POLICY or tuple(row['scope'])!=scope or now>=row['until']:
        if state is e.state and p is not None:delattr(e,attr)
        return None
    if (type(p)is not Lease or p.seal is not _SEAL or p.signature!=_lease_signature(p)or p.entry is not e
        or p.scope!=scope or e.scope!=p.scope or p.profile!=profile_fingerprint(e.profile)
        or p.owner.c.active[0].entry_skills is not e or p.owner.c.session_nonce!=p.nonce
        or not p.owner.c.scene_ready or not p.owner.active()or p.owner.store.state.powers[0][0]<=0):
        return None
    floating=state.get('buffs',{}).get(str(e.actor),{}).get(str(p.buff['id']))if p.buff is not None else None
    if row!=p.row or floating!=p.buff:
        if state is e.state:delattr(e,attr)
        return None
    return p,row


def _lives(e,state,scope,now):
    return tuple(p for kind,attr in CONTROL_ATTRS.items()
        if (p:=_live_one(e,state,scope,now,attr,kind))is not None)


def controlled(e,*,state,scope,now):return any(not _movement_only(row) for _,row in _lives(e,state,scope,now))


def airborne(e,state,scope,now):
    return _live_one(e,state,scope,now,ATTR,'knockup') is not None


def prepare_revoke(e,state,scope):
    """原生命周期草稿内清理已安装来源，不要求死亡/换诀要后的角色仍活跃。"""
    leases=tuple(p for attr in CONTROL_ATTRS.values()if(p:=getattr(e,attr,None))is not None)
    markers=[row for row in (state or {}).get('buffs',{}).get(str(e.actor),{}).values()
             if row.get('player_control_cap') and row['career_effect_scope']==scope
             and row['id'] in TAIBAI_MARKERS.get(row['career_effect_source'],())]
    if not leases and not markers:return state,(),None
    out=copy.deepcopy(state);packets=[]
    rows=out.get('status',{}).get('career_controls',{})
    layers=out.get('status',{}).get(LAYERS,{})
    buffs=out.get('buffs',{}).get(str(e.actor),{})
    from native_buff_protocol import build_buff_remove
    for marker in markers:
        packets.append(build_buff_remove(e.actor,marker['id'],marker['serial']))
        buffs.pop(str(marker['id']))
    for lease in leases:
        if (type(lease)is not Lease or lease.seal is not _SEAL or lease.signature!=_lease_signature(lease)
            or lease.entry is not e or lease.scope!=scope):
            raise ValueError('生命周期玩家控制须有本Entry原作用域的已安装凭据')
        if rows.get(str(e.actor))==lease.row:rows.pop(str(e.actor))
        slot=_slot(lease.row)
        if layers.get(slot)==lease.row:layers.pop(slot)
        if lease.buff is not None and buffs.get(str(lease.buff['id']))==lease.buff:
            buff_id=lease.buff['id']
            packets.append(build_buff_remove(e.actor,buff_id,lease.buff['serial']))
            buffs.pop(str(buff_id))
    return out,tuple(packets),leases or None


def revoked(e,leases):
    if leases is None:return False
    for lease in leases:
        slot=_slot(lease.row)
        attr=CONTROL_ATTRS[slot]
        if (type(lease)is not Lease or lease.seal is not _SEAL or lease.signature!=_lease_signature(lease)
            or lease.entry is not e or getattr(e,attr,None)is not lease
            or _row(e,e.state,slot)==lease.row
            or (e.state or{}).get('status',{}).get('career_controls',{}).get(str(e.actor))==lease.row
            or lease.buff is not None and(e.state or{}).get('buffs',{}).get(str(e.actor),{}).get(str(lease.buff['id']))==lease.buff):
            raise ValueError('原玩家控制生命周期草稿须先安装再回收凭据')
    for lease in leases:delattr(e,CONTROL_ATTRS[_slot(lease.row)])
    return True


def _covers(action,control):
    kinds=action.get('states',action.get('kinds'))
    if kinds is not None:
        return (control in kinds or control in('knockup','launch')and 'airborne'in kinds
                or control=='bind' and 'rumengyin' in kinds)
    if action['kind']=='cleanse':
        capability='usable_while_suppressed'if control=='suppression'else'usable_while_launched'
        return action.get('control')is True and action.get(capability)is True
    return action['kind']in('clear_control','cleanse_control_request','cleanse_self_control')


def _launch_companion(row):
    slot=_slot(row)
    return slot==COUNTER_DOWN or (slot==PURSUIT and row['source'] in (TAIBAI_CANGLONG,TAIBAI_TIANFENG))


def clear_action(e,action,state,context,packets):
    row=state.get('status',{}).get('career_controls',{}).get(str(e.actor))
    if (row is None or row.get('policy')!=POLICY)and not state.get('status',{}).get(LAYERS):return None
    owned=_lives(e,state,tuple(context['scope']),context.get('now',e.clock()))
    covered=[p for p in owned if _covers(action,p[1]['control'])]
    if not covered:return False
    # 1001 and 1004 applied by the same HitUp belong to the same launch while airborne.
    launches={r['source_event'] for _,r in covered if r['control'] in ('knockup','launch')}
    covered.extend(p for p in owned if p not in covered and _launch_companion(p[1])
                   and p[1]['source_event'] in launches)
    tianfeng={r['source_event'] for _,r in covered if r['source']==TAIBAI_TIANFENG}
    covered.extend(p for p in owned if p not in covered and _slot(p[1])==BRACE_RELATED
                   and p[1]['source']==TAIBAI_TIANFENG and p[1]['source_event'] in tianfeng)
    cleared_slots={_slot(r) for _,r in covered}
    from native_buff_protocol import build_buff_remove
    layers=state['status'].get(LAYERS,{})
    for lease,controlled_row in covered:
        if lease.buff is not None:
            buff_id=lease.buff['id']
            floating=state['buffs'][str(e.actor)].pop(str(buff_id))
            packets.append(build_buff_remove(e.actor,buff_id,floating['serial']))
        layers.pop(_slot(controlled_row),None)
    remaining=[r for _,r in owned if _slot(r) not in cleared_slots]
    if remaining:state['status']['career_controls'][str(e.actor)]=copy.deepcopy(max(remaining,key=lambda r:r['until']))
    else:state['status']['career_controls'].pop(str(e.actor),None)
    return True


def cast_request(c,mid,inner):
    if mid!=0x172 or not c.active:return None
    e=c.active[0].entry_skills
    if e is None:return None
    locks=_lives(e,e.state,e.scope,e.clock())
    bound=any(_movement_only(row) and _slot(row) not in (BRACE_RELATED,TAIBAI_BIND_SLOT,YULUO_GRAB_SLOT) for _,row in locks)
    owned=[(lease,row) for lease,row in locks if not _movement_only(row)]
    player=c.player_combat
    lightness_seal=player is not None and _liyuan_position(player,e,lightness=True) is not None
    from native_taibai_player_poxue_effects import denies_lightness
    poxue_lightness=denies_lightness(e.state,e.actor,e.scope,e.clock())
    from native_player_combat_changsheng_blood import denies_lightness as blood_denies_lightness
    blood_lightness=blood_denies_lightness(e.state,e.actor,e.scope,e.clock())
    if not owned and not lightness_seal and not bound and not poxue_lightness and not blood_lightness:return None
    if int.from_bytes(inner[16:24],'big')!=e.actor:return []
    from skill_protocol import decode_cast_request
    from skill_support import build_cast_failure
    request=decode_cast_request(inner);root=request['spell_id'];flow=request['request_flow']
    if any(row['control']=='blind' for _,row in owned):return [build_cast_failure(root,flow)]
    if (lightness_seal or bound or poxue_lightness or blood_lightness) and root in _lightness_roots(e.profile['id']):
        return [build_cast_failure(root,flow)]
    in_liyuan=lightness_seal and _liyuan_position(player,e) is not None
    if root==1114001 and e.handles(root) and not in_liyuan:
        launch=next((row for _,row in owned if row['source'] in (TAIBAI_CANGLONG,TAIBAI_TIANFENG)
                     and row['control']=='knockup' and row['buff_serial'] is not None),None)
        if launch and all(row['source_event']==launch['source_event'] for _,row in owned):
            return None  # 原鹰扬诀自行查1004和清除Category1原Buff。
    if any(_slot(row) in (PURSUIT,COUNTER_DOWN,BRACE_GRAPPLE,POXUE_SEAL) for _,row in owned):
        from native_career_daquying_request import SECOND_CATEGORIES,routed_second
        from native_shenbing_advanced import entry_categories
        clicked=routed_second(e,e.scope,root,flow)
        row=e.rows.get(root)
        if clicked is None and row is None:
            row=next((row for row in c.active[0].resources['rows'] if row['id']==root),None)
        if clicked is not None or row is not None:
            fixed=SECOND_CATEGORIES[clicked] if clicked is not None else entry_categories(row,fixed=True)
            categories=fixed if clicked is not None else entry_categories(row)
            first,second,third,_=fixed
            # Category2=15 is OnlyEffect. The observed leaf has no player request owner.
            if second==15:return [build_cast_failure(root,flow)]
            allowed=set()
            if first==9 or 26 in categories:
                allowed.add(POXUE_SEAL)
            if first==9 or third==10:
                allowed.add(PURSUIT)
            if first in (9,10) or (clicked or root) in COUNTER_DOWN_CATEGORY_ROOTS or {27,38}.intersection(categories):
                allowed.add(COUNTER_DOWN)
            if first==9 or (clicked or root) in BRACE_CATEGORY_ROOTS or 28 in categories:
                allowed.add(BRACE_GRAPPLE)
            owned=[p for p in owned if _slot(p[1]) not in allowed]
    if any(_slot(row)in (BRACE_GRAPPLE,POXUE_SEAL) for _,row in owned):return [build_cast_failure(root,flow)]
    if not owned and not in_liyuan:return None
    from native_career_mechanic_dispatch import Builder,module
    if root not in module(e.profile['id']).ROOTS or root not in e.profile['skills']:
        return [build_cast_failure(root,flow)]
    from native_career_mechanic_state import selected_knack
    if (e.profile['id']==8 and root==SHENDAO_ZHUO and selected_knack(e.profile,19112100)
            and all(row['control']=='suppression' for _,row in owned)):
        # 此处只检查解压制能力，随后正常起手用实际目标距离决定刀意消耗。
        return None
    if root==16112001 and c.skill_facts is not None:
        # 燕回解控预判也要等同一次离地高度回执。恢复原请求时重新核对控制。
        pending=c.skill_facts.defer_cloud_body(inner)
        if pending is not None:return pending
    try:
        from native_entry_world import snapshot
        from native_career_mechanic_facts import augment
        from native_career_cast_bridge import _resource_facts
        owner=owned[0][0].owner if owned else player.host
        facts=snapshot(owner,dict(spell=root,flow=flow,target=0,observe_only=True))
        facts=augment(owner,e,facts,root=root,flow=flow,generation=e.generation+1,phase=root)
        facts=_resource_facts(e,e.fresh_state(facts['scope']),facts,root)
        builder=Builder(e.profile,e.fresh_state(facts['scope']),facts);builder.add('cast')
        actions=[action for action in builder.finish().actions if action.get('target','self')in('self',e.actor)
            and action['kind']in('allow_controlled_cast','clear_control','cleanse_control_request','cleanse_self_control','cleanse')]
        def covered(row):
            if any(_covers(action,row['control'])for action in actions):return True
            return _launch_companion(row) and any(
                launch['control']in('knockup','launch')
                and launch['source_event']==row['source_event']
                and any(_covers(action,launch['control'])for action in actions)
                for _,launch in owned)
        if all(covered(row)for _,row in owned) and (not in_liyuan or any(
            _covers(action,'suppression')for action in actions)):return None
    except ValueError as error:
        e.emit('player_control_cast_rejected',spell=root,flow=flow,reason=str(error))
    return [build_cast_failure(root,flow)]


def movement_request(c,mid,inner):
    if mid not in(4,0xc) or not c.active:return None
    from native_player_combat_wuji_motion import movement_request as wuji_movement
    result=wuji_movement(c,mid,inner)
    if result is not None:return result
    e=c.active[0].entry_skills
    if e is None:return None
    owned=_lives(e,e.state,e.scope,e.clock())
    if mid==0xc:owned=tuple(p for p in owned if _movement_only(p[1]) or _slot(p[1]) in (PURSUIT,COUNTER_DOWN,BRACE_GRAPPLE,POXUE_SEAL,'blind','tangmen_bind'))
    player=c.player_combat
    position=_liyuan_position(player,e) if player is not None else None
    from native_zhenwu_visual_resources import PURSUIT_BIND,counter_attacker_buff,pursuit_attacker_buff
    from native_player_combat_skills import TAIBAI_FEIYAN,TAIBAI_XP,TAIBAI_YULUO,TAIBAI_YUNTAI
    from native_taibai_current_source import CANGLONG_BIND,FEIYAN_BIND,FENGLEI_BIND,JIANLV_BIND,TIANFENG_ACTOR_BIND,active_self_buff
    now=e.clock()
    rooted=(counter_attacker_buff(e,e.state,PURSUIT_BIND,e.scope,now)
            or pursuit_attacker_buff(e,e.state,PURSUIT_BIND,e.scope,now)
            or active_self_buff(e,e.state,e.scope,now,TAIBAI_XP,JIANLV_BIND)
            or active_self_buff(e,e.state,e.scope,now,TAIBAI_CANGLONG,CANGLONG_BIND)
            or active_self_buff(e,e.state,e.scope,now,TAIBAI_FENGLEI,FENGLEI_BIND)
            or active_self_buff(e,e.state,e.scope,now,TAIBAI_HUIFENG,1002)
            or active_self_buff(e,e.state,e.scope,now,TAIBAI_YUNTAI,1002)
            or active_self_buff(e,e.state,e.scope,now,TAIBAI_YULUO,1002)
            or active_self_buff(e,e.state,e.scope,now,TAIBAI_TIANFENG,TIANFENG_ACTOR_BIND)
            or active_self_buff(e,e.state,e.scope,now,TAIBAI_FEIYAN,FEIYAN_BIND))
    if not owned and position is None and not rooted:return None
    if int.from_bytes(inner[16:24],'big')!=e.actor:return []
    # 只读解析合法移动格式；不让受控请求改变真实 MovementState。
    clone=copy.copy(c.movement);clone.observe(mid,inner)
    if rooted and not owned and position is None:return []
    from native_raid_actor_protocol import build_stop
    if owned:position=max(owned,key=lambda p:p[1]['until'])[0].wire_position
    return [build_stop(e.actor,tuple(round(v)for v in position[:3])+(position[3],),0.)]
