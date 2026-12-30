"""微明真实手动子段：原回调和位移先准备，受方确认后记录命中收益。"""
from contextvars import ContextVar
import copy,hashlib,pickle
from functools import lru_cache
from native_player_combat_skills import WEIMING,LEAVES,check

EMPOWERED='zhenwu_empowered_weiming'
ORIGINAL_ROOT=18104001
NATIVE='zhenwu_native_weiming'
WUJI_RANGE_AT='wuji_weiming_range_at'
WUJI_RANGE_CM=200
WIRE_STAGES=(18104101,18104201,18104301,18104401,18104501)
STAGE_GCD_MS=(1130,1000,730,1630,1500)
STAGE_WINDOW_MS=(1630,1500,1230,2130,1500)  # Last stage is terminal, retain only its GCD.
FINAL_BODY_STATUS_MS={False:(1100,2400),True:(1000,2000)}  # Decorator 4 / 5005: 1004 and 1001.

_request=ContextVar('zhenwu_native_weiming_request',default=None)


def final_body_status_ms(facts):
    native=facts.get(NATIVE)
    if (type(native) is bool and facts.get('root')==WEIMING and facts.get('phase')==LEAVES[WEIMING][-1]
        and facts.get('ordinal')==len(WIRE_STAGES) and facts.get('last_phase') is True):
        return FINAL_BODY_STATUS_MS[native]
    return None


def native_combo(entry,scope):
    from native_changsheng_five_source import ATTR
    from native_career_manual_groups import _marker
    source=getattr(entry,ATTR,{}).get(WEIMING)
    if (source is not None and source.generation==entry.generation and source.scope==scope
        and entry.clock()<source.until and _marker(source).get(NATIVE) is True
        and any(p['valid'] and p['generation']==source.generation and p['root']==WEIMING
                for p in entry.issued.values())):
        return source
    return None


def _admission(entry,scope):
    from native_career_manual_groups import _source
    from native_zhenwu_self_request import armed_marker
    source=native_combo(entry,scope)
    if source is not None:
        return source if _source(entry,WEIMING,{'scope':scope}) is source else None
    if _source(entry,WEIMING,{'scope':scope}) is not None:return None
    return armed_marker(entry,scope)


def dispatch(coordinator,mid,raw,normal):
    if mid!=0x172 or len(raw)<36 or int.from_bytes(raw[32:36],'big')!=ORIGINAL_ROOT:
        return normal(mid,raw)
    from skill_protocol import decode_cast_request
    from skill_support import build_cast_failure
    flow=decode_cast_request(raw)['request_flow']
    entry=coordinator.active[0].entry_skills if coordinator.active else None
    if (entry is None or coordinator.profile is not entry.profile or entry.profile['id']!=0
        or entry.profile.get('_description_semantics_enabled') is not True or not entry.handles(WEIMING)
        or int.from_bytes(raw[16:24],'big')!=entry.actor or not coordinator.scene_ready):
        return [build_cast_failure(ORIGINAL_ROOT,flow)]
    scope=entry.scope
    if scope is None or scope[:3]!=(entry.actor,coordinator.npcs.map_id,coordinator.npcs.scene):
        return [build_cast_failure(ORIGINAL_ROOT,flow)]
    if (WEIMING,flow) in entry.seen:return []
    proof=_admission(entry,scope)
    if proof is None:return [build_cast_failure(ORIGINAL_ROOT,flow)]
    token=_request.set((entry,scope,flow,proof,raw))
    try:
        packets=normal(mid,raw[:32]+WEIMING.to_bytes(4,'big')+raw[36:])
    finally:
        _request.reset(token)
    entry.emit('zhenwu_original_weiming_request',spell=ORIGINAL_ROOT,flow=flow,
               request_sha256=hashlib.sha256(raw).hexdigest())
    if packets is None:return None
    return [packet[:12]+ORIGINAL_ROOT.to_bytes(4,'big')+packet[16:]
        if len(packet)==22 and int.from_bytes(packet[4:8],'big')==0x17d
        and int.from_bytes(packet[12:16],'big')==WEIMING and int.from_bytes(packet[16:18],'big')==flow
        else packet for packet in packets]


