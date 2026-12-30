"""无迹七杀真人圆心：本地范围Store后，原切磋Request独立结算。

LOCAL：原第二段时刻锁定目标中心及NPC集合，500cm/300cm高度/原1000cm
施放距离。每个目标按自己的命中结算，真人拒绝不撤回已经提交的NPC伤害；
所有目标共享原施放一次返阴。两步之间阻止新玩法写入，不重复本地Store。
"""
from dataclasses import dataclass,replace
import copy,hashlib,math,pickle
from native_player_combat_skills import WUJI

_SEAL=object();KEY='player_wuji_area';INSTALLED=KEY+'_installed'
POLICY='LOCAL Wuji Qisha impact target-centered500cm height300cm reach1000cm;local Store then original duel Request;one cast hit gain'


def enabled(e,phase):
    return(e.profile['id']==0 and phase['root']==WUJI and phase['skill']==18115201
        and 18114200 in e.profile.get('_knack_deco_groups',()))


@dataclass(frozen=True)
class Area:
    seal:object;service:object;phase:object;cast:object;raw:bytes;geometry:dict
    relation:object;receipt:str;local_targets:tuple;profile:str;signature:str


def _hash(p):
    data=(id(p.service),id(p.phase),id(p.cast),p.raw,p.geometry,p.relation.token,
        p.relation.duel,p.relation.target_snapshot.signature,p.receipt,p.local_targets,p.profile)
    return hashlib.sha256(pickle.dumps(data,protocol=5)).hexdigest()


def _check(p):
    from native_career_mechanic_state import profile_fingerprint
    if type(p)is Area and p.seal is _SEAL and p.phase.get(INSTALLED)is not True:
        raise RuntimeError('无迹七杀Store已提交但本地安装未完成，禁止重新结算')
    if(type(p)is not Area or p.seal is not _SEAL or p.signature!=_hash(p)
       or p.phase.get(KEY)is not p or p.service.host.casts.get((WUJI,p.phase['flow']))is not p.cast
       or p.receipt not in p.service.host.state['receipts']
       or p.profile!=profile_fingerprint(p.service.entry.profile)):
        raise ValueError('无迹七杀须保留本次实际范围Store凭据')
    return p


def source_facts(e,phase,facts):
    if not enabled(e,phase):return facts
    p=_check(phase[KEY])
    if p.service.entry is not e:raise ValueError('无迹七杀范围不属于本Entry')
    return dict(facts,primary_area_geometry=copy.deepcopy(p.geometry),wuji_area_receipt=p.receipt,
        wuji_area_policy=POLICY)


def check_target(facts):
    if facts.get('wuji_area_policy')!=POLICY:return
    g=facts['primary_area_geometry'];position=facts['target_position'];center=g['center']
    if(position[3]!=center[3]or math.dist(position[:3],center[:3])>g['radius']
       or abs(position[2]-center[2])>g['original_shape']['height']
       or facts['position'][3]!=position[3]
       or math.dist(facts['position'][:3],position[:3])>g['original_cast_reach']):
        from native_player_combat_transfer import TransferRejected
        raise TransferRejected('无迹七杀真人已离开原第二段范围')


