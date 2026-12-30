"""道法、微明、道生和和光的已结算本体驱影，沿原真人双 owner 事务。"""
from dataclasses import dataclass,replace
import copy,math,struct
from native_player_combat_skills import DRIVER,WEIMING,DAOSHENG,HEGUANG,DAFA,LEAVES
from native_player_combat_phase import Source,_signature,_sha,_phase_identity,_cast_identity,_facts,quote_source
from native_career_driver_parent import _service,_remaining,_SEAL as PARENT_SEAL,Window
from native_career_mechanic_state import profile_fingerprint,selected_knack

_SEAL=object()
ACK_SECONDS=2. # LOCAL：每个已签发影子段等待受方提交的期限；不延长原两秒接管窗口。
PARENTS=(WEIMING,DAOSHENG,HEGUANG,DAFA)
BATTLEFIELD_PARENTS=(WEIMING,DAOSHENG,HEGUANG,DAFA)


def _heguang_contact_position(transfers,token,source_binding,target_binding,*,flow,generation,
                              parent_flow,parent_generation,ordinal,skill,geometry):
    from native_player_combat_transfer import TransferRejected
    contact=transfers.jobs.get(token)
    if contact is None:
        raise TransferRejected('和光破军驱影缺少原接触事务')
    transfers._check(contact)
    request=contact.request;facts=request.payload['source']['facts'];driver=request.payload['driver']
    if (contact.status!='settled' or contact.target_committed or not contact.contact_verified
        or not contact.ack.accepted or contact.ack.value.get('hit')is not True
        or request.source!=source_binding or request.target!=target_binding
        or request.payload.get('pojun_probe')is not True
        or request.key!=f'player-driver:{flow}:{generation}:{ordinal}:{target_binding.actor}:contact'
        or facts['root']!=DRIVER or facts['driver_parent_root']!=HEGUANG
        or facts['flow']!=flow or facts['generation']!=generation or facts['ordinal']!=ordinal
        or facts['driver_parent_flow']!=parent_flow or facts['driver_parent_generation']!=parent_generation
        or facts['phase']!=skill or facts['target']!=target_binding.actor
        or driver['parent']!=HEGUANG or driver['skill']!=skill or driver['ordinal']!=ordinal
        or driver['parent_flow']!=parent_flow or driver['parent_generation']!=parent_generation
        or driver['heguang_player_geometry']!=geometry):
        raise TransferRejected('和光破军驱影接触凭据与当前目标或影子段不符')
    return contact.ack.value['heguang_contact']


def window_change(service,source,request,ack):
    service.tx.validate_ack(request,ack)
    e=source.entry;s=_service(e);w=s.window if s else None
    if w is None or w.paid.root not in PARENTS:return None,()
    if(w.paid.owner is not source.owner or w.paid.entry is not e or w.paid.flow!=source.phase['flow']
       or w.paid.generation!=source.generation or w.paid.root!=source.phase['root']):
        raise ValueError('玩家本体回执与原付款窗口不符')
    specs=_remaining(w.paid,source.phase['ordinal'])if ack.accepted and not ack.value['defeat']else()
    if w.paid.root==DAFA:
        window=replace(w,phase=source.phase,ordinal=source.phase['ordinal'],specs=specs)if specs and e.clock()<w.until else None
        return (s,window,None),()
    remaining=round((ack.value['plan']['quoted_at']+2-e.clock())*1000)if ack.accepted else 0
    if not specs or remaining<=0:
        from native_buff_protocol import build_buff_remove
        from native_career_driver_parent import MARKER_INSTANCE
        return (s,None,None),(build_buff_remove(e.actor,s.marker,MARKER_INSTANCE),)if s.marker else()
    # 窗口从受方报价时点开始；迟到ACK不重新授予两秒。
    window=replace(w,phase=source.phase,ordinal=source.phase['ordinal'],specs=specs,
                   until=ack.value['plan']['quoted_at']+2)
    from native_buff_protocol import build_buff_add
    from native_career_driver_parent import MARKER_INSTANCE
    return (s,window,s.marker),(build_buff_add(e.actor,s.marker,e.actor,MARKER_INSTANCE,
                          remaining),)