def cloud_body_input(entry,scope,flow,inner):
    request=_request.get()
    if request is not None and request[:3]==(entry,scope,flow):
        return request[4]
    return inner


def routed(entry,scope,flow):
    proof=_request.get()
    if proof is None or proof[:3]!=(entry,scope,flow):return False
    if _admission(entry,scope)!=proof[3]:
        raise ValueError('冲盈·微明的原付款来源已失效')
    return True


def project_empowered(row):
    index=LEAVES[WEIMING].index(row['id'])
    # Stock SkillLogicalZW 18104101–18104501. The first hit has its own short reach.
    row['selection'].update(distanceMin=0,distanceMax=250 if index==0 else 450,heightMax=300)
    return row


def _cell(name,*values):
    return dict(operation_name=name,arguments=[dict(value=value) for value in values])


def native_body(row):
    index=LEAVES[WEIMING].index(row['id'])
    functions=row['functions']
    if index==0:
        guards=[]
        logic=[dict(conditions=[],operations=[_cell('ClearBuff','1','All','EventTarget','ID','161140')])]
    else:
        guards=[dict(conditions=[_cell('IsHaveBuff','EventTarget','ID','161140',
                                      'Stack','1','Source','All','>=','0','True')],
                     operations=[_cell('BlockEvent','All')])]
        logic=[]
    if index<4:
        logic.append(dict(conditions=[_cell('IsHaveBuff','EventSource','ID','180121',
                                            'Stack','1','Source','All','>=','0','True')],
                          operations=[_cell('AddBuff','EventSource','EventSource','180121',
                              str(STAGE_WINDOW_MS[index]),'1','0','1','None')]))
    functions['NeedsStatusFunc']=dict(frames=guards)
    functions['LogicFunc']=dict(frames=logic)
    return row


def project_native_stage(e,stage,plan,context,index):
    shadow=e._career_cast_owner.c.shadow
    if not shadow or not shadow.created or shadow.owner!=e.actor or shadow.bindings[0][:2]!=(0,shadow.actor):
        raise ValueError('冲盈·微明缺少本场原傀儡槽 0')
    from native_puppet_protocol import build_puppet_turn
    plan['ack_spell']=ORIGINAL_ROOT
    if index==0:
        placement=(shadow.actor,tuple(context['position']))
    else:
        previous=native_combo(e,context['scope'])
        placement=previous.sequence.plan['stages'][0]['weiming_shadow']
    stage.update(wire_skill=WIRE_STAGES[index],wire_cooperator=True,hold=STAGE_GCD_MS[index]/1000,
                 weiming_shadow=placement)
    native_body(stage['row'])
    if index==0:plan['packets'].append(shadow.place((0,),context['wire_position']))
    plan['packets'].append(build_puppet_turn(shadow.actor,plan['direction']))


def wuji_range_active(profile,state,at):
    from native_career_mechanic_state import selected_knack
    from native_zhenwu_mechanics import WUJI_WEIMING_RANGE_STATUS
    lease=state.get('career_semantics',{}).get('0',{}).get('statuses',{}).get(WUJI_WEIMING_RANGE_STATUS)
    return bool(lease and lease['source']==18114001 and lease['started']<=at<lease['until']
                and selected_knack(profile,18114100))


def extend_wuji_range(row):
    row['selection']['distanceMax']+=WUJI_RANGE_CM


def preview_row(e,context):
    from native_career_manual_groups import empowered_next
    leaf=empowered_next(e,context)
    row=(project_empowered(e.stage_row(WEIMING,leaf)) if leaf is not None
         else e.stage_row(WEIMING,LEAVES[WEIMING][0]))
    scope=context['scope']
    if wuji_range_active(e.profile,e.fresh_state(scope),e.clock()):
        extend_wuji_range(row)
    return row