def begin(service,raw,visual,phase,context):
    e=service.entry;w=service.host
    if not enabled(e,phase):return None
    if KEY in phase:
        _check(phase[KEY]);return []
    from native_career_sequence import resolve_phase_row
    from native_career_primary_batch import quote,validate
    import native_career_phase_bridge as bridge
    row=resolve_phase_row(e,phase,context);state=e.fresh_state(context['scope'])
    batch=quote(w,e,raw,visual,phase,row,context,state,{})
    if batch is None:raise ValueError('无迹七杀缺少原目标中心范围选择')
    selection=batch.selection
    if selection.source_geometry['shape']!='LOCAL_Wuji_Qisha_target_round':raise ValueError('无迹七杀几何来源改变')
    prepared=bridge.finish(batch.phase,state,batch.phase.facts,None,{},copy.deepcopy(w.store.state),
        world_draft=batch.world,allocator_start=e.serial,resolved=True,primary_quotes=batch.quotes)
    validate(batch)
    relation=service.relation_for(context['target'])
    relation.service.validate(relation,service.lease)
    service.tx.preflight(relation.target)
    from native_career_mechanic_state import profile_fingerprint
    p=Area(_SEAL,service,phase,selection.cast,raw,copy.deepcopy(selection.source_geometry),relation,
        selection.receipt,tuple(q['target']for q in batch.quotes),profile_fingerprint(e.profile),'')
    p=replace(p,signature=_hash(p))
    w.store._commit(prepared.store)
    # 已提交后先保留该phase；安装故障必须暴露且禁止重报原伤害。
    phase[KEY]=p;service.wuji_area=p
    result=bridge.installed(prepared);e.state=result['state']
    from native_career_image_subject_rebind import prepare_world_install,after_world_install
    rebind=prepare_world_install(w,e,result['world'],source=prepared)
    packets=list(batch.feedback)
    quotes=[*batch.quotes,*result['quotes']]
    if quotes:
        packets.extend(w._install_hit(result['world'],quotes,(WUJI,phase['flow']),
            selection.cast,dict(skill_id=phase['skill']))or())
    else:w.state=result['world']
    selection.cast['hit']=False
    after_world_install(rebind)
    w.c.active[1].bag.effect_handler.powers.update(prepared.changes)
    if prepared.changes:
        from native_dungeon_packets import build_unit_powers
        packets.append(build_unit_powers(e.actor,powers=prepared.changes))
    packets.extend(result['packets'])
    phase[INSTALLED]=True
    w.emit('player_wuji_area_local_committed',flow=phase['flow'],targets=list(p.local_targets),receipt=p.receipt,policy=POLICY)
    return packets


def resume(service):
    p=service.wuji_area
    if p is None:return []
    _check(p);e=service.entry
    if service.tx.blocked:return []
    from native_player_combat_relation import Rejected
    from native_player_combat_transfer import TransferRejected
    from native_raid_team import TeamRejected
    try:
        if e.authorize(p.raw)is not p.phase:raise Rejected('无迹七杀原真人后续阶段已经失效')
        # 本地Store已经完整返回；后续授权失败只能结束真人部分，不能重放本地伤害。
        service.c.fashion_youyu.publish_current()
        relation=service.manager.relations.authorize(service.lease,p.relation.target.actor,root=WUJI,flow=p.phase['flow'])
        if(relation.duel!=p.relation.duel or relation.target is not p.relation.target
           or relation.target_snapshot.entry_id!=p.relation.target_snapshot.entry_id):
            service.manager.relations.grants.pop(relation.token)
            raise Rejected('无迹七杀原玩家目标连接或切磋已改变')
        previous=service.relations.get(relation.target.actor)
        if previous is not None:service.manager.relations.grants.pop(previous.token,None)
        service.relations[relation.target.actor]=relation
        context=service.context(WUJI,p.phase['flow'],relation.target.actor)
        check_target(dict(context,primary_area_geometry=p.geometry,wuji_area_policy=POLICY))
        service.tx.preflight(relation.target)
        from native_player_combat_phase import prepare_source
        source=prepare_source(service.host,e,p.phase,context)
        from native_player_combat_service import _encode_source
        key=f"player:{WUJI}:{p.phase['flow']}:{p.phase['generation']}:2"
        payload=dict(relation=relation.token,source_snapshot=relation.source_snapshot.signature,
            source=_encode_source(source),rng=service.host.rng.getstate(),key=key)
        service.sources[key]=source
        from native_player_combat_driver import feedback
        service.raw[key]=feedback(p.raw)
        try:service.tx.submit(key,relation.target,payload,deadline=p.phase['expires'])
        except Exception:
            service.sources.pop(key);service.raw.pop(key);raise
    except (Rejected,TransferRejected,TeamRejected)as error:
        from skill_support import build_cast_failure
        p.phase['done']=True;p.cast['hit']=True;service.wuji_area=None
        previous=service.relations.pop(p.relation.target.actor,None)
        if previous is not None:service.manager.relations.grants.pop(previous.token,None)
        service.manager.relations.grants.pop(p.relation.token,None)
        service.host.emit('player_wuji_area_remote_cancelled',flow=p.phase['flow'],reason=str(error),receipt=p.receipt,policy=POLICY)
        return [build_cast_failure(WUJI,p.phase['flow'])]
    service.wuji_area=None
    return []
