"""无迹真实玩家施放资格、原追空/伤害阶段及已付款来源。"""
import copy
from native_career_mechanic_state import profile_fingerprint
from native_player_combat_skills import WUJI as ROOT,DRIVER,DAOSHENG

LEAD=18115101;HIT=18115201;FLAG='_player_wuji_admission'
POLICY='LOCAL Wuji actual installed knockup or committed Daosheng Qisha ACK;paid cast retains admission'


def airborne(e,state,scope,now):
    from native_player_combat_control import _live_one,ATTR
    current=_live_one(e,state,scope,now,ATTR,'knockup')
    if current is None:return None
    _,row=current
    return {k:copy.deepcopy(row[k])for k in('until','source_event','cap','buff_serial')}


def record_qisha(service,source,request,ack,result):
    if(source.facts['root']!=DRIVER or source.facts['driver_parent_root']!=DAOSHENG
       or not ack.accepted or not any(a.get('feature')=='daosheng.qisha'for a in result.batch.actions)):return
    # 受方已提交的回执可以晚于断线；保留原Request的战斗身份。
    service.wuji_qisha[source.facts['target']]=(request.token,profile_fingerprint(source.entry.profile),
        source.facts['daosheng_driver_duel'],source.facts['daosheng_driver_battlefield'])


def admission(service,relation):
    relation.service.validate(relation,service.lease)
    snapshot=relation.target_snapshot;e=service.entry;now=e.clock()
    common=dict(policy=POLICY,target=relation.target.actor,target_token=snapshot.lease.token,
        target_entry=snapshot.entry_id,target_scope=tuple(snapshot.context['scope']),duel=relation.duel,
        battlefield=relation.battlefield_facts)
    floating=snapshot.context.get('player_knockup')
    if floating is not None and now<floating['until']:
        return dict(common,reason='knockup',**copy.deepcopy(floating))
    stored=service.wuji_qisha.get(relation.target.actor)
    if stored is not None:
        token,profile,duel,battlefield=stored;manager=service.manager.transfers;job=manager.jobs[token]
        manager._check(job)
        request=job.request;ack=job.ack
        if(job.status=='settled'and job.target_committed and ack.accepted and ack.value['hit']
           and ack.value['target_facts']['target_super_armor']is True
           and service.tx.history.get(request.key,(None,None))[1]==token
           and request.source.lease_token==service.lease.token and request.source.entry_id==id(e)
           and manager.bindings.get(snapshot.lease.token)is request.target and request.target.entry_id==snapshot.entry_id
           and duel==relation.duel and battlefield==relation.battlefield_facts
           and profile==profile_fingerprint(e.profile)and now<ack.value['plan']['quoted_at']+5.):
            return dict(common,reason='qisha',source_event=token,until=ack.value['plan']['quoted_at']+5.)
    raise ValueError('无迹需要当前受方真实击飞或本道生七杀已提交的五秒资格')


def cast_facts(e,context):
    service=e._career_cast_owner.c.player_combat
    relation=service.relation_for(context['target'])
    proof=admission(service,relation)
    return dict(context,**{FLAG:proof},target_airborne=proof['reason']=='knockup',
        player_wuji_qualified=True,wuji_hit_gain_owner=True,legacy_yin_gain_applied=False)


def validate_cast(e,facts):
    if facts.get('root')!=ROOT or facts.get('target_is_player')is not True:return
    actual=cast_facts(e,facts)[FLAG]
    if actual!=facts[FLAG]:raise ValueError('无迹施放资格在原付款提交前改变')


def filter_row(e,root,row,context):
    if root!=ROOT or row['id']!=ROOT or context.get('target_is_player')is not True:return row
    validate_cast(e,context)
    frames=row['functions']['NeedsStatusFunc']['frames']
    def shape(ops):return[(op['operation_name'],[a['value']for a in op['arguments']])for op in ops]
    expected=[('IsHaveBuff',['EventTarget','Group','1004','Stack','1','Source','All','>=','0','True']),
        ('Not',[]),('IsHaveLabel',['EventSource','EventTarget','1']),('Not',[]),('And',[])]
    if(len(frames)!=1 or shape(frames[0]['conditions'])!=expected
       or shape(frames[0]['operations'])!=[('BlockEvent',['All'])]):
        raise ValueError('无迹原完整浮空或标签条件帧改变')
    out=copy.deepcopy(row);out['functions']['NeedsStatusFunc']['frames']=[]
    return out