@lru_cache(maxsize=8)
def _reader(profile):
    from native_entry_skills import EntrySkills
    return EntrySkills(1,pickle.loads(profile))


def reader(profile,actor,clock):
    # 仅缓存完整资料对应的原资源解释器；每次回调使用独立壳和当前时钟。
    # 没有远端Entry引用、状态、已学习授权或跨请求的命中报价缓存。
    result=copy.copy(_reader(pickle.dumps(profile,protocol=5)))
    result.actor=actor;result.clock=clock
    return result


def _rows(row):
    """第一段两个目标清Buff交给受方，其余原操作由源方执行。"""
    own=copy.deepcopy(row);remote=copy.deepcopy(row)
    for name,value in row['functions'].items():
        for i,frame in enumerate(value['frames']):
            source_ops=[];target_ops=[]
            for op in frame['operations']:
                args=[a['value']for a in op['arguments']]
                if 'EventTarget'in args:
                    if(row['id']!=18103101 or name!='LogicFunc' or op['operation_name']!='ClearBuff'
                       or args not in(['1','All','EventTarget','ID','161140'],['1','All','EventTarget','ID','1057'])):
                        raise ValueError('微明原子段出现尚无受方消费者的目标操作')
                    target_ops.append(op)
                else:source_ops.append(op)
            own['functions'][name]['frames'][i]['operations']=source_ops
            remote['functions'][name]['frames'][i]['operations']=target_ops
    return own,remote


def prepare_phase(service,raw,phase,context):
    from native_career_sequence import phase_context
    from native_career_phase_bridge import working_controller
    from native_career_phase_precast import prepare
    import native_career_motion_bridge as motion
    e=service.entry;owner=service.host
    prepared=phase.get('player_weiming_prepared')
    if prepared is not None:return prepared
    moving=motion.begin_or_ready(owner,e,raw,phase,context,[])
    if isinstance(moving,motion.Pending):return None
    row,context=phase_context(e,phase,context)
    check(phase['root'],row['id'])
    worker=working_controller(e,phase);state=e.fresh_state(context['scope'])
    relation=service.relation_for(context['target'])
    # 原条件读受方本连接发表的Buff副本；绝不读取/安装远端Entry。
    actor=str(context['target']);old=copy.deepcopy(state['buffs'].get(actor))
    state['buffs'][actor]=copy.deepcopy(relation.target_snapshot.state['buffs'].get(actor,{}))
    worker.check(row,state,context)
    own,_=_rows(row)
    visual=moving.visual if moving is not None else raw
    state,context,visual,packets,changes=prepare(worker,e,phase,row,state,context,visual)
    for function in('CostExtraFunc','LogicFunc'):
        _,costs=worker.operations(own,function,state,context,packets);changes.update(costs)
    if changes:raise ValueError('微明原零子段消耗发生变化，不能写入未接入的源资源')
    if old is None:state['buffs'].pop(actor)
    else:state['buffs'][actor]=old
    if moving is not None:
        state=motion.merge_state(moving,state)
        motion.validate_store_draft(moving,owner.store.state)
        motion.install(moving,committed_store=owner.store.state)
    e.state=state;e.serial=worker.serial
    # 公网位移只改变会话账本，原Store保持；在伤害Request之前完成。
    prepared=(visual,tuple(packets));phase['player_weiming_prepared']=prepared
    return prepared