def valid_window(owner,e,w):
    from native_player_combat_weiming import settled
    service=owner.c.player_combat
    if(service is None or service.closed or w.paid.root not in PARENTS or w.phase is None or w.phase.get('valid')is not True
       or not settled(owner,e,w.phase)or not w.specs):return False
    with service.manager.registry.lock:
        token=service.manager.registry.actors.get(w.target)
        if token is None:return False
        lease=service.manager.registry.peers[token].lease
        snapshot=service.manager.relations._snapshot(lease)
        return snapshot.entry_id==w.target_generation and snapshot.context['powers'][0][0]>0


def preflight_window(owner,e):
    s=_service(e)
    if s is None or not s.valid_window()or s.window.paid.root not in PARENTS:
        raise ValueError('真人驱影需要已完成受方ACK的原父技能窗口')
    _parent_marker(s.window)
    return s.window


def requires_selection(window):
    # 本体点选的角色仍用于核对身份。道法与和光破军的影击各自按前方范围结算。
    from native_player_combat_heguang import pojun_area_enabled
    paid=window.paid
    return not (paid.root==DAFA or paid.root==HEGUANG and pojun_area_enabled(paid.entry.profile))


def _parent_marker(window):
    from native_career_sequence import _get,_payload
    paid=window.paid;sequence=_get(paid.plan)
    if window.automatic:
        from native_player_combat_heguang import POJUN_REPLACEMENT
        from native_career_driver_parent import _remaining
        if (paid.root!=HEGUANG or sequence.plan.get('ack_spell')!=POJUN_REPLACEMENT
            or sequence.payload_sha256!=_payload(sequence) or window.ordinal!=0
            or window.specs!=_remaining(paid,0)):
            raise ValueError('破军自动分身必须属于已付款的原替换技能')
        return 0,sequence.payload_sha256
    phase_source=window.phase['career_sequence']
    if(sequence is not phase_source.sequence or sequence.payload_sha256!=_payload(sequence)):
        raise ValueError('真人驱影冲盈标记必须属于原已付款密封父序列')
    if paid.root==WEIMING:
        if paid.plan['original_manual_chain']!=sequence.plan['original_manual_chain']:
            raise ValueError('真人驱影微明手动阶段身份改变')
        return sequence.plan['original_manual_chain']
    if paid.root==DAFA:
        if (window.phase['skill']not in LEAVES[DAFA] or window.ordinal!=1
            or len(window.specs)!=1 or window.specs[0].leaf!=18101501):
            raise ValueError('道法驱影必须来自已付款的原三连击之一')
        return window.phase['skill'],sequence.payload_sha256
    if paid.root==HEGUANG:
        from native_career_driver_parent import heguang_shadow_row
        stage=sequence.plan['stages'][window.ordinal-1]
        row=heguang_shadow_row(paid)
        if window.phase['skill']!=HEGUANG or stage['skill']!=HEGUANG or any(
            spec.leaf!=HEGUANG or spec.row!=row for spec in window.specs):
            raise ValueError('和光驱影必须来自原已付款本体技能行')
        return window.ordinal,sequence.payload_sha256
    from native_player_combat_daosheng import FLAG
    if(paid.root!=DAOSHENG or len(sequence.plan['stages'])!=1 or len(window.specs)!=1
       or window.specs[0].leaf!=DAOSHENG or window.phase['root']!=DAOSHENG
       or window.phase['ordinal']!=1 or window.specs[0].row!=sequence.plan['stages'][0]['row']):
        raise ValueError('道生驱影必须来自原已付款唯一主击系数')
    return dict(daosheng_empowered=sequence.plan.get(FLAG)is True,sequence_sha256=sequence.payload_sha256)


