"""旧短文案无迹七杀范围的历史实现；现行长提示的生产入口已移除。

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
    relation:object;receipt:str;local_targets:tuple;profile:str;anchor:dict|None;signature:str
    remaining:tuple=()


def _hash(p):
    data=(id(p.service),id(p.phase),id(p.cast),p.raw,p.geometry,p.relation.token,
        p.relation.duel,p.relation.target_snapshot.signature,p.receipt,p.local_targets,p.profile,p.anchor,
        tuple((peer.token,peer.target_snapshot.signature,peer.battlefield) for peer in p.remaining))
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
    if p.anchor is not None and(p.anchor['actor']!=p.cast['entry_scope']['boss']
        or p.anchor['generation']!=p.cast['generation']or p.anchor['cast_serial']!=p.cast['serial']):
        raise ValueError('无迹范围的原NPC施放身份改变')
    return p


def source_facts(e,phase,facts):
    if not enabled(e,phase):return facts
    p=_check(phase[KEY])
    if p.service.entry is not e:raise ValueError('无迹七杀范围不属于本Entry')
    anchor=damage_anchor(e,phase)
    if anchor is not None:
        facts=dict(facts,wuji_area_anchor=copy.deepcopy(anchor),wuji_area_peer=dict(
            token=p.relation.target.token,entry=p.relation.target_snapshot.entry_id,
            scope=tuple(p.relation.target_snapshot.context['scope']),duel=p.relation.duel,
            battlefield=p.relation.battlefield_facts))
    return dict(facts,primary_area_geometry=copy.deepcopy(p.geometry),wuji_area_receipt=p.receipt,
        wuji_area_policy=POLICY)


def damage_anchor(e,phase):
    p=phase.get(KEY)
    if p is None:return None
    p=_check(p)
    if p.service.entry is not e:raise ValueError('无迹范围来源Entry改变')
    if p.anchor is not None:return p.anchor
    original=p.cast['entry_scope']['boss']
    if p.relation.target.actor!=original:
        original_relation=p.cast['player_relation']
        if (p.relation.battlefield is None or original_relation.battlefield is None
            or p.relation.battlefield[0]!=original_relation.battlefield[0]
            or p.cast.get('player_wuji_lead')is not True):
            raise ValueError('无迹七杀附带目标须来自已完成追空的同场范围')
        return dict(kind='paid_player_anchor',actor=original,generation=p.cast['generation'],
            position=p.geometry['center'],sequence_sha256=phase['career_sequence'].sequence.payload_sha256,
            cast_serial=p.cast['serial'])
    return None


def check_target(facts):
    if facts.get('wuji_area_policy')!=POLICY:return
    g=facts['primary_area_geometry'];position=facts['target_position'];center=g['center']
    if(position[3]!=center[3]or math.dist(position[:3],center[:3])>g['radius']
       or abs(position[2]-center[2])>g['original_shape']['height']
       or facts['position'][3]!=position[3]
       or math.dist(facts['position'][:3],position[:3])>g['original_cast_reach']
       or math.dist(g['impact_origin'][:3],position[:3])>g['original_cast_reach']):
        from native_player_combat_transfer import TransferRejected
        raise TransferRejected('无迹七杀真人已离开原第二段范围')


def _battlefield_targets(service,phase,geometry,opponents,*,primary=None):
    from native_player_combat_relation import Rejected
    from native_player_combat_transfer import TransferRejected
    from native_raid_team import TeamRejected

    relations=service.manager.relations
    with service.manager.registry.lock:
        out=[]
        for peer,_,battlefield in opponents:
            if battlefield is None or primary is not None and peer is primary.target:continue
            try:grant=relations.authorize(service.lease,peer.actor,root=WUJI,flow=phase['flow'], requires_selection=False)
            except (Rejected,TeamRejected):continue
            relations.grants.pop(grant.token)
            if grant.battlefield != battlefield or primary is not None and grant.battlefield[0] != primary.battlefield[0]:
                continue
            if grant.target_snapshot.context['powers'][0][0]<=0:continue
            try:check_target(dict(position=geometry['impact_origin'],target_position=grant.target_snapshot.context['position'],
                primary_area_geometry=geometry,wuji_area_policy=POLICY))
            except TransferRejected:continue
            out.append(grant)
        return tuple(out)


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
    if relation.battlefield is None:service.tx.preflight(relation.target)
    from native_career_mechanic_state import profile_fingerprint
    geometry=dict(copy.deepcopy(selection.source_geometry),impact_origin=selection.origin)
    remaining=()
    if relation.battlefield is not None:
        opponents=relation.service.combat_opponents(service.lease)
        remaining=_battlefield_targets(service,phase,geometry,opponents,primary=relation)
    p=Area(_SEAL,service,phase,selection.cast,raw,geometry,relation,
        selection.receipt,tuple(q['target']for q in batch.quotes),profile_fingerprint(e.profile),None,'',remaining)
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


def prepare_npc(owner,e,raw,phase,batch):
    """NPC 主目标走原付款与本地事务，并保留同范围内已授权的真人对手。"""
    if batch is None or not enabled(e,phase):return None
    service=getattr(owner.c,'player_combat',None)
    if service is None:return None
    selection=batch.selection;cast=selection.cast;relations=service.manager.relations
    from native_career_mechanic_state import profile_fingerprint
    from native_career_target_registry import bind,selected
    target=selected(bind(owner,e,selection.context),cast['entry_scope']['boss'])
    if(target.actor>>48)&15!=2:raise ValueError('无迹附带范围须由本次原NPC主目标签发')
    sequence=phase['career_sequence'].sequence
    if not any(p['root']==WUJI and p['flow']==phase['flow']and p['generation']==phase['generation']
               and p['ordinal']==1 and p.get('done')for p in e.issued.values()):
        raise ValueError('无迹NPC主目标须先完成原追空起手')
    from native_player_combat_relation import Rejected
    from native_player_combat_transfer import TransferRejected
    from native_raid_team import TeamRejected
    relation=None
    remaining=()
    geometry=dict(copy.deepcopy(selection.source_geometry),impact_origin=selection.origin)
    with service.manager.registry.lock:
        opponents=relations.combat_opponents(service.lease)
        if not opponents or not service.c.fashion_youyu.publish_current():return None
        other=next((peer for peer,duel,_ in opponents if duel is not None),None)
        if other is None:
            targets=_battlefield_targets(service,phase,geometry,opponents)
            if not targets:return None
            relation,*others=targets
            remaining=tuple(others)
        else:
            try:
                relation=relations.authorize(service.lease,other.actor,root=WUJI,flow=phase['flow'], requires_selection=False)
                check_target(dict(position=selection.origin,target_position=relation.target_snapshot.context['position'],
                    primary_area_geometry=geometry,wuji_area_policy=POLICY))
                service.tx.preflight(relation.target)
            except (Rejected,TransferRejected,TeamRejected)as error:
                if relation is not None:relations.grants.pop(relation.token,None)
                owner.emit('player_wuji_area_peer_excluded',flow=phase['flow'],reason=str(error),policy=POLICY)
                return None
            previous=service.relations.get(other.actor)
            if previous is not None:relations.grants.pop(previous.token,None)
            service.relations[other.actor]=relation
    anchor=dict(kind='paid_npc_anchor',actor=target.actor,generation=target.generation,position=target.physical,
        sequence_sha256=sequence.payload_sha256,cast_serial=cast['serial'])
    p=Area(_SEAL,service,phase,cast,raw,geometry,relation,selection.receipt,
        tuple(q['target']for q in batch.quotes),profile_fingerprint(e.profile),anchor,'',remaining)
    return replace(p,signature=_hash(p))


def npc_committed(p):
    if p is None:return
    p.phase[KEY]=p;p.service.wuji_area=p


def npc_installed(p):
    if p is None:return
    p.phase[INSTALLED]=True;p.phase['done']=False;p.cast['hit']=False
    _check(p)
    p.service.host.emit('player_wuji_area_local_committed',flow=p.phase['flow'],targets=list(p.local_targets),
        receipt=p.receipt,anchor=p.anchor['actor'],policy=POLICY)


def advance(p):
    _check(p)
    if p.remaining:
        following=replace(p,relation=p.remaining[0],remaining=p.remaining[1:],signature='')
        following=replace(following,signature=_hash(following))
        p.phase[KEY]=following
        p.service.wuji_area=following
    else:
        p.phase['done']=p.cast['hit']=True
        p.service.wuji_area=None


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
        relation=service.manager.relations.authorize(service.lease,p.relation.target.actor,root=WUJI,flow=p.phase['flow'], requires_selection=False)
        if(relation.duel!=p.relation.duel or relation.battlefield!=p.relation.battlefield or relation.target is not p.relation.target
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
        if relation.battlefield is not None:key+=f':{relation.target.actor}'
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
        previous=service.relations.pop(p.relation.target.actor,None)
        if previous is not None:service.manager.relations.grants.pop(previous.token,None)
        service.manager.relations.grants.pop(p.relation.token,None)
        if (p.relation.battlefield is not None and e.clock()<p.phase['expires']
            and str(error) in ('目标正在结算自己的已付款主击','先处理本owner已收到的玩家命中')):return []
        service.host.emit('player_wuji_area_remote_cancelled',flow=p.phase['flow'],reason=str(error),receipt=p.receipt,policy=POLICY)
        if p.relation.battlefield is not None:
            advance(p)
            return []
        p.phase['done']=True;p.cast['hit']=True;service.wuji_area=None
        return [build_cast_failure(WUJI,p.phase['flow'])]
    if p.relation.battlefield is None:service.wuji_area=None
    return []