def _snapshot_without_signature(snapshot,actor=None,previous=None):
    before=snapshot.before
    if actor is not None and before is not None:
        before=_state_without_expired_body_buff(before,actor)
    context=dict(snapshot.context)
    context.pop('native_position_sequence',None)
    # Rebinding already-paid orbit movement uses current HP, Dingli and position.
    # Passive XP accrual changes neither the destination nor this paid cost.
    if previous is not None:
        powers=dict(context['powers'])
        old=previous.context['powers'].get(4)
        current=powers.get(4)
        if old and current and old[1]==current[1] and old[0]<current[0]<=old[1]:
            powers[4]=old
        context['powers']=powers
    return (snapshot.entry_id,snapshot.generation,snapshot.cancellation,snapshot.serial,
            snapshot.profile,snapshot.profile_sha,snapshot.effective,snapshot.entry_scope,
            before,context,snapshot.view_key)


def _state_without_expired_body_buff(state,actor):
    state=copy.deepcopy(state)
    rows=state.get('buffs',{}).get(str(actor),{})
    rows.pop('1001',None)
    if not rows:
        state.get('buffs',{}).pop(str(actor),None)
    if not state.get('buffs'):
        state.pop('buffs',None)
    return state


def _target_state_without_expired_body_buff(snapshot,actor):
    return _state_without_expired_body_buff(snapshot.state,actor)


def _same_target_before(left,right):
    a=dict(left);b=dict(right)
    a.pop('player_snapshot',None);b.pop('player_snapshot',None)
    return a==b


def refresh_motion(motion,job):
    """Rebind only a pending Weiming orbit after its target body buff expires."""
    from dataclasses import replace
    from native_player_combat_targets import PlayerTarget,selected
    from native_career_motion_owner import _authority,_job_hash,_only_receipts_changed
    from fashion_youyu_effects import _check

    if (job.authority.root!=WEIMING or type(job.target)is not PlayerTarget
        or job.authority.skill not in LEAVES[WEIMING]):
        return job
    if _job_hash(job)!=job.signature:
        raise ValueError('微明原地形任务改变')
    _authority(job.authority)
    service=motion.owner.c.player_combat
    old=job.target.relation
    old.service.validate(old,service.lease,check_snapshots=False)
    try:
        _check(old.source_snapshot)
        _check(old.target_snapshot)
        return job
    except ValueError as error:
        if str(error)!='Youyu owner snapshot retired':
            raise

    now=old.service.registry.clock()
    old_rows=old.target_snapshot.state.get('buffs',{}).get(str(old.target.actor),{})
    expired=old_rows.get('1001')
    if (not isinstance(expired,dict) or expired.get('id')!=1001
        or expired.get('source')!=old.source.actor
        or type(expired.get('until')) not in (int,float)
        or expired['until']>now):
        raise ValueError('微明目标快照不是已自然到期的1001状态')

    service.c.fashion_youyu.publish_current()
    relation=None
    try:
        relation=old.service.authorize(service.lease,job.target.actor,root=WEIMING,flow=old.flow)
        if (relation.source is not old.source or relation.target is not old.target
            or relation.duel!=old.duel or relation.battlefield!=old.battlefield
            or _snapshot_without_signature(relation.source_snapshot,previous=old.source_snapshot)!=_snapshot_without_signature(old.source_snapshot)
            or relation.source_snapshot.state!=old.source_snapshot.state
            or _snapshot_without_signature(relation.target_snapshot,old.target.actor,old.target_snapshot)
               !=_snapshot_without_signature(old.target_snapshot,old.target.actor)
            or relation.target_snapshot.state.get('buffs',{}).get(str(old.target.actor),{}).get('1001') is not None
            or _target_state_without_expired_body_buff(relation.target_snapshot,old.target.actor)
               !=_target_state_without_expired_body_buff(old.target_snapshot,old.target.actor)):
            raise ValueError('微明等待地形期间真人关系或状态改变')
        previous=service.relations.get(job.target.actor)
        service.relations[job.target.actor]=relation
        new_target=selected(job.target.registry,job.target.actor)
        if (not _same_target_before(new_target.before,job.target.before)
            or new_target.physical!=job.target.physical
            or new_target.wire!=job.target.wire):
            raise ValueError('微明等待地形期间目标资源或落点改变')
        from native_career_motion_maintenance import matches
        rebound=replace(job,target=new_target,signature='')
        store=motion.owner.store
        powers=motion._actual_powers()
        if (job.store_base==job.before_store and job.state==job.before_state
            and matches(store,job.before_store,store.state,job.before_powers,powers,_only_receipts_changed)):
            rebound=replace(rebound,before_store=copy.deepcopy(store.state),
                            store_base=copy.deepcopy(store.state),before_powers=powers)
        updated=motion._replace_job(job,rebound)
        job.authority.phase['player_motion_relation']=relation.token
        old.service.grants.pop(old.token,None)
        return updated
    except (ValueError,OSError):
        if service.relations.get(job.target.actor) is relation:
            if 'previous' in locals() and previous is not None:
                service.relations[job.target.actor]=previous
            else:
                service.relations.pop(job.target.actor,None)
        if relation is not None:
            old.service.grants.pop(relation.token,None)
        raise