def authority(service,permit,*,target,flow,snapshot,target_snapshot,battlefield=False):
    """关系签发只接本owner真实窗口或当前pending影子job，绝不信任客户端leaf。"""
    e=service.entry;s=_service(e)
    if type(permit)is Window:
        if(permit.seal is not PARENT_SEAL or permit is not preflight_window(service.host,e)
           or permit.target!=target or permit.target_generation!=target_snapshot.entry_id):
            raise ValueError('真人驱影原付款窗口改变')
        if battlefield and permit.paid.root not in BATTLEFIELD_PARENTS:
            raise ValueError('该父技能的驱影尚未接入枭野决战')
        return None
    a,job=permit
    from native_player_combat_heguang_driver_area import AREA
    w=a['window'];parent=w.paid.root
    if battlefield and parent not in BATTLEFIELD_PARENTS:
        raise ValueError('该父技能的驱影尚未接入枭野决战')
    binding=(target_snapshot.lease.token,target_snapshot.entry_id)
    selected_player=(w.target>>48)&15==1
    selected_binding=w.target==target and a.get('player_binding')==binding
    if parent==HEGUANG:
        from native_player_combat_relation import Rejected
        requires_anchor=selected_player and (not battlefield or w.target==target)
        if a.get('area_peer')!=binding or requires_anchor and not selected_binding:
            raise Rejected('和光驱影抽中的对手身份已改变')
    elif parent==DAFA and battlefield:
        from native_player_combat_relation import Rejected
        if w.target!=0 or a.get('area_peer')!=binding or target_snapshot.context['powers'][0][0]<=0:
            raise Rejected('道法驱影原范围敌对角色已改变')
    elif not (selected_binding if selected_player else parent==DAFA and a.get('area_peer')==binding):
        raise ValueError('真人驱影目标必须是本次原影子阶段的授权对手')
    area=a['pending'].get(AREA) if a.get('pending') is not None else None
    if(s is None or s.active is not a or a['owner']is not service.host or a['pending']is not job
       or s.issued.get(job['raw'])is not job or parent not in PARENTS
       or a['flow']!=flow or e.generation!=a['generation']
       or e.cancellation_serial!=a['cancellation']
       or e.scope!=a['scope']or profile_fingerprint(e.profile)!=a['profile']
       or job['ordinal']!=a['index']+1 or job['spec']is not a['window'].specs[a['index']]
       or area is not None and (not area['remaining'] or area['remaining'][0].lease.actor!=target
           or area['remaining'][0].lease.token!=target_snapshot.lease.token
           or area['remaining'][0].entry_id!=target_snapshot.entry_id)):
        raise ValueError('真人驱影必须是本owner已付款的当前唯一影子段')
    marker=_parent_marker(a['window'])
    contact=None
    if parent==DAFA:
        from native_career_driver_parent import dafa_front
        if not dafa_front(a['shadow_position'],target_snapshot.context['position'],a['direction']):
            from native_player_combat_relation import Rejected
            raise Rejected('道法驱影对手不在影子前方范围')
    if parent==HEGUANG:
        from native_career_driver_parent import heguang_near
        from native_player_combat_heguang_driver_area import AREA,contains
        if area is not None:
            if area['applying']:
                _,token=area['contacts'][target]
                target_binding=service.manager.transfers.bindings.get(target_snapshot.lease.token)
                if target_binding is None:raise Rejected('和光破军原接触目标生命周期已改变')
                contact=_heguang_contact_position(service.manager.transfers,token,service.tx.binding,target_binding,
                    flow=flow,generation=a['generation'],parent_flow=w.paid.flow,parent_generation=w.paid.generation,
                    ordinal=job['ordinal'],skill=job['spec'].leaf,geometry=area['geometry'])
                if contact[2]!=target_snapshot.generation:
                    raise Rejected('和光破军原接触目标代次已改变')
            if not contains(area['geometry'],contact[0] if contact is not None else target_snapshot.context['position']):
                raise Rejected('和光破军驱影对手已离开本段影子前方剑气范围')
        elif not heguang_near(a['center'],target_snapshot.context['position']):
            raise Rejected('和光驱影对手不在选定目标周围')
    result=dict(parent=parent,skill=job['spec'].leaf,ordinal=job['ordinal'],
        origin=tuple(a['shadow_position']),body_position=tuple(snapshot.context['position']),
        phase='LOCAL-driver:'+str(job['ordinal']),count=len(a['window'].specs),parent_flow=a['window'].paid.flow,
        parent_generation=a['window'].paid.generation,
        **(dict(daosheng=marker)if parent==DAOSHENG else dict(direction=a['direction'])if parent==DAFA else
           dict(center=a['center'],anchor=w.target,
                **(dict(heguang_player_geometry=job[AREA]['geometry'],
                       heguang_player_count=job[AREA]['player_count'],
                       heguang_target_count=job[AREA]['target_count'],
                       heguang_damage_count=job[AREA]['damage_count'])if AREA in job else{}))if parent==HEGUANG else{}))
    if parent==WEIMING and job['ordinal']==1 and not selected_knack(e.profile,18112200):
        # 18102001 接管时清除目标原有的 1057。地形回包期间的新标记不能随之清除。
        paid_target=service.host.casts[(DRIVER,flow)]['player_relation'].target_snapshot
        escape=paid_target.state['buffs'].get(str(target),{}).get('1057')
        if escape is not None:result['weiming_clear_serial']=escape['serial']
    if contact is not None:
        result.update(heguang_contact=token,
                      heguang_contact_position=contact[0],heguang_contact_wire_position=contact[1])
    return result


