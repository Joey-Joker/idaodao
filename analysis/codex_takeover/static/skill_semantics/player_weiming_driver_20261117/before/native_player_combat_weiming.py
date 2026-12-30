"""微明真实手动子段：原回调和位移先准备，受方确认后记录命中收益。"""
import copy,pickle
from functools import lru_cache
from native_player_combat_skills import WEIMING,check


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


def target_state(e,relation,skill):
    """在受方当前副本上执行原NeedsStatus和目标ClearBuff，随受伤Store安装。"""
    source=relation.source_snapshot
    worker=reader(source.profile,relation.source.actor,e.clock)
    row=worker.stage_row(WEIMING,skill);_,remote=_rows(row)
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
    if not ack.accepted:return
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
        if(job is not None and job.status=='settled'and job.target_committed and job.ack.accepted
           and job.request.source.entry_id==id(e)and service.tx.history.get(job.request.key,(None,None))[1]==token):
            service.manager.transfers._check(job)
            return True
    return False