def phase_facts(e,phase,context):
    from native_career_sequence import resolve_phase_row
    row=resolve_phase_row(e,phase,context);sequence=phase['career_sequence'].sequence
    stages=sequence.plan['stages'];ordinal=phase['ordinal']
    if([s['skill']for s in stages]!=[LEAD,HIT]or ordinal not in(1,2)
       or phase['skill']!=(LEAD if ordinal==1 else HIT)or phase['last']is not(ordinal==2)):
        raise ValueError('无迹须保持原追空起手和唯一伤害两阶段')
    proof=sequence.plan[FLAG];owner=e._career_cast_owner
    relation=owner.casts[(ROOT,phase['flow'])]['player_relation'];snapshot=relation.target_snapshot
    if(proof['policy']!=POLICY or proof['target']!=context['target']or proof['duel']!=relation.duel
       or proof['battlefield']!=relation.battlefield_facts
       or proof['target_token']!=snapshot.lease.token or proof['target_entry']!=snapshot.entry_id
       or proof['target_scope']!=tuple(snapshot.context['scope'])):
        raise ValueError('无迹已付款目标连接、场景或切磋改变')
    return row,dict(player_wuji_admission=copy.deepcopy(proof),wuji_sequence_sha256=sequence.payload_sha256,
        target_airborne=proof['reason']=='knockup',player_wuji_qualified=True,
        wuji_hit_gain_owner=True,legacy_yin_gain_applied=False,effect_owners={'drinking':'existing'})


def prepare_phase(service,raw,phase,context):
    import native_career_motion_bridge as motion
    from native_zhenwu_target_visuals import phase_visual
    e=service.entry;owner=service.host;row,facts=phase_facts(e,phase,context)
    proof=facts['player_wuji_admission'];relation=service.relation_for(context['target'])
    snapshot=relation.target_snapshot
    if(proof['duel']!=relation.duel or proof['battlefield']!=relation.battlefield_facts or proof['target_token']!=snapshot.lease.token
       or proof['target_entry']!=snapshot.entry_id or proof['target_scope']!=tuple(snapshot.context['scope'])):
        raise ValueError('无迹已付款目标连接、场景或切磋改变')
    if phase['ordinal']==2:return phase_visual(e,phase,raw,context),()
    moving=motion.begin_or_ready(owner,e,raw,phase,context,[])
    if isinstance(moving,motion.Pending):return None
    if moving is None:raise ValueError('无迹追空起手缺少原已付款趋近动作')
    state=motion.merge_state(moving,e.fresh_state(context['scope']))
    motion.validate_store_draft(moving,owner.store.state)
    visual=phase_visual(e,phase,moving.visual,context)
    motion.install(moving,committed_store=owner.store.state);e.state=state
    phase['done']=True;owner.casts[(ROOT,phase['flow'])]['player_wuji_lead']=True
    return visual,()