@dataclass(frozen=True)
class DriverSource(Source):
    active:object;job:object;body_position:tuple;active_stamp:str;spec_stamp:str


def _active_stamp(a):
    w=a['window']
    return _sha((id(w),id(w.paid),w.target,w.target_generation,w.paid.root,w.paid.flow,
        a['flow'],a['generation'],a['scope'],a['profile'],a['index'],a['direction'],a['shadow_position'],a['shadow_wire'],a['receipt'],
        a.get('player_binding'),a.get('area_peer'),a['cancellation'],a['center'],_parent_marker(w)))


def weiming_target(entry,relation,state):
    from native_player_combat_transfer import TransferRejected
    from native_buff_protocol import build_buff_remove
    # 仅已核验的微明傀儡续段走原 180201 分支。手动连段和冲盈合击各有自己的条件。
    now=entry.clock()
    if entry.members(relation.source_snapshot.state,relation.source.actor,'ID',181407,now):
        raise TransferRejected('微明驱影已被无迹打断')
    if entry.members(state,entry.actor,'ID',161140,now):
        raise TransferRejected('目标状态161140阻止微明驱影续击')
    rows=state['buffs'].get(str(entry.actor),{})
    escape=rows.get('1057')
    if escape is None or escape['until']<=now:return ()
    if escape['serial']!=relation.driver.get('weiming_clear_serial'):
        raise TransferRejected('目标脱离阻止微明驱影续击')
    del rows['1057']
    return (build_buff_remove(entry.actor,1057,escape['serial']),) if escape['native'] else ()


def _driver_signature(s):
    return _sha((_signature(s),id(s.active),id(s.job),s.body_position,s.active_stamp,s.spec_stamp))