def target_state(e,relation,skill):
    """在受方当前副本上执行原NeedsStatus和目标ClearBuff，随受伤Store安装。"""
    source=relation.source_snapshot
    worker=reader(source.profile,relation.source.actor,e.clock)
    row=worker.stage_row(WEIMING,skill)
    if relation.request_token is not None:
        facts=relation.service._reservation(relation).request.payload['source']['facts']
        if facts[NATIVE] is True:native_body(row)
    _,remote=_rows(row)
    target=str(e.actor);state=copy.deepcopy(source.state)
    before=e.fresh_state(tuple(relation.target_snapshot.context['scope']))
    state['buffs'][target]=copy.deepcopy(before['buffs'].get(target,{}))
    context=dict(source.context,root=WEIMING,phase=skill,flow=relation.flow,target=e.actor,
        target_is_player=True,target_powers=copy.deepcopy(relation.target_snapshot.context['powers']))
    from native_player_combat_transfer import TransferRejected
    try:worker.check(row,state,context)
    except ValueError as error:raise TransferRejected(str(error))from error
    packets=[]
    worker.operations(remote,'LogicFunc',state,context,packets)
    after=copy.deepcopy(before)
    if target in before['buffs']or state['buffs'][target]:after['buffs'][target]=state['buffs'][target]
    return before,after,tuple(packets)


def source_effects(result,hit_at):
    """两秒从受方实际命中报价计时；成功ACK后安装，迟到ACK不续期。"""
    from native_career_effects import prepare
    actions=[a for a in result.batch.actions if a['kind']=='stat_lease']
    return prepare(result.source.entry,actions,result.state,dict(result.facts,now=hit_at))


def record(service,source,request,ack):
    # 只有本事务已经验证的提交ACK进入，保留原phase对象及Request绑定。
    service.tx.validate_ack(request,ack)
    from native_player_combat_skills import TAIBAI_TIANFENG
    if not ack.accepted and source.facts['root']!=TAIBAI_TIANFENG:return
    rows=getattr(source.entry,'_player_manual_receipts',None)
    if rows is None:rows={};source.entry._player_manual_receipts=rows
    rows[request.key]=(service,source,request.token)
    while len(rows)>128:rows.pop(next(iter(rows)))


def settled(owner,e,phase):
    service=getattr(owner.c,'player_combat',None)
    if service is None or service.closed:return False
    for actual,source,token in getattr(e,'_player_manual_receipts',{}).values():
        if actual is not service or source.owner is not owner or source.entry is not e or source.phase is not phase:continue
        job=service.manager.transfers.jobs.get(token)
        from native_player_combat_skills import TAIBAI_TIANFENG
        if(job is not None and job.status=='settled'
           and (job.target_committed and job.ack.accepted
                or phase['root']==TAIBAI_TIANFENG and not job.target_committed and not job.ack.accepted)
           and job.request.source.entry_id==id(e)and service.tx.history.get(job.request.key,(None,None))[1]==token):
            service.manager.transfers._check(job)
            return True
    return False