def refresh_motion(motion,job):
    from native_player_combat_targets import PlayerTarget,selected
    root=job.authority.root
    if (root,job.authority.skill) not in ((ROOT,LEAD),(DAOSHENG,DAOSHENG)) or type(job.target)is not PlayerTarget:return job
    from native_career_motion_owner import _authority,_job_hash,_only_receipts_changed
    from fashion_youyu_effects import _check
    if _job_hash(job)!=job.signature:raise ValueError('道生或无迹原趋近地形任务改变')
    _authority(job.authority)
    service=motion.owner.c.player_combat;old=job.target.relation
    old.service.validate(old,service.lease,check_snapshots=False)
    try:
        _check(old.source_snapshot);_check(old.target_snapshot)
        return job
    except ValueError as error:
        if str(error)!='Youyu owner snapshot retired':raise
    # 燕回短状态到期或回风开招会更新受方快照。道生只接续受方变化，来源须仍有效。
    if root==DAOSHENG:_check(old.source_snapshot)
    # 浮空到期不撤回已经付款的追空，只更新同一连接、同一落点的真实姿态报价。
    # 原地形期限、源Entry/Store/资源及原目标HP/定力仍由原motion CAS检查。
    service.c.fashion_youyu.publish_current()
    relation=old.service.authorize(service.lease,job.target.actor,root=root,flow=old.flow)
    snapshot=relation.target_snapshot
    if(relation.duel!=old.duel or relation.battlefield!=old.battlefield or relation.target is not old.target
       or snapshot.entry_id!=job.target.generation or snapshot.context['scope']!=old.target_snapshot.context['scope']
       or snapshot.profile!=old.target_snapshot.profile or tuple(snapshot.context['position'])!=job.target.physical
       or tuple(snapshot.context['wire_position'])!=job.target.wire
       or tuple(snapshot.context['powers'][0])!=job.target.before['hp']
       or tuple(snapshot.context['powers'][3])!=job.target.before['dingli']):
        old.service.grants.pop(relation.token)
        raise ValueError('道生或无迹等待地形期间目标连接、资源或落点改变')
    previous=service.relations.get(job.target.actor)
    service.relations[job.target.actor]=relation
    from dataclasses import replace
    from native_career_motion_maintenance import matches
    try:
        updated=replace(job,target=selected(job.target.registry,job.target.actor),signature='')
        powers=motion._actual_powers();store=motion.owner.store.state;e=motion.controller
        if(job.state==job.before_state and job.store_base==job.before_store
           and e.state==job.before_state and e.scope==job.before_scope
           and matches(motion.owner.store,job.before_store,store,job.before_powers,powers,_only_receipts_changed)):
            updated=replace(updated,before_store=copy.deepcopy(store),store_base=copy.deepcopy(store),before_powers=powers)
        updated=motion._replace_job(job,updated)
    except (ValueError,OSError):
        if previous is None:service.relations.pop(job.target.actor)
        else:service.relations[job.target.actor]=previous
        old.service.grants.pop(relation.token)
        raise
    job.authority.phase['player_motion_relation']=relation.token
    old.service.grants.pop(old.token)
    return updated


def request_facts(relation,facts):
    if relation.root!=ROOT:return None
    job=relation.service._reservation(relation)
    key=f'player:{ROOT}:{relation.flow}:{facts["generation"]}:2'
    if(facts!=job.request.payload['source']['facts']or facts['root']!=ROOT or facts['phase']!=HIT
       or facts['ordinal']!=2 or facts['last_phase']is not True or facts['flow']!=relation.flow
       or facts['generation']!=relation.source_snapshot.generation or facts['target']!=relation.target.actor
       or job.request.key!=key):
        raise ValueError('无迹伤害须来自已付款第二段原Request')
    target=relation.target_snapshot
    proof=facts['player_wuji_admission']
    if(proof['target_token']!=target.lease.token or proof['target_entry']!=target.entry_id
       or proof['target_scope']!=tuple(target.context['scope'])or proof['duel']!=relation.duel
       or proof['battlefield']!=relation.battlefield_facts):
        raise ValueError('无迹原Request的施放资格目标已改变')
    return facts


def expected_node(profile,actor,clock):
    from native_player_combat_weiming import reader
    from native_career_phase_sources import catalog
    worker=reader(profile,actor,clock)
    return catalog(worker,worker.stage_row(ROOT,HIT))[0]['nodes'][str(HIT)]


def validate_drinking(projection,relation,now):
    from native_player_combat_drinking import validate_bound,WUJI_POLICY,_sha
    if relation.root!=ROOT or projection.policy!=WUJI_POLICY:raise ValueError('无迹饮血投影根来源不符')
    job=relation.service._reservation(relation)
    facts=request_facts(relation,job.request.payload['source']['facts']);digest=_sha(facts)
    return validate_bound(projection,source_profile=relation.source_snapshot.profile,source_digest=digest,
        request_digest=digest,target_snapshot=relation.target_snapshot,now=now)