def request_facts(relation,facts):
    if relation.root!=DRIVER or relation.driver is None or relation.driver['parent'] not in(DAOSHENG,HEGUANG,DAFA):return None
    job=relation.service._reservation(relation);metadata=relation.driver
    if(_sha(facts)!=_sha(job.request.payload['source']['facts'])
       or facts['root']!=DRIVER or facts['phase']!=metadata['skill']or facts['ordinal']!=metadata['ordinal']
       or facts['flow']!=relation.flow or facts['generation']!=relation.source_snapshot.generation
       or facts['driver_parent_root']!=metadata['parent']or facts['driver_parent_flow']!=metadata['parent_flow']
       or facts['driver_parent_generation']!=metadata['parent_generation']
       or facts['target']!=relation.target.actor or facts['last_phase']is not(metadata['ordinal']==metadata['count'])):
        raise ValueError('驱影事实必须绑定原Request及已付款父技能')
    if metadata['parent']==DAOSHENG and (facts['daosheng_driver_source']!=metadata['daosheng']
        or facts['daosheng_driver_battlefield']!=relation.battlefield_facts
        or facts['ordinal']!=1 or facts['last_phase']is not True):
        raise ValueError('道生驱影必须绑定原唯一影子段')
    if metadata['parent']==DAFA and facts['driver_direction']!=metadata['direction']:
        raise ValueError('道法驱影朝向与原付款请求不符')
    if 'heguang_player_geometry' in metadata:
        from native_player_combat_heguang_driver_area import contains
        from native_player_combat_transfer import TransferRejected
        request=job.request;contact_token=metadata.get('heguang_contact')
        if contact_token is not None:
            if request.payload.get('pojun_apply')!=contact_token:
                raise TransferRejected('和光破军驱影申请与已确认接触不符')
            contact_position,contact_wire,target_generation,duel,battlefield=_heguang_contact_position(
                relation.service.transfers,contact_token,request.source,request.target,
                flow=facts['flow'],generation=facts['generation'],
                parent_flow=metadata['parent_flow'],parent_generation=metadata['parent_generation'],
                ordinal=metadata['ordinal'],skill=metadata['skill'],geometry=metadata['heguang_player_geometry'])
            if (facts['target_position']!=contact_position or metadata['heguang_contact_position']!=contact_position
                or facts['target_wire_position']!=contact_wire or metadata['heguang_contact_wire_position']!=contact_wire
                or relation.target_snapshot.generation!=target_generation
                or (relation.duel,relation.battlefield_facts)!=(duel,battlefield)):
                raise TransferRejected('和光破军驱影没有沿用原接触目标姿态')
        else:
            if request.payload.get('pojun_apply') is not None:
                raise TransferRejected('和光破军驱影申请缺少原接触凭据')
            contact_position=tuple(relation.target_snapshot.context['position'])
        if (not contains(metadata['heguang_player_geometry'],contact_position)
            or facts['target_player_count']!=metadata['heguang_player_count']
            or facts['target_player_count']!=request.payload['source']['facts']['target_player_count']
            or facts['target_count']!=metadata['heguang_target_count']
            or facts['heguang_damage_count']!=metadata['heguang_damage_count']):
            raise TransferRejected('和光破军驱影对手已离开本段影子前方剑气范围')
    return facts


def prepare(service,a,job,relation):
    e=service.entry;owner=service.host;metadata=relation.driver
    context=service.context(DRIVER,a['flow'],relation.target.actor)
    context['position']=metadata['origin'];powers=copy.deepcopy(context['powers'])
    distance=math.dist(context['position'][:3],context['target_position'][:3]);now=e.clock()
    facts=_facts(e,context,powers,a['flow'],a['generation'],job['ordinal'],distance,now,DRIVER,job['spec'].leaf)
    facts.update(driver_parent_root=metadata['parent'],driver_parent_flow=metadata['parent_flow'],
        driver_parent_generation=metadata['parent_generation'],shadow_hit=True,actual_skill_id=job['spec'].leaf,
        last_phase=job['ordinal']==len(a['window'].specs))
    if metadata['parent']==HEGUANG and 'heguang_player_area' in job:
        from native_player_combat_heguang_driver_area import POLICY
        player_count=metadata['heguang_player_count']
        facts.update(target_count=metadata['heguang_target_count'],target_player_count=player_count,player_target_count=player_count,
            heguang_damage_count=metadata['heguang_damage_count'],
            target_wire_position=tuple(metadata.get('heguang_contact_wire_position',
                relation.target_snapshot.context['wire_position'])),
            heguang_player_count_policy=POLICY)
        if 'heguang_contact_position' in metadata:
            context['target_position']=metadata['heguang_contact_position']
            distance=math.dist(context['position'][:3],context['target_position'][:3])
            facts['target_position']=tuple(context['target_position'])
            facts.update(distance=distance,distance_cm=distance,attack_distance=distance)
    mark=_parent_marker(a['window'])
    if metadata['parent']==WEIMING:
        facts.update(manual_combo_key=mark['combo_key'],zhenwu_empowered_combo=mark['zhenwu_empowered'])
    elif metadata['parent']==DAOSHENG:
        facts.update(daosheng_driver_source=copy.deepcopy(mark),daosheng_driver_duel=relation.duel,
                     daosheng_driver_battlefield=relation.battlefield_facts)
    elif metadata['parent']==DAFA:
        facts['driver_direction']=metadata['direction']
    state=e.fresh_state(context['scope']);modifiers=quote_source(e.profile,state,facts)
    if metadata['parent']==HEGUANG and 'heguang_player_area' in job:
        from native_player_combat_heguang import pojun_area_multiplier
        modifiers=replace(modifiers,damage_factor=modifiers.damage_factor*pojun_area_multiplier(facts['heguang_damage_count']))
    from native_dungeon_damage import player_from_profile
    caster=player_from_profile(e.profile,e.actor,hp=powers[0],dingli=powers[3],position=facts['position'])
    caster=e.modify_combatant(caster,context=facts)
    caster=replace(caster,attack_source_actor=0,learned_skills=tuple(set(caster.learned_skills)|{job['spec'].leaf}),
                   skill_catalog=copy.deepcopy(job['spec'].catalog))
    phase=dict(root=DRIVER,skill=job['spec'].leaf,flow=a['flow'],generation=a['generation'],
        ordinal=job['ordinal'],kind='driver',last=facts['last_phase'],valid=True,
        expires=(job['heguang_player_area']['deadline'] if 'heguang_player_area' in job else
                 job['daofa_deadline'] if 'daofa_targets' in job else now+ACK_SECONDS),done=False)
    cast=owner.casts[(a['window'].paid.root if a['window'].automatic else DRIVER,a['flow'])]
    result=DriverSource(_SEAL,owner,e,phase,cast,owner.store.state,context['scope'],copy.deepcopy(e.state),powers,
        _sha(e.profile),e.serial,e.generation,facts,copy.deepcopy(job['spec'].row),caster,modifiers,None,
        _phase_identity(phase),_cast_identity(cast),'',a,job,metadata['body_position'],_active_stamp(a),_sha(job['spec']))
    result=replace(result,signature=_driver_signature(result));validate(result)
    return result


def validate(source,*,stage='prepare'):
    s=source
    if type(s)is not DriverSource or s.seal is not _SEAL or s.signature!=_driver_signature(s):
        raise ValueError('真人影子段源提案已改变')
    e=s.entry;owner=s.owner;a=s.active;job=s.job;service=_service(e)
    automatic=a['window'].automatic
    cast_key=(a['window'].paid.root if automatic else DRIVER,a['flow'])
    generation=s.cast.get('entry_generation') if automatic else s.cast.get('dedicated_generation')
    if automatic and s.cast.get('entry_controller')!=id(e):raise ValueError('自动分身原本体付款所有者改变')
    if(stage not in('prepare','settle')or service is None or service.active is not a
       or a['pending']is not job or service.issued.get(job['raw'])is not job
       or owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile or not owner.active()
       or getattr(e,'_career_cast_owner',None)is not owner or owner.casts.get(cast_key)is not s.cast
       or s.cast.get('charged')is not True or generation!=e.generation
       or s.phase['done']or _phase_identity(s.phase)!=s.phase_identity or _cast_identity(s.cast)!=s.cast_identity
       or owner.store.state is not s.store or e.state!=s.before_state or _sha(e.profile)!=s.profile
       or e.serial!=s.serial or e.generation!=s.generation or e.scope!=s.scope
       or e.cancellation_serial!=a['cancellation']
       or _active_stamp(a)!=s.active_stamp or _sha(job['spec'])!=s.spec_stamp):
        raise ValueError('真人影子段源状态、窗口或当前段已改变')
    powers=dict(owner.c.active[1].bag.effect_handler.powers);powers.update(owner.store.state.powers)
    if powers!=s.before_powers or powers[0][0]<=0:raise ValueError('真人影子段源资源改变')
    if 'area_npc_receipt'in job and job['area_npc_receipt'] not in owner.state['receipts']:
        raise ValueError('范围驱影须保留同一段的 NPC 回执')
    if stage=='prepare':
        sample=owner._sample()
        if(sample is None or tuple(sample['physical_position'])+(sample['position'][3],)!=s.body_position
           or e.clock()>=s.phase['expires']):raise ValueError('真人影子段本体姿态或期限失效')
    from native_player_combat_phase import _validate_target_facts
    _validate_target_facts(s,s.facts)
    return True


def area_peers(service,a):
    """参与本次原驱影范围选择的真实对手。"""
    if service is None:
        return ()
    from native_career_driver_parent import dafa_front
    from native_player_combat_relation import Rejected
    from native_raid_team import TeamRejected

    relations=service.manager.relations
    with service.manager.registry.lock:
        window=a['window']
        selected_player=(window.target>>48)&15==1
        opponents=relations.combat_opponents(service.lease)
        duel_peer=next((peer for peer,duel,_ in opponents if duel is not None),None)
        if duel_peer is not None:
            if selected_player and window.target!=duel_peer.actor:return ()
            peers=((duel_peer,None),)
        elif window.paid.root in (HEGUANG,DAFA):
            peers=tuple((peer,side)for peer,_,side in opponents)
        else:return ()
        if not peers or not service.c.fashion_youyu.publish_current():return ()
        candidates=[]
        for peer,side in peers:
            battlefield=side is not None
            try:
                a_view,b_view=relations._pair(service.lease,peer,battlefield=battlefield)
                if battlefield and relations._battlefield(service.lease,peer,a_view,b_view)!=side:continue
                view=relations._snapshot(peer)
            except (Rejected,TeamRejected):
                continue
            if window.paid.root==HEGUANG:
                if (view.context['powers'][0][0]<=0 or selected_player and window.target==peer.actor
                        and a.get('player_binding')!=(peer.token,view.entry_id)):
                    continue
            elif (battlefield and view.context['powers'][0][0]<=0
                  or not dafa_front(a['shadow_position'],view.context['position'],a['direction'])):
                continue
            candidates.append(view)
        return tuple(candidates)


def accept(service,a,job,*,peer=None):
    from native_player_combat_service import _encode_source
    if 'player_request'in job:return []
    from native_player_combat_heguang_driver_area import AREA
    area=job.get(AREA)
    target=a['window'].target if peer is None else peer.lease.actor
    contact=None
    if area is not None:
        if area['applying']:
            contact=area['contacts'][target][1]
            service.host.rng.setstate(service.manager.transfers.jobs[contact].request.payload['rng'])
        else:
            service.host.rng.setstate(area['rng'])
    service.c.fashion_youyu.publish_current()
    if peer is not None:a['area_peer']=(peer.lease.token,peer.entry_id)
    relation=service.manager.relations.authorize(service.lease,target,root=DRIVER,flow=a['flow'],
        driver=(a,job),driver_owner=service,requires_selection=requires_selection(a['window']))
    previous=service.relations.get(target)
    if previous is not None:service.manager.relations.grants.pop(previous.token,None)
    service.relations[target]=relation
    source=prepare(service,a,job,relation)
    key=f"player-driver:{a['flow']}:{a['generation']}:{job['ordinal']}"
    if 'daofa_targets' in job or AREA in job:key+=f':{target}'
    if area is not None:key+=(':apply' if area['applying'] else ':contact')
    payload=dict(relation=relation.token,source_snapshot=relation.source_snapshot.signature,
        source=_encode_source(source),driver=copy.deepcopy(relation.driver),rng=service.host.rng.getstate(),key=key)
    if contact is not None:
        payload['pojun_apply']=contact
    elif area is not None:
        payload['pojun_probe']=True
    service.sources[key]=source;service.raw[key]=job['raw']
    try:token=service.tx.submit(key,relation.target,payload,deadline=source.phase['expires'])
    except Exception:
        service.sources.pop(key);service.raw.pop(key);service.manager.relations.grants.pop(relation.token,None);raise
    job['player_request']=token
    return []


def resume_daofa(service,a,job):
    from native_player_combat_relation import Rejected
    from native_player_combat_transfer import TransferRejected
    from native_raid_team import TeamRejected
    from native_career_driver_parent import _finish_stage

    if service.tx.blocked:return []
    e=service.entry
    while job['daofa_targets'] and e.clock()<job['daofa_deadline']:
        peer=job['daofa_targets'][0]
        try:
            return accept(service,a,job,peer=peer)
        except (Rejected,TransferRejected,TeamRejected) as error:
            if str(error) in ('目标正在结算自己的已付款主击','先处理本owner已收到的玩家命中'):
                return []
            service.host.emit('career_driver_player_rejected',reason=str(error))
            job['daofa_targets']=job['daofa_targets'][1:]
    _finish_stage(_service(e),a,job,e.clock())
    return []


def visuals(source,target_facts):
    # 使用受方实际报价时的位置；逻辑影子位置随成功ACK安装。
    from types import SimpleNamespace
    from native_zhenwu_driver_visuals import stage_packets
    a=source.active;draft=dict(a);position=target_facts['target_position']
    if source.job.get('area_npc_receipt') is not None:return (),draft
    wire=target_facts['target_wire_position']
    target=SimpleNamespace(actor=source.facts['target'],physical=position,wire=wire)
    packets=stage_packets(source.entry,draft,source.job,(target,))
    return tuple(packets),draft


def install(service,source,ack,visual):
    s=_service(source.entry);a=source.active;job=source.job
    source.phase['done']=True
    if 'heguang_player_area' in job:
        if not source.job['heguang_player_area']['applying']:
            return
        from native_player_combat_heguang_driver_area import install as install_area
        install_area(source,ack)
        service.host.rng.setstate(source.job['heguang_player_area']['rng_after_npc'])
        return
    if 'daofa_targets' in job:
        job.pop('player_request')
        job['daofa_targets']=job['daofa_targets'][1:]
        return
    if not ack.accepted and a['window'].paid.root==HEGUANG:
        # 这一斩已经抽到真人，对手在提交前离开时按空斩继续原段序。
        job.pop('player_request');job['heguang_whiff']=True;job['retry_at']=source.entry.clock()
        return
    s.issued[job['raw']]=dict(done=True,raw=job['raw'])
    while len(s.issued)>512:s.issued.pop(next(iter(s.issued)))
    if not ack.accepted:s.active=None;return
    a['shadow_position']=visual['shadow_position'];a['shadow_wire']=visual['shadow_wire']
    if a['window'].paid.root==HEGUANG and source.facts['target']==a['window'].target:
        a['center']=tuple(ack.value['target_facts']['target_position'])
    a['index']+=1;a['pending']=None
    delay=a['window'].specs[a['index']].delay/1000 if a['index']<len(a['window'].specs)else 0
    a['next_at']=ack.value['plan']['quoted_at']+job['spec'].hold+delay
    service.host.emit('career_driver_parent_phase_committed',parent=a['window'].paid.root,flow=a['flow'],
        ordinal=job['ordinal'],damage=ack.value['plan']['damage'],targets=[source.facts['target']],
        policy='LOCAL player receiver Store/ACK original paid parent shadow stage')


def feedback(raw):
    raw=bytearray(raw);struct.pack_into('>H',raw,35+8*raw[32],0)
    return bytes(raw)
