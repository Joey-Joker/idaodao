"""真武范围武功的公共地图、切磋和枭野决战结算。"""
from dataclasses import asdict, dataclass, replace
import copy
import math

from native_dungeon_damage import damage_row
from native_career_public_combat import NS as combat_status, renewed
from native_player_combat_skills import (
    SHENDAO_ZHUO, SHENDAO_YINGJI, GAIBANG_ZUIYIN, DAFA, DRIVER, HEGUANG, GUIXUAN as ROOT, GUIXUAN_ENERGY as ENERGY, LEAVES,
    POJUN, ZHENWU_AREA, ZHENWU_XP, ZHENWU_XP_LEAVES, TAIBAI_XP, TAIBAI_XP_STAGES, TAIBAI_FEIYAN, TAIBAI_CANGLONG, TAIBAI_YUNTAI, TAIBAI_YULUO, TAIBAI_YULUO_LEAVES, TAIBAI_HUIFENG,
    TIANXIANG_BLOOD, TIANXIANG_BLOOD_LEAF, WUDU_BAOHUN, WUDU_FEIQUE, WUDU_FEIQUE_FORM,
)
from native_wudu_description_source import feique_pojun
from native_conglong_description_source import BAXIA, FRONT_RECTANGLE, front_contains
from native_career_missing_selection import PULAO, PULAO_SHAPE, pulao_pojun, pulao_aim, pulao_contains
from native_player_combat_transfer import Prepared, TransferRejected, _stamp
from native_zhenwu_shouzhong_swords import LEAVES as SWORD_LEAVES, SHAPE as SWORD_SHAPE
from native_player_combat_relation import Rejected, battlefield_side_facts
from native_raid_team import TeamRejected

from native_wudu_feique_ground import SHAPE as FEIQUE_CIRCLE, RADIUS as FEIQUE_RADIUS, HEIGHT as FEIQUE_HEIGHT

COUNTED_PLAYER_ROOTS=(HEGUANG,SHENDAO_ZHUO,SHENDAO_YINGJI,GAIBANG_ZUIYIN,TIANXIANG_BLOOD,PULAO,BAXIA,WUDU_FEIQUE)
SHAPE = 'LOCAL_Guixuan_logical_energy_round'
FIELD_SHAPE = 'Daquying_field'
LOCAL_HEGUANG_SHADOW_RADIUS_CM = 400


@dataclass(frozen=True)
class Wave:
    batch: object
    visual: bytes
    payload: dict | None = None
    selected: object | None = None

    @property
    def phase(self):
        return self.batch.selection.phase


@dataclass(frozen=True)
class FieldWave:
    phase: dict
    visual: bytes
    facts: dict
    targets: tuple
    payload: dict | None = None
    damage_rows: tuple = ()


@dataclass(frozen=True)
class SecondWave(Wave):
    with_hit: object = None
    motion_job: object = None
    result: tuple | None = None
    settlement: object = None
    source_combat: dict | None = None


@dataclass(frozen=True)
class BattlefieldSecond(SecondWave):
    targets: tuple = ()
    contacts: tuple = ()
    probe_rng: tuple = ()
    replay: tuple = ()
    applying: bool = False
    applied: bool = False
    packets: tuple = ()
    committed: tuple = ()
    blood_failures: tuple = ()
    blood_outcome: dict | None = None


@dataclass(frozen=True)
class BattlefieldWave(Wave):
    targets: tuple = ()
    damage_rows: tuple = ()
    connected: tuple = ()


@dataclass(frozen=True)
class Gather:
    event: str
    duel: str
    scope: tuple
    origin: tuple
    center: tuple
    until: float
    root: int = ROOT
    radius: float = 500
    field_key: str | None = None
    field_source: str | None = None
    ticket: str | None = None
    points: tuple = ()
    battlefield: tuple | None = None
    competing_pulls: tuple = ()


def aimed(service, request, target):
    root = request['spell_id']
    if root==SHENDAO_ZHUO:
        from native_player_combat_shendao_zhuo import area_enabled,aim
        if not area_enabled(service.entry.profile):return None
        with service.manager.registry.lock:
            service.c.fashion_youyu.publish_current()
            grant=service.manager.relations.authorize(service.lease,target,root=root,flow=request['request_flow'])
            try:
                aim(grant)
                anchor=(target,grant.target_snapshot.entry_id,grant.target.token)
            finally:service.manager.relations.grants.pop(grant.token)
        return dict(request,selected_target_id=0,target_type=0,zhuo_anchor=anchor)
    if root==GAIBANG_ZUIYIN:
        from native_gaibang_zuiyin import enabled
        if not enabled(service.entry.profile):return None
        with service.manager.registry.lock:
            service.c.fashion_youyu.publish_current()
            relation=service.manager.relations.authorize(service.lease,target,root=root,flow=request['request_flow'])
            service.manager.relations.grants.pop(relation.token)
            position=relation.target_snapshot.context['position']
        import struct
        raw=struct.pack('>4i',position[3],round(position[0]),round(position[1]),0)
        return dict(request,selected_target_id=0,target_type=2,target_raw=raw.hex())
    if (root==WUDU_BAOHUN and service.entry.profile['id']==5 and service.entry.handles(root)
        and service.entry.profile.get('_description_semantics_enabled') is True):
        # 两段按施放者位置选敌，界面锁定的玩家不决定前冲方向或受方。
        return dict(request, selected_target_id=0, target_type=0)
    if root==TIANXIANG_BLOOD:
        from native_tianxiang_current_source import blood_enabled
        if not blood_enabled(service.entry):return None
    if root==TAIBAI_HUIFENG:
        from native_player_combat_taibai_area import huifeng_enabled
        if not huifeng_enabled(service.entry.profile):return None
    if root==PULAO and not pulao_pojun(service.entry.profile):return None
    daofa_area = root == DAFA
    heguang_pojun = False
    if root == HEGUANG:
        from native_player_combat_heguang import pojun_area_enabled, _cast_marker, routed, POJUN_REPLACEMENT
        heguang_pojun = (pojun_area_enabled(service.entry.profile)
                         and (_cast_marker(service.entry, service.entry.scope) is None
                              or routed(service.entry, service.entry.scope, request['request_flow']) == POJUN_REPLACEMENT))
    if root == DRIVER:
        from native_career_driver_parent import _service
        driver = _service(service.entry)
        if driver is not None and driver.window is not None and driver.window.target == 0:
            if not driver.valid_window():
                raise Rejected('道法驱影需要已结算的原本体窗口')
            root = DAFA
            daofa_area = True
    if ((root not in (SHENDAO_YINGJI, ROOT, ZHENWU_XP, TAIBAI_XP, POJUN, TAIBAI_CANGLONG, TAIBAI_YUNTAI, TAIBAI_YULUO, TAIBAI_HUIFENG, TIANXIANG_BLOOD, PULAO, BAXIA) and not daofa_area and not heguang_pojun)
        or not service.entry.profile.get('_description_semantics_enabled')):
        return None
    with service.manager.registry.lock:
        service.c.fashion_youyu.publish_current()
        relations = service.manager.relations
        second = False
        if root == POJUN and service.c.instance_id:
            from native_zhenwu_fusion import SECOND
            entry=service.entry
            window=(entry.state or {}).get('career_semantics',{}).get('0',{}).get('statuses',{}).get(SECOND)
            second=bool(window and entry.clock()<window['until'] and window['source']==POJUN)
        grant = relations.authorize(service.lease, target, root=root, flow=request['request_flow'],
                                    pojun_second=second, requires_selection=root in (TIANXIANG_BLOOD, PULAO))
        relations.grants.pop(grant.token)
        if root==TIANXIANG_BLOOD:
            from native_tianxiang_current_source import blood_aim
            blood_aim(grant)
        if root==PULAO:
            pulao_aim(grant)
            request=dict(request,pulao_anchor=(target,grant.target_snapshot.entry_id,grant.target.token))
        if request['spell_id']==DAFA and grant.battlefield is None:
            from native_zhenwu_shouzhong_swords import active as active_swords
            e=service.entry
            if not active_swords(e,e.state,e.scope,e.clock()):return None
    # 有范围的原招式沿实际施放方向选敌，界面目标不替换原范围原点。
    return dict(request, selected_target_id=0, target_type=0)


def _within(position, center):
    return position[3] == center[3] and math.dist(position[:3], center[:3]) <= 500


def _admitted(g, origin, position):
    if g['source_root']==SHENDAO_ZHUO:
        from native_player_combat_shendao_zhuo import contains
        return contains(g,position)
    if g['source_root']==SHENDAO_YINGJI:
        from native_shendao_description_source import yingji_contains
        return yingji_contains(g,origin,position)
    if g['source_root']==GAIBANG_ZUIYIN:
        from native_gaibang_zuiyin import contains
        return contains(g['center'],position)
    if g['source_root']==WUDU_FEIQUE:
        from native_career_target_registry import inside_radius
        return inside_radius(g['center'],position,FEIQUE_RADIUS,height_cm=FEIQUE_HEIGHT)
    if g['source_root']==BAXIA:return front_contains(g,origin,position)
    if g['source_root']==PULAO:
        return pulao_contains(g,origin,position)
    if g['source_root'] == TIANXIANG_BLOOD:
        from native_tianxiang_current_source import blood_contains
        return blood_contains(g, origin, position)
    if g['source_root']==TAIBAI_FEIYAN:
        from native_taibai_player_feiyan import contains
        return contains(g['center'],position,g['jiuxiao'],g['direction_radians'])
    if g['source_root'] in (TAIBAI_YULUO,TAIBAI_CANGLONG,TAIBAI_HUIFENG):
        from native_taibai_current_source import area_contains
        return area_contains(g, g['center'] if g['source_root']==TAIBAI_CANGLONG else origin, position)
    from native_zhenwu_fusion import SECOND_SHAPE, second_contains
    if g['shape'] == SHAPE:
        return _within(position, g['center'])
    if g['shape'] == FIELD_SHAPE:
        from native_zhenwu_fusion import pulse_contains
        return pulse_contains(POJUN, g['center'], position)
    if g['shape'] == SECOND_SHAPE:
        return second_contains(g,position)
    from native_player_combat_heguang import POJUN_AREA_SHAPE, pojun_area_contains
    if g['shape'] == POJUN_AREA_SHAPE:
        return pojun_area_contains(g, origin, position)
    from native_career_area_owner import inside_shape
    distance = math.dist(origin[:3], position[:3])
    return (position[3] == origin[3] and g['distanceMin'] <= distance <= g['scalar_max']
            and inside_shape(g, g['center'], g['direction_radians'], position))


def check_target(facts, position):
    if not _admitted(facts['area_geometry'], facts['area_origin'], position):
        raise TransferRejected('目标已离开本段技能范围')


def peer_for_wave(selection):
    root = selection.phase['root']
    if root not in ZHENWU_AREA:
        return None
    geometry = selection.source_geometry
    if root==SHENDAO_ZHUO:
        from native_player_combat_shendao_zhuo import SHAPE as ZHUO_SHAPE
        if geometry['shape']!=ZHUO_SHAPE:return None
    if root==GAIBANG_ZUIYIN:
        from native_gaibang_zuiyin import enabled,SHAPE as ZUIYIN_SHAPE
        if not enabled(selection.controller.profile) or geometry['shape']!=ZUIYIN_SHAPE:return None
    if root==WUDU_FEIQUE and (geometry['shape']!=FEIQUE_CIRCLE or not feique_pojun(selection.controller.profile)):return None
    if root==BAXIA and geometry['shape']!=FRONT_RECTANGLE:return None
    if root==PULAO and (geometry['shape']!=PULAO_SHAPE or not pulao_pojun(selection.controller.profile)):
        return None
    if root==TAIBAI_HUIFENG:
        from native_player_combat_taibai_area import huifeng_enabled
        if not huifeng_enabled(selection.controller.profile):return None
    if root == TAIBAI_YULUO:
        from native_player_combat_taibai_area import enabled
        if not enabled(selection.controller.profile):
            return None
    selected_point_shadow = (root == HEGUANG and selection.phase['kind'] == 'dedicated'
                             and geometry['shape'] == 'selected_point')
    if geometry['shape'] in ('selected_point', 'prefix_selected_only') and not selected_point_shadow:
        return None
    if root == POJUN:
        from native_zhenwu_fusion import SECOND_SHAPE
        if geometry['shape'] != SECOND_SHAPE:return None
    if root == DAFA and selection.cast.get('player_relation') is not None:
        return None
    if root == ROOT and geometry['shape'] != SHAPE:
        return None
    if selected_point_shadow and not selection.targets:
        return None
    anchor = selection.targets[0].physical if selected_point_shadow else None
    service = getattr(selection.owner.c, 'player_combat', None)
    if service is None:
        return None
    relations = service.manager.relations
    with service.manager.registry.lock:
        opponents = relations.combat_opponents(service.lease)
        if not opponents or not service.c.fashion_youyu.publish_current():
            return None
        duel_peer = next((peer for peer, duel, _ in opponents if duel is not None), None)
        peers = (duel_peer,) if duel_peer is not None else tuple(peer for peer, _, _ in opponents)
        admitted = []
        for peer in peers:
            if root==TAIBAI_FEIYAN and peer.actor not in geometry['target_actors']:continue
            if root==SHENDAO_ZHUO and not geometry['radius'] and peer.actor!=geometry['anchor'][0]:continue
            if root in (*COUNTED_PLAYER_ROOTS,TAIBAI_FEIYAN,TAIBAI_CANGLONG,TAIBAI_YUNTAI,TAIBAI_HUIFENG,TAIBAI_YULUO,WUDU_BAOHUN) and peer.actor in {g.target.actor for g in admitted}:continue
            try:
                grant = relations.authorize(service.lease, peer.actor, root=root, flow=selection.phase['flow'],
                                            pojun_second=root == POJUN,
                                            requires_selection=root==TAIBAI_FEIYAN and not geometry['empowered'])
            except (Rejected, TeamRejected):
                continue
            relations.grants.pop(grant.token)
            if grant.battlefield is not None and grant.target_snapshot.context['powers'][0][0] <= 0:
                continue
            position = grant.target_snapshot.context['position']
            if selected_point_shadow:
                inside = (position[3] == anchor[3]
                          and math.dist(position[:3], anchor[:3]) <= LOCAL_HEGUANG_SHADOW_RADIUS_CM)
            else:
                inside = _admitted(geometry, selection.origin, position)
            if inside:
                admitted.append(grant)
        if not admitted:
            return None
        rain_second=(root==TAIBAI_YULUO and selection.phase['skill']==TAIBAI_YULUO_LEAVES[1]
                     and geometry.get('yuluo_pojun') is not True)
        huifeng_qisha=root==TAIBAI_HUIFENG and 16108200 in selection.controller.profile['_knack_deco_groups']
        return admitted[0] if duel_peer is not None and not (rain_second or huifeng_qisha) and root not in COUNTED_PLAYER_ROOTS else tuple(admitted)


def installed(service, batch, visual):
    selection = batch.selection
    if (service.zhenwu_area is not None or service.entry is not selection.controller
        or selection.receipt not in service.host.state['receipts'] or not selection.phase['done']):
        raise ValueError('真人范围须在本段原范围结算安装之后处理')
    from native_career_description_selection import phase_visual
    from native_player_combat_driver import feedback
    packet = feedback(phase_visual(service.entry, selection.phase, visual, selection.context))
    if isinstance(batch.player_wave, tuple):
        service.zhenwu_area = BattlefieldWave(batch, packet, targets=batch.player_wave)
    else:
        service.zhenwu_area = Wave(batch, packet)


def begin_second(service, batch, raw, visual, row, state, changes, motion):
    from native_career_primary_batch import quote
    from native_player_combat_driver import feedback

    selection = batch.selection
    motion_job=motion.proposal.job if motion is not None else None
    if isinstance(batch.player_wave, tuple):
        service.zhenwu_area=BattlefieldSecond(batch,feedback(raw),motion_job=motion_job,
            targets=tuple((relation,None) for relation in batch.player_wave),probe_rng=batch.phase.rng.getstate(),
            replay=(visual,row,state,changes))
        return
    with_hit = quote(selection.owner, selection.controller, raw, visual, selection.phase, row,
                     selection.context, state, changes, player_hits=1, original=batch)
    if (with_hit.actual_hit_count != batch.actual_hit_count
        or with_hit.phase.rng.getstate() != batch.phase.rng.getstate()):
        raise ValueError('破军二段人数倍率不得改变本地已抽取的命中结果')
    service.zhenwu_area = SecondWave(batch, feedback(raw), with_hit=with_hit,
                                   motion_job=motion_job)


def second_batch(service,phase,packet):
    wave = service.zhenwu_area
    if not isinstance(wave, SecondWave) or wave.phase is not phase:
        return None
    if packet != wave.batch.selection.packet or wave.result is None:
        raise ValueError('破军二段本地提交须等待本次同范围真人回执')
    hit, rng, _ = wave.result
    batch = wave.with_hit if hit else wave.batch
    wuqu=wave.batch.selection.source_geometry.get('yuluo_wuqu') is True
    if wuqu or phase['root'] in COUNTED_PLAYER_ROOTS:
        from native_career_primary_batch import quote
        selection=wave.batch.selection;visual,row,state,changes=wave.replay
        batch=quote(selection.owner,selection.controller,packet,visual,phase,row,selection.context,
                    state,changes,player_hits=len(wave.committed),original=wave.batch)
        for token in wave.committed:
            job=service.manager.transfers.jobs[token]
            service.manager.transfers._check(job)
            if not job.target_committed or not job.ack.accepted or not job.ack.value['hit']:
                raise ValueError('技能调息只使用本批已提交的真实玩家命中')
            plan=job.ack.value['plan']
            facts=dict(job.request.payload['source']['facts'],hit=True,damage=plan['damage'],
                       killed=plan['killed'],event_id=selection.receipt+':player:'+str(job.request.target.actor))
            if phase['root']==GAIBANG_ZUIYIN:
                facts.update(zuiyin_player_committed=True,target_player_count=len(wave.committed),
                             player_target_count=len(wave.committed),now=service.entry.clock())
            if phase['root'] in (PULAO,BAXIA,WUDU_FEIQUE):
                facts['player_target_count']=len(wave.committed)
            if wuqu:
                if len(wave.committed)!=1:continue
                facts.update(yuluo_player_hit_group=True,target_player_count=1,player_target_count=1,
                             target_count=batch.actual_hit_count+1)
            batch.phase.builder.add('hit',**facts)
    phase_rng=copy.deepcopy(batch.phase.rng)
    if rng is not None:
        phase_rng.setstate(rng)
    quote_owner=copy.copy(batch.phase.quote_owner);quote_owner.rng=phase_rng
    return replace(batch,phase=replace(batch.phase,rng=phase_rng,quote_owner=quote_owner),player_wave=None)


def _second_result(wave, entry, *, hit=False, rng=None, packets=()):
    from native_career_phase_guard import Settlement
    from native_entry_motion import COMMIT_SECONDS

    settlement = Settlement(wave.batch.selection.packet, wave.phase, wave.motion_job,
                            entry.clock()+COMMIT_SECONDS)
    return replace(wave, result=(hit, rng, tuple(packets)), settlement=settlement)


def _advance_second(service,wave):
    if wave.phase['root']==TIANXIANG_BLOOD:
        if wave.applying or wave.blood_failures or not wave.contacts or service.entry.clock()>=_request_deadline(wave):
            return _blood_second_result(service,wave)
    if wave.applying:
        # 归玄破军首道按实际结算的玩家数减调息，接触后写盘失败的目标不计入。
        if wave.phase['root']==ROOT and wave.phase['ordinal']==2 and len(wave.committed)>=2:
            wave.with_hit.phase.builder.actions.append(dict(kind='cooldown',skill=ROOT,source_root=ROOT,
                trigger_root=ROOT,delta_ms=-1000*min(3,len(wave.committed)-1)))
        return _second_result(wave,service.entry,hit=wave.applied,rng=wave.probe_rng,packets=wave.packets)
    if not wave.contacts or service.entry.clock()>=_request_deadline(wave):
        return _second_result(wave,service.entry,rng=wave.probe_rng)
    from native_career_primary_batch import quote
    selection=wave.batch.selection
    visual,row,state,changes=wave.replay
    batch=quote(selection.owner,selection.controller,selection.packet,visual,selection.phase,row,
        selection.context,state,changes,player_hits=len(wave.contacts),original=wave.batch)
    if (batch.actual_hit_count!=wave.batch.actual_hit_count
        or batch.phase.rng.getstate()!=wave.batch.phase.rng.getstate()):
        raise ValueError('破军二段人数修正改变原NPC命中抽取')
    return replace(wave,with_hit=batch,targets=wave.contacts,applying=True)


def _blood_second_result(service,wave):
    # Contact seals the hit decision, not a cross-owner Store commit. Never
    # shrink that group after an earlier recipient has already committed.
    tx=service.manager.transfers
    players=tuple(sorted(relation.target.actor for relation,_ in wave.contacts))
    committed=[]
    for token in wave.committed:
        job=tx.jobs[token];tx._check(job)
        if not job.target_committed or not job.ack.accepted or not job.ack.value['hit']:
            raise ValueError('绝命伞落盘集合必须有本批真实受方提交回执')
        committed.append(job.request.target.actor)
    committed=tuple(sorted(committed))
    if len(set(committed))!=len(committed) or not set(committed)<=set(players):
        raise ValueError('绝命伞落盘集合必须是去重接触集合的子集')
    stage='apply' if wave.applying else 'contact'
    failures=(*wave.blood_failures,*((stage,relation.target.actor,'original phase deadline exceeded')
        for relation,_ in wave.targets))
    complete=not failures and committed==players
    outcome=dict(complete=complete,status='complete' if complete else 'partial' if committed else 'failed',
        confirmed_players=players,committed_players=committed,
        uncommitted_players=tuple(actor for actor in players if actor not in committed),
        failures=failures,control_basis='frozen_confirmed_contact_players',atomic_across_owners=False,
        policy='LOCAL original contact set is frozen across Store retry; permanent failure retains committed recipients without rollback or retroactive single-player control')
    wave=replace(wave,blood_outcome=outcome)
    return _second_result(wave,service.entry,hit=bool(committed),rng=wave.probe_rng,packets=wave.packets)


def _record_blood_outcome(service,wave,*,local_committed,local_error):
    outcome=dict(wave.blood_outcome,local_phase_committed=local_committed,local_error=local_error)
    if not local_committed:
        outcome.update(complete=False,status='partial' if outcome['committed_players'] else 'failed')
    wave.phase['tianxiang_blood_outcome']=outcome
    wave.batch.selection.cast['tianxiang_blood_outcome']=outcome
    event='player_tianxiang_blood_cohort_completed' if outcome['complete'] else 'player_tianxiang_blood_cohort_incomplete'
    service.host.emit(event,root=wave.phase['root'],flow=wave.phase['flow'],**outcome)


def _commit_second(service,wave):
    from native_entry_world import accept

    raw = wave.batch.selection.packet
    entry = service.entry
    # 所有参与者的结果已确定，只在源连接提交这一份已准备的本地阶段。
    entry._career_phase_settlement = wave.settlement
    try:
        authorized = entry.authorize(raw) is wave.phase
        packets = accept(service.host, raw) if authorized else ()
    finally:
        del entry._career_phase_settlement
    retries = getattr(entry,'_career_phase_retries',{})
    if not wave.phase.get('done') and authorized and raw in retries:
        return ()
    # 同一波施法者的状态与原本地阶段一起落定。提前安装会使正在等待受方的阶段失效。
    if wave.source_combat is not None and entry.scope==wave.source_combat['scope'] and entry is wave.batch.selection.controller:
        status=entry.state['status']
        if combat_status not in status or status[combat_status]['until']<=wave.source_combat['until']:
            status[combat_status]=wave.source_combat
    if wave.phase.get('done'):
        service.zhenwu_area = None
        if wave.phase['root']==TIANXIANG_BLOOD:
            error=wave.phase['tianxiang_blood_local_reason']
            _record_blood_outcome(service,wave,local_committed=error is None,local_error=error)
        if isinstance(wave,BattlefieldSecond) and wave.phase['root'] in (*COUNTED_PLAYER_ROOTS,TAIBAI_YULUO) and any(
            service.manager.transfers.jobs[token].ack.value['plan']['duel_defeat'] for token in wave.committed):
            service.manager.relations.finish(service.lease,'LOCAL_duel_defeat')
        return (*packets,*wave.result[2])
    retries.pop(raw,None)
    service.zhenwu_area = None
    if wave.phase['root']==TIANXIANG_BLOOD:
        _record_blood_outcome(service,wave,local_committed=False,local_error='original source phase cancelled before local commit')
    service.host.emit('player_pojun_second_local_cancelled',flow=wave.phase['flow'],recipient_result=wave.result[0])
    return (*packets,*wave.result[2])


def begin_selected_daofa(service, raw, phase, context, relation):
    """选中真人时，先安装同一阶段的 NPC 伤害，再继续原真人主击和驱影窗口。"""
    from native_career_primary_batch import quote, validate
    from native_career_sequence import resolve_phase_row
    from native_career_image_subject_rebind import prepare_world_install, after_world_install
    from native_dungeon_packets import build_unit_powers
    from native_player_combat_driver import feedback
    import native_career_phase_bridge as bridge

    if service.zhenwu_area is not None:
        return []
    entry = service.entry
    world = service.host
    context = dict(context, private=False)
    state = entry.fresh_state(context['scope'])
    row = resolve_phase_row(entry, phase, context)
    batch = quote(world, entry, raw, raw, phase, row, context, state, {})
    if batch is None:
        raise ValueError('道法天地缺少已付原阶段范围')
    selection = batch.selection
    phase['daofa_area'] = dict(area_geometry=selection.source_geometry, area_origin=selection.origin)
    if not batch.quotes:
        return None
    proposed = bridge.finish(batch.phase, state, batch.phase.facts, None, {}, copy.deepcopy(world.store.state),
        world_draft=batch.world, allocator_start=entry.serial, resolved=True, primary_quotes=batch.quotes)
    validate(batch)
    service.tx.preflight(relation.target)
    world.store._commit(proposed.store)
    result = bridge.installed(proposed)
    entry.state = result['state']
    rebind = prepare_world_install(world, entry, result['world'], source=proposed)
    packets = list(batch.feedback)
    quotes = [*batch.quotes, *result['quotes']]
    packets.extend(world._install_hit(result['world'], quotes, (DAFA, phase['flow']),
        selection.cast, dict(skill_id=phase['skill'])))
    selection.cast['hit'] = False
    after_world_install(rebind)
    world.c.active[1].bag.effect_handler.powers.update(proposed.changes)
    if proposed.changes:
        packets.append(build_unit_powers(entry.actor, powers=proposed.changes))
    packets.extend(result['packets'])
    service.zhenwu_area = Wave(batch, feedback(raw), selected=relation)
    return packets


def _key(root, flow, generation, physical_ordinal, *, battlefield_target=None):
    prefix = {SHENDAO_ZHUO:'shendao-zhuo',SHENDAO_YINGJI:'shendao-yingji',GAIBANG_ZUIYIN:'gaibang-zuiyin',ROOT: 'guixuan', ZHENWU_XP: 'zhenwu-xp', DAFA: 'daofa-area',
              POJUN: 'pojun-second', HEGUANG: 'heguang-area', TAIBAI_XP: 'taibai-xp', TAIBAI_FEIYAN: 'taibai-feiyan', TAIBAI_CANGLONG: 'taibai-canglong', TAIBAI_YUNTAI: 'taibai-yuntai', TAIBAI_YULUO: 'taibai-yuluo', TAIBAI_HUIFENG:'taibai-huifeng', WUDU_BAOHUN:'wudu-baohun', WUDU_FEIQUE:'wudu-feique',
              TIANXIANG_BLOOD: 'tianxiang-blood', PULAO: 'conglong-pulao', BAXIA: 'conglong-baxia'}[root]
    key = f'{prefix}:{flow}:{generation}:{physical_ordinal}'
    return key if battlefield_target is None else f'{key}:{battlefield_target}'


def _once_key(generation, flow):
    return f'once:guixuan_control:{ROOT}:{generation}:{flow}'


def _facts(service, wave, relation):
    entry = service.entry
    selection = wave.batch.selection
    phase = selection.phase
    root = phase['root']
    physical_ordinal = phase['ordinal']
    context = service.context(root, phase['flow'], relation.target.actor)
    facts = dict(context, position=selection.origin, phase=phase['skill'], generation=phase['generation'],
                 ordinal=physical_ordinal, now=entry.clock(), physical_ordinal=physical_ordinal,
                 event_id=_key(root, phase['flow'], phase['generation'], physical_ordinal,
                    battlefield_target=relation.target.actor if relation.battlefield is not None else None),
                 area_receipt=selection.receipt, area_geometry=selection.source_geometry, area_origin=selection.origin,
                 sequence=phase['career_sequence'].sequence.payload_sha256)
    if root == ROOT:
        groups=entry.profile.get('_knack_deco_groups', ())
        facts.update(position=tuple(selection.source_geometry['center']), ordinal=physical_ordinal-1,
            target_count=wave.batch.actual_hit_count, wuqu=18112100 in groups, qisha=18112200 in groups,
            pojun=18112300 in groups, control_used=_once_key(phase['generation'], phase['flow']) in
            entry.state['career_semantics']['0']['once'], defer_guixuan_single=relation.battlefield is not None)
        if facts['pojun']:
            facts.update(target_count=wave.batch.actual_hit_count+1,target_player_count=1,player_target_count=1)
    elif root==SHENDAO_ZHUO:
        facts.update(target_count=wave.batch.actual_hit_count+1,target_player_count=1,player_target_count=1,
            last_phase=True,attack_distance=facts['distance'],distance_cm=facts['distance'],
            effect_owners={'missing_damage':'existing','zhuo_player_effects':'receiver'},
            damage_attempt=True)
    elif root in (SHENDAO_YINGJI,GAIBANG_ZUIYIN):
        facts.update(target_count=wave.batch.actual_hit_count+1,target_player_count=1,player_target_count=1)
    elif root==WUDU_FEIQUE:
        facts.update(position=selection.source_geometry['center'], target_count=wave.batch.actual_hit_count+1,
                     player_target_count=1,target_player_count=1,effect_owners={'wudu_player_control':'receiver'})
    elif root == WUDU_BAOHUN:
        stage = phase['career_sequence'].sequence.plan['stages'][physical_ordinal-1]
        facts['baohun_wire_skill'] = stage.get('wire_skill', stage['skill'])
    elif root in (PULAO,BAXIA):
        stage=phase['career_sequence'].sequence.plan['stages'][physical_ordinal-1]
        facts.update(target_count=wave.batch.actual_hit_count+1,target_player_count=1,player_target_count=1,
                     target_alive=facts['target_powers'][0][0]>0,target_generation=relation.target_snapshot.entry_id,
                     weapon_role='long_blade',sequence_damage_multiplier=stage.get('career_damage_multiplier',1),
                     instant_damage_applied='_current_conglong_instant' in stage['row'])
    elif root==POJUN or selection.source_geometry['shape']==SWORD_SHAPE:
        facts.update(target_count=wave.batch.actual_hit_count+1,target_player_count=1,player_target_count=1)
    elif root == HEGUANG:
        from native_player_combat_heguang import POJUN_REPLACEMENT
        replacement=phase['career_sequence'].sequence.plan.get('ack_spell')==POJUN_REPLACEMENT
        facts.update(target_count=wave.batch.actual_hit_count+1,target_player_count=1,player_target_count=1,
                     zhenwu_empowered_heguang=replacement,last_phase=phase['last'],
                     heguang_replacement=replacement,attack_distance=facts['distance'])
    elif root==TAIBAI_YUNTAI:
        facts.update(input_segment=wave.batch.phase.facts['input_segment'],
                     phase_behavior=phase['behavior'],phase_strike_type=phase['strike_type'],
                     target_count=wave.batch.actual_hit_count+1,target_player_count=1,player_target_count=1)
    elif root==TAIBAI_FEIYAN:
        from native_career_sequence_hits import NS
        ledger=next(node for node in entry.state['status'][NS].values()
                    if node['root']==root and node['flow']==phase['flow']
                    and node['generation']==phase['generation'])
        complete=phase['last'] and all(str(i) in ledger['stages'] for i in ledger['expected'])
        facts.update(target_is_player=True,last_phase=phase['last'],sequence_complete=complete,
                     phase_behavior=phase['behavior'],phase_strike_type=phase['strike_type'])
    elif root==TAIBAI_CANGLONG:
        facts.update(position=selection.source_geometry['center'],area_origin=selection.source_geometry['center'],
                     target_count=wave.batch.actual_hit_count+1,target_player_count=1,player_target_count=1,
                     target_is_player=True,last_phase=phase['last'])
    elif root==TAIBAI_HUIFENG:
        facts.update(target_count=wave.batch.actual_hit_count+1,target_player_count=1,player_target_count=1,
                     phase_behavior=phase['behavior'],phase_strike_type=phase['strike_type'],target_is_player=True)
    elif root == TAIBAI_YULUO:
        facts.update(ordinal=TAIBAI_YULUO_LEAVES.index(phase['skill'])+1,
            phase_behavior=phase['behavior'],phase_strike_type=phase['strike_type'],
            target_count=wave.batch.actual_hit_count+1,target_player_count=1,player_target_count=1)
    elif root == TIANXIANG_BLOOD:
        hp=tuple(facts['target_powers'][0])
        facts.update(target_count=wave.batch.actual_hit_count+1,target_player_count=1,player_target_count=1,
            target_is_player=True,target_is_elite=False,target_hp_before=hp,last_phase=True,
            tianxiang_blood_stage='contact',tianxiang_blood_players=(),tianxiang_blood_contacts=())
    return facts


def _source(service, wave, relation):
    from native_career_phase_sources import caster as source_caster
    from native_career_sequence import resolve_phase_row
    from native_career_damage_modifiers import bind
    from native_dungeon_damage import player_from_profile
    from native_zhenwu_mechanics import evaluate
    if wave.phase['root'] in(SHENDAO_ZHUO,SHENDAO_YINGJI):
        from native_shendao_mechanics import evaluate
    elif wave.phase['root']==GAIBANG_ZUIYIN:
        from native_gaibang_mechanics import evaluate
    elif wave.phase['root']==TIANXIANG_BLOOD:
        from native_tianxiang_mechanics import evaluate
    elif wave.phase['root'] in (WUDU_BAOHUN,WUDU_FEIQUE):
        from native_wudu_mechanics import evaluate

    entry = service.entry
    facts = _facts(service, wave, relation)
    powers = facts['powers']
    caster = player_from_profile(entry.profile, entry.actor, hp=powers[0], dingli=powers[3], position=facts['position'])
    caster = entry.modify_combatant(caster, context=facts)
    row = resolve_phase_row(entry, wave.phase, wave.batch.selection.context)
    if facts['root']==SHENDAO_ZHUO:
        from native_player_combat_shendao_zhuo import area_row
        row=area_row(entry,facts['area_geometry'],facts['target'])
    caster, leaves, _ = source_caster(entry, caster, row)
    if leaves != (facts['phase'],):
        raise ValueError('真武真人范围结算须使用本段唯一原数值技能')
    if facts['root'] in (SHENDAO_ZHUO,PULAO,BAXIA):
        from native_player_combat_phase import quote_source
        modifier=quote_source(entry.profile,entry.state,facts)
    elif facts['root'] in (TAIBAI_XP, TAIBAI_FEIYAN, TAIBAI_CANGLONG, TAIBAI_YUNTAI, TAIBAI_YULUO, TAIBAI_HUIFENG):
        from native_player_combat_phase import taibai_hit_caster
        from native_player_combat_taibai_area import modifiers
        caster = taibai_hit_caster(caster, caster.skill_catalog['nodes'][str(facts['phase'])])
        modifier = modifiers(entry.profile, entry.state, facts)
    else:
        math_plan = evaluate('before_damage', entry.profile, entry.state, facts)
        modifier = bind(math_plan.modifiers, actor=entry.actor, target=facts['target'], root=facts['root'],
                        skill=facts['phase'], scope=facts['scope'], flow=facts['flow'], generation=facts['generation'],
                        phase='default:' + str(facts['physical_ordinal']))
    return dict(caster=asdict(caster), career=asdict(modifier), event=None, facts=facts)


def _recount_yuluo(source,relation):
    from native_player_combat_taibai_area import modifiers
    snapshot=relation.source_snapshot
    source['career']=asdict(modifiers(snapshot.profile,snapshot.state,source['facts']))


def _recount_conglong(source,previous,profile):
    from native_conglong_mechanics import count_bonus
    facts=source['facts'];root=facts['root']
    before=count_bonus(root,profile,previous['facts']['target_count'])[1]
    after=count_bonus(root,profile,facts['target_count'])[1]
    source['career']['damage_factor']=previous['career']['damage_factor']*after/before


def _field_key(flow, generation, at, *, battlefield_target=None):
    key = f'pojun-field:{flow}:{generation}:{float(at).hex()}'
    return key if battlefield_target is None else f'{key}:{battlefield_target}'


def _field_source(service, wave, relation):
    from native_zhenwu_fusion import pulse_node, pulse_multiplier
    from native_zhenwu_mechanics import attack_passives
    from native_career_damage_modifiers import bind
    from native_career_internal_injury import derived_modifiers
    from native_dungeon_damage import player_from_profile

    entry = service.entry
    phase = wave.phase
    center = wave.facts['position']
    facts = service.context(POJUN, phase['flow'], relation.target.actor)
    facts.update(wave.facts, phase=POJUN, generation=phase['generation'], ordinal=0, physical_ordinal=0,
        area_origin=center, area_geometry=dict(shape=FIELD_SHAPE, center=center, source_root=POJUN, source_skill=POJUN),
        event_id=_field_key(phase['flow'], phase['generation'], wave.facts['pulse_at'],
                            battlefield_target=relation.target.actor if relation.battlefield is not None else None))
    powers = facts['powers']
    caster = player_from_profile(entry.profile, entry.actor, hp=powers[0], dingli=powers[3], position=center)
    caster = replace(entry.modify_combatant(caster, context=facts), attack_source_actor=0)
    caster.skill_catalog['nodes'][str(POJUN)] = pulse_node(entry, POJUN)
    values = dict(damage_multiplier=pulse_multiplier(POJUN, facts['target_player_count']), dingli_multiplier=0)
    values.update((field, value) for _, field, value, _ in attack_passives(entry.profile,powers[10][0]))
    values = derived_modifiers(entry, dict(now=facts['pulse_at']), values)
    modifier = bind(values,
        actor=entry.actor, target=facts['target'], root=POJUN, skill=POJUN, scope=facts['scope'],
        flow=phase['flow'], generation=phase['generation'], phase='field')
    return dict(caster=asdict(caster), career=asdict(modifier), event=None, facts=facts)


def _request_deadline(wave):
    deadline = wave.phase['expires']
    if isinstance(wave,SecondWave) and wave.motion_job is not None:
        deadline = min(deadline,wave.motion_job.commit_deadline)
    return deadline


def _next_battlefield(wave):
    return replace(wave, targets=wave.targets[1:], payload=None) if len(wave.targets) > 1 else None


def _battlefield_feedback(wave, rows):
    if isinstance(wave, FieldWave):
        from native_zhenwu_fusion import pulse_feedback
        return pulse_feedback(wave.visual, rows)
    from native_dungeon_packets import append_damage_feedback
    return tuple(append_damage_feedback(wave.visual, rows[i:i + 64]) for i in range(0, len(rows), 64))


def _show_field_npc_damage(service, wave, packets):
    from npc_terrain import show_native_damage_if_missing
    for packet in packets:
        show_native_damage_if_missing(service.host.terrain, wave.facts['scope'], packet)


def _end_feiyan_wave(entry,phase):
    from native_career_sequence_immunity import end
    end(entry.state['status']['career_effect_leases'],
        dict(cast_key=f"{TAIBAI_FEIYAN}:{phase['flow']}:{phase['generation']}"),entry.scope)

def resume(service):
    wave = service.zhenwu_area
    if wave is None or service.tx.blocked:
        return ()
    if isinstance(wave,SecondWave) and wave.result is not None:
        return _commit_second(service,wave)
    if wave.payload is not None:
        return ()
    cohort=isinstance(wave,BattlefieldSecond)
    if cohort and (not wave.targets or service.entry.clock()>=_request_deadline(wave)):
        service.zhenwu_area=_advance_second(service,wave)
        return ()
    relations = service.manager.relations
    field = isinstance(wave, FieldWave)
    battlefield = isinstance(wave, BattlefieldWave)
    if field:
        actor, token, entry_id, duel, battlefield_side, _ = wave.targets[0]
    else:
        if cohort:
            expected=wave.targets[0][0]
        elif battlefield:
            expected=wave.targets[0]
        else:
            expected=wave.selected or wave.batch.player_wave
        actor, token, entry_id, duel = expected.target.actor, expected.target.token, expected.target_snapshot.entry_id, expected.duel
        battlefield_side = expected.battlefield_facts
    grant = None
    try:
        service.c.fashion_youyu.publish_current()
        grant = relations.authorize(service.lease, actor, root=wave.phase['root'], flow=wave.phase['flow'],
                                    field_pulse=field,pojun_second=cohort,
                                    requires_selection=False if field else expected.requires_selection)
        if grant.duel != duel or grant.target.token != token or grant.target_snapshot.entry_id != entry_id:
            raise TransferRejected('真武原范围目标身份已改变')
        if grant.battlefield_facts != battlefield_side:
            raise TransferRejected('真武范围目标的原战场阵营已改变')
        if (battlefield or field or cohort) and grant.target_snapshot.context['powers'][0][0] <= 0:
            raise TransferRejected('真武范围目标已经倒地')
        service.relations[grant.target.actor] = grant
        if not field and wave.selected is not None:
            from native_player_combat_phase import prepare_source
            from native_player_combat_service import _encode_source
            phase = wave.phase
            context = service.context(DAFA, phase['flow'], grant.target.actor)
            check_target(phase['daofa_area'], context['target_position'])
            source = prepare_source(service.host, service.entry, phase, context)
            key = f'player:{DAFA}:{phase["flow"]}:{phase["generation"]}:{phase["ordinal"]}'
            payload = dict(relation=grant.token, source=_encode_source(source), rng=service.host.rng.getstate(),
                           key=key, source_snapshot=grant.source_snapshot.signature)
            service.sources[key] = source
            service.raw[key] = wave.visual
            try:
                service.tx.submit(key, grant.target, payload, deadline=phase['expires'])
            except (Rejected, TeamRejected, TransferRejected):
                service.sources.pop(key)
                service.raw.pop(key)
                raise
            relations.grants.pop(expected.token, None)
            service.zhenwu_area = None
            return ()
        extras={}
        if cohort and wave.applying:
            token=wave.targets[0][1]
            tx=service.manager.transfers
            previous=tx.jobs[token]
            tx._check(previous)
            if (previous.status!='settled' or not previous.contact_verified or not previous.ack.value['hit']
                or previous.request.target.lease_token!=grant.target.token):
                raise ValueError('破军二段须结算本队列已确认的受方命中')
            source=copy.deepcopy(previous.request.payload['source'])
            player_count=len(wave.contacts)
            source['facts'].update(target_count=wave.batch.actual_hit_count+player_count,
                target_player_count=player_count,player_target_count=player_count,event_id=previous.request.key.removesuffix(':contact'))
            if wave.phase['root'] == TIANXIANG_BLOOD:
                source['facts'].update(tianxiang_blood_stage='apply',
                    tianxiang_blood_players=tuple(sorted({r.target.actor for r,_ in wave.contacts})),
                    tianxiang_blood_contacts=tuple(token for _,token in wave.contacts))
            elif wave.phase['root']==SHENDAO_YINGJI:
                from native_shendao_mechanics import yingji_multiplier
                profile=grant.source_snapshot.profile
                prior=previous.request.payload['source']['facts']
                source['career']['damage_factor']*=yingji_multiplier(profile,source['facts'])/yingji_multiplier(profile,prior)
            elif wave.phase['root']==HEGUANG:
                from native_player_combat_heguang import pojun_area_multiplier
                source['career']['damage_factor']*=pojun_area_multiplier(player_count)
            elif wave.phase['root']==GAIBANG_ZUIYIN:
                from native_gaibang_zuiyin import damage_factor
                source['career']['damage_factor']*=damage_factor(player_count)
            elif wave.phase['root']==WUDU_FEIQUE:
                from native_wudu_mechanics import feique_player_multiplier
                source['career']['damage_factor']*=feique_player_multiplier(player_count)
            elif wave.phase['root'] in (PULAO,BAXIA):
                _recount_conglong(source,previous.request.payload['source'],grant.source_snapshot.profile)
            elif wave.phase['root'] == TAIBAI_YULUO:
                _recount_yuluo(source,grant)
            elif wave.phase['root']!=SHENDAO_ZHUO:
                from native_zhenwu_fusion import pojun_second_multiplier
                source['career']['damage_factor']*=pojun_second_multiplier(player_count)
            rng=previous.request.payload['rng']
            extras['pojun_apply']=token
        else:
            source = _field_source(service, wave, grant) if field else _source(service, wave, grant)
            rng = wave.batch.phase.rng.getstate() if isinstance(wave,SecondWave) else service.host.rng.getstate()
            if cohort:
                source['facts']['event_id']+=':contact'
                extras['pojun_probe']=True
                rng=wave.probe_rng
        facts = source['facts']
        check_target(facts, facts['target_position'])
        payload = dict(relation=grant.token, source=source, rng=rng, key=facts['event_id'],
                       source_snapshot=grant.source_snapshot.signature,**extras)
        service.zhenwu_area = replace(wave, payload=payload)
        service.tx.submit(payload['key'], grant.target, payload, deadline=_request_deadline(wave))
    except (Rejected, TeamRejected, TransferRejected) as error:
        if grant is not None:
            relations.grants.pop(grant.token, None)
            if service.relations.get(grant.target.actor) is grant:
                service.relations.pop(grant.target.actor)
        if (isinstance(wave,(FieldWave,SecondWave,BattlefieldWave)) and service.entry.clock()<_request_deadline(wave)
            and str(error) in ('目标正在结算自己的已付款主击','先处理本owner已收到的玩家命中')):
            service.zhenwu_area = wave
            return ()
        service.host.emit('player_zhenwu_area_peer_excluded', root=wave.phase['root'], flow=wave.phase['flow'], reason=str(error))
        if cohort:
            failures=wave.blood_failures
            if wave.phase['root']==TIANXIANG_BLOOD:
                failures=(*failures,('apply' if wave.applying else 'contact',actor,str(error)))
            service.zhenwu_area=replace(wave,targets=wave.targets[1:],payload=None,blood_failures=failures)
            return ()
        if battlefield or field:
            service.zhenwu_area = _next_battlefield(wave)
            if service.zhenwu_area is not None:
                return ()
            if field:
                packets = _battlefield_feedback(wave, wave.damage_rows)
                _show_field_npc_damage(service, wave, packets)
                return packets
            with relations.registry.lock:
                local, single = _battlefield_single(service, wave, wave.connected)
                _install_single(service, single)
                if (wave.phase['root']==TAIBAI_HUIFENG or
                    wave.phase['root']==TAIBAI_YULUO and wave.phase['skill']==TAIBAI_YULUO_LEAVES[0]):
                    from native_player_combat_taibai_area import group_effect
                    local=group_effect(service,wave,wave.connected)
            feedback=(*_install_local(local,cooldowns=service.host.cooldowns), *_battlefield_feedback(wave, wave.damage_rows))
            if wave.phase['root']==TAIBAI_FEIYAN and wave.phase['last']:
                from native_taibai_current_source import finish_feiyan_visual
                _end_feiyan_wave(service.entry,wave.phase)
                feedback=(*feedback,*finish_feiyan_visual(service.entry,wave.phase))
            return feedback
        if isinstance(wave,SecondWave):
            service.zhenwu_area = _second_result(wave, service.entry)
            return ()
        if not field and wave.selected is not None:
            relations.grants.pop(expected.token, None)
            wave.phase['done'] = True
            wave.batch.selection.cast['hit'] = True
            service.entry.cancel('player_daofa_area_target_unavailable')
        result = _local_single(service, wave) if wave.phase['root'] == ROOT else None
        service.zhenwu_area = None
        if wave.phase['root']==TAIBAI_FEIYAN and wave.phase['last']:
            from native_taibai_current_source import finish_feiyan_visual
            _end_feiyan_wave(service.entry,wave.phase)
            return finish_feiyan_visual(service.entry,wave.phase)
        return _install_local(result)
    return ()


def validate_request(service, relation, request):
    if service.lease is relation.source:
        wave = service.zhenwu_area
        second = isinstance(wave, SecondWave)
        rng = wave.batch.phase.rng.getstate() if second else service.host.rng.getstate()
        if isinstance(wave,BattlefieldSecond):
            rng=(service.manager.transfers.jobs[wave.targets[0][1]].request.payload['rng']
                 if wave.applying else wave.probe_rng)
        if wave.payload != request.payload or request.deadline != _request_deadline(wave) or request.payload['rng'] != rng:
            raise ValueError('真武真人请求未绑定原范围结算凭据')
        if isinstance(wave, FieldWave):
            _validate_field(relation, wave.payload['source']['facts'], request)
        elif second:
            from native_career_primary_batch import validate
            validate(wave.batch)
        elif wave.batch.selection.receipt not in service.host.state['receipts']:
            raise ValueError('真武真人请求缺少原范围结算凭据')


def _validate_field(relation, facts, request):
    from native_zhenwu_fusion import FIELD
    snapshot = relation.source_snapshot
    field = snapshot.state['career_semantics']['0']['statuses'].get(FIELD)
    at = facts['pulse_at']
    if (field is None or field['source'] != POJUN or field['cast_key'] != facts['daquying_cast']
        or field['cast_key'] != f'{POJUN}:{facts["generation"]}:{facts["flow"]}'
        or not at < field['until'] or field['next_tick'] != at+1 or request.deadline != at+1
        or tuple(field['position']) != facts['position'] or tuple(snapshot.context['scope']) != facts['scope']
        or not isinstance(facts['target_count'], int) or not isinstance(facts['target_player_count'], int)
        or not 1<=facts['target_player_count']<=facts['target_count']
        or facts['player_target_count']!=facts['target_player_count']
        or request.key != _field_key(facts['flow'], facts['generation'], at,
                                     battlefield_target=relation.target.actor if relation.battlefield is not None else None)):
        raise ValueError('破军真人阵伤请求的已提交脉冲不符')


def bind_request(relation, request):
    facts = request.payload['source']['facts']
    root = relation.root
    ordinal = facts['ordinal']
    profile = relation.source_snapshot.profile
    groups = profile.get('_knack_deco_groups', ())
    geometry = facts['area_geometry']
    pulse = root == POJUN and ordinal == 0
    battlefield_target = relation.target.actor if relation.battlefield is not None else None
    key = (_field_key(relation.flow, facts['generation'], facts['pulse_at'], battlefield_target=battlefield_target) if pulse else
           _key(root, relation.flow, facts['generation'], facts['physical_ordinal'],
                battlefield_target=battlefield_target))
    probe=request.payload.get('pojun_probe') is True
    apply=request.payload.get('pojun_apply')
    rain_second=root==TAIBAI_YULUO and ordinal==2
    cohort=(relation.battlefield is not None or root in COUNTED_PLAYER_ROOTS
            or rain_second and geometry.get('yuluo_pojun') is not True)
    scales_with_players=(rain_second or root==POJUN and not pulse or root==DAFA and geometry['shape']==SWORD_SHAPE
                         or root==ROOT and 18112300 in groups
                          or root in COUNTED_PLAYER_ROOTS)
    if scales_with_players:
        player_count=facts['target_player_count']
        if (not 1<=player_count<=facts['target_count'] or facts['player_target_count']!=player_count
            or (probe or not cohort) and player_count!=1):
            raise ValueError('破军二段真人命中人数与原作用范围不符')
    if cohort and scales_with_players:
        if probe == (apply is not None):raise ValueError('破军二段需一次原接触或已接触伤害')
        if probe:
            key+=':contact'
        else:
            tx=relation.service.transfers
            original=tx.jobs[apply]
            tx._check(original)
            contact=original.request
            preserved=copy.deepcopy(contact.payload['source'])
            preserved['facts'].update(target_count=facts['target_count'],target_player_count=player_count,
                player_target_count=player_count,event_id=key)
            if root == TIANXIANG_BLOOD:
                preserved['facts'].update(tianxiang_blood_stage='apply',
                    tianxiang_blood_players=facts['tianxiang_blood_players'],
                    tianxiang_blood_contacts=facts['tianxiang_blood_contacts'])
                players=[]
                for token in facts['tianxiang_blood_contacts']:
                    job=tx.jobs[token];tx._check(job);contact_facts=job.request.payload['source']['facts']
                    if (job.status!='settled' or not job.contact_verified or not job.ack.accepted
                        or not job.ack.value['hit']
                        or job.request.source is not request.source or contact_facts['root']!=root
                        or contact_facts['flow']!=facts['flow'] or contact_facts['generation']!=facts['generation']
                        or contact_facts['area_receipt']!=facts['area_receipt']
                        or contact_facts['area_geometry']!=geometry):
                        raise ValueError('绝命伞最终集合含非本批真实玩家命中回执')
                    players.append(job.request.target.actor)
                if (tuple(sorted(players))!=facts['tianxiang_blood_players']
                    or len(set(players))!=len(players) or apply not in facts['tianxiang_blood_contacts']):
                    raise ValueError('绝命伞须按同批实际玩家actor去重，不能重复回执或混入NPC')
            elif root==SHENDAO_YINGJI:
                from native_shendao_mechanics import yingji_multiplier
                preserved['career']['damage_factor']*=yingji_multiplier(profile,facts)/yingji_multiplier(profile,contact.payload['source']['facts'])
            elif root==HEGUANG:
                from native_player_combat_heguang import pojun_area_multiplier
                preserved['career']['damage_factor']*=pojun_area_multiplier(player_count)
            elif root==GAIBANG_ZUIYIN:
                from native_gaibang_zuiyin import damage_factor
                preserved['career']['damage_factor']*=damage_factor(player_count)
            elif root==WUDU_FEIQUE:
                from native_wudu_mechanics import feique_player_multiplier
                preserved['career']['damage_factor']*=feique_player_multiplier(player_count)
            elif root in (PULAO,BAXIA):
                _recount_conglong(preserved,contact.payload['source'],profile)
            elif root == TAIBAI_YULUO:
                _recount_yuluo(preserved,relation)
            elif root!=SHENDAO_ZHUO:
                from native_zhenwu_fusion import pojun_second_multiplier
                preserved['career']['damage_factor']*=pojun_second_multiplier(player_count)
            if (original.status!='settled' or not original.contact_verified or not original.ack.value['hit']
                or contact.key!=key+':contact' or contact.source is not request.source or contact.target is not request.target
                or contact.payload['rng']!=request.payload['rng'] or preserved!=request.payload['source']):
                raise ValueError('破军二段结算须保持本受方原接触数值')
    elif probe or apply is not None:
        raise ValueError('原接触阶段仅用于枭野破军二段')
    if (facts['root'] != root or facts['target'] != relation.target.actor or facts['flow'] != relation.flow
        or facts['scope'] != tuple(relation.source_snapshot.context['scope'])
        or (not pulse and facts['generation'] != relation.source_snapshot.generation)
        or geometry['source_root'] != root or geometry['source_skill'] != facts['phase']
        or request.key != key):
        raise ValueError('真人原范围请求的技能、场景或阶段身份改变')
    if pulse:
        # A permitted concurrent cast can advance Entry. The committed field
        # keeps its own generation, authenticated by _validate_field below.
        if (facts['generation'] > relation.source_snapshot.generation
            or geometry['shape'] != FIELD_SHAPE or tuple(geometry['center']) != facts['position']
            or ordinal != 0 or facts['physical_ordinal'] != 0 or facts['phase'] != POJUN):
            raise ValueError('破军阵伤范围或结算段改变')
        _validate_field(relation, facts, request)
    elif root == POJUN:
        from native_zhenwu_fusion import SECOND_SHAPE
        strike=relation.source_snapshot.state['career_semantics']['0']['statuses'].get('daquying_strike')
        if (strike is None or strike['cast_key']!=f'{POJUN}:{facts["generation"]}:{facts["flow"]}'
            or geometry['shape']!=SECOND_SHAPE or ordinal!=1 or facts['physical_ordinal']!=1
            or facts['phase']!=POJUN or not 1<=facts['target_count']<=256
            or geometry['native_arrival_verified'] is not False):
            raise ValueError('破军二段真人命中须绑定原已签发地形路径')
    elif root == ROOT:
        from native_career_description_selection import guixuan_wave_count
        if (facts['phase'] != ENERGY or facts['physical_ordinal'] != ordinal + 1
            or not 1 <= ordinal <= guixuan_wave_count(profile)
            or facts['wuqu'] != (18112100 in groups) or facts['qisha'] != (18112200 in groups)
            or facts['pojun'] != (18112300 in groups) or geometry['moving'] != (facts['qisha'] or facts['pojun'])
            or facts['defer_guixuan_single'] is not (relation.battlefield is not None)
            or geometry['shape'] != SHAPE or facts['position'] != geometry['center']):
            raise ValueError('归玄真人请求的原剑气段身份改变')
    elif root == ZHENWU_XP:
        if (not 1 <= ordinal <= len(ZHENWU_XP_LEAVES) or facts['physical_ordinal'] != ordinal
            or facts['phase'] != ZHENWU_XP_LEAVES[ordinal-1] or facts['position'] != facts['area_origin']):
            raise ValueError('天地不仁真人请求的原杀意序列改变')
    elif root == TAIBAI_XP:
        if (not 1 <= ordinal <= len(TAIBAI_XP_STAGES) or ordinal == 5
            or facts['physical_ordinal'] != ordinal
            or facts['phase'] != TAIBAI_XP_STAGES[ordinal-1]
            or facts['position'] != facts['area_origin']):
            raise ValueError('剑履山河玩家命中须绑定原杀意序列的伤害阶段')
        check_target(facts, relation.target_snapshot.context['position'])
    elif root == HEGUANG:
        from native_player_combat_heguang import POJUN_AREA_SHAPE, pojun_area_enabled
        replacement=facts.get('heguang_replacement',False)
        count=1
        if (type(replacement)is not bool or not pojun_area_enabled(profile) or facts['phase'] != HEGUANG
            or not 1 <= ordinal <= count or facts['physical_ordinal'] != ordinal
            or facts['zhenwu_empowered_heguang'] is not replacement or facts['last_phase'] is not (ordinal==count)
            or facts['position'] != facts['area_origin']
            or geometry['shape'] != POJUN_AREA_SHAPE):
            raise ValueError('和光破军真人请求须绑定原前方范围本体阶段')
        check_target(facts, relation.target_snapshot.context['position'])
    elif root==GAIBANG_ZUIYIN:
        from native_gaibang_zuiyin import enabled,SHAPE as ZUIYIN_SHAPE,POLICY
        status=relation.source_snapshot.state['career_semantics']['3']['statuses'].get(
            f'cast:{root}:{facts["flow"]}:{facts["generation"]}')
        if (not enabled(profile) or status is None or status.get('branch')!='pojun_area'
            or tuple(status['center'])!=tuple(geometry['center']) or geometry['shape']!=ZUIYIN_SHAPE
            or geometry['policy']!=POLICY or ordinal!=1 or facts['phase']!=root or facts['physical_ordinal']!=1):
            raise ValueError('醉饮破军玩家命中须绑定本次已付款选区')
        check_target(facts,relation.target_snapshot.context['position'])
    elif root==WUDU_FEIQUE:
        if (not feique_pojun(profile) or root not in profile['skills'] or facts['phase']!=WUDU_FEIQUE_FORM
            or facts['physical_ordinal']!=1 or ordinal!=1 or geometry['shape']!=FEIQUE_CIRCLE
            or (geometry['radius'],geometry['height'])!=(FEIQUE_RADIUS,FEIQUE_HEIGHT)
            or facts['position']!=geometry['center'] or facts['target_is_player'] is not True):
            raise ValueError('飞雀破军须按原地面子段的落点、半径和高度处理玩家命中')
        check_target(facts,relation.target_snapshot.context['position'])
    elif root == WUDU_BAOHUN:
        wire_skills = (17101109,17101209) if feique_pojun(profile) else LEAVES[root]
        if (profile['id']!=5 or root not in profile['skills'] or ordinal!=1
            or (facts['phase'],facts['baohun_wire_skill']) not in zip(LEAVES[root],wire_skills)
            or geometry['shape']!='round' or geometry['range']!=460 or geometry['scalar_max']!=460
            or geometry['center']!=facts['area_origin'] or facts['position']!=facts['area_origin']):
            raise ValueError('爆魂诀须绑定本次已施放子段的原4.6米圆形范围')
        check_target(facts,relation.target_snapshot.context['position'])
    elif root==BAXIA:
        from native_conglong_description_source import player_baxia_row
        _,row=player_baxia_row(relation)
        if (profile['id']!=10 or root not in profile['skills'] or facts['phase']!=root
            or ordinal!=1 or facts['physical_ordinal']!=1 or facts['position']!=facts['area_origin']
            or geometry['center']!=facts['area_origin'] or geometry['shape']!=FRONT_RECTANGLE
            or (geometry['length'],geometry['width'],geometry['height'])!=(row['selection']['range'],400,300)):
            raise ValueError('霸下斩须使用本次已付款的首段前方矩形和珑铸增距')
        check_target(facts,relation.target_snapshot.context['position'])
    elif root==PULAO:
        if (not pulao_pojun(profile) or facts['phase']!=PULAO or ordinal!=1 or facts['physical_ordinal']!=1
            or geometry['shape']!=PULAO_SHAPE or geometry['radius']!=600 or geometry['scalar_max']!=2500
            or facts['position']!=facts['area_origin']):
            raise ValueError('裂蒲牢破军须使用原前方选区与唯一施放阶段')
        check_target(facts,relation.target_snapshot.context['position'])
    elif root==SHENDAO_ZHUO:
        from native_player_combat_shendao_zhuo import area_enabled,SHAPE as ZHUO_SHAPE,RADIUS
        if (not area_enabled(profile) or ordinal!=1 or facts['physical_ordinal']!=1
            or facts['phase']!=root or facts['position']!=facts['area_origin']
            or geometry['shape']!=ZHUO_SHAPE or geometry['radius']!=RADIUS):
            raise ValueError('啄君眸破军须绑定已付款阶段、原所选目标和范围')
        check_target(facts,relation.target_snapshot.context['position'])
    elif root==SHENDAO_YINGJI:
        if (profile['id']!=8 or facts['phase']!=root or ordinal!=1 or facts['physical_ordinal']!=1
            or facts['position']!=facts['area_origin'] or geometry['center']!=facts['area_origin']
            or geometry['shape']!='LOCAL_ShenDao_Yingji_rectangle'
            or (geometry['length'],geometry['width'],geometry['height'])!=(900,400,300)):
            raise ValueError('鹰击长空须绑定原前方范围与唯一伤害段')
        check_target(facts,relation.target_snapshot.context['position'])
    elif root == TIANXIANG_BLOOD:
        from native_tianxiang_current_source import validate_blood_facts
        validate_blood_facts(relation,facts)
        check_target(facts, relation.target_snapshot.context['position'])
    elif root==TAIBAI_YUNTAI:
        from native_career_area_owner import geometry as original_geometry
        from native_player_combat_weiming import reader
        entry=reader(profile,relation.source.actor,relation.service.registry.clock)
        segment=facts['input_segment']
        if (type(segment)is not int or not 1<=segment<=3 or facts['phase']!=LEAVES[root][segment-1]
            or ordinal!=1 or facts['physical_ordinal']!=1 or facts['position']!=facts['area_origin']):
            raise ValueError('云台三落须绑定本次实际输入的原子段')
        from native_taibai_current_source import shifted_area_row
        expected=original_geometry(shifted_area_row(entry.stage_row(root,facts['phase'])))
        direction=geometry['direction_radians'];origin=facts['area_origin']
        expected.update(center=(origin[0]+math.cos(direction)*expected['distanceOffset'],
                                origin[1]+math.sin(direction)*expected['distanceOffset'],origin[2],origin[3]),
                        direction_radians=direction,source_root=root,source_skill=facts['phase'],
                        damage_authority_granted=False)
        if geometry!=expected:raise ValueError('云台三落范围须保持原子段的形状、偏移和高差')
        check_target(facts,relation.target_snapshot.context['position'])
    elif root==TAIBAI_HUIFENG:
        from native_player_combat_taibai_area import validate_huifeng_facts
        validate_huifeng_facts(relation,facts)
        check_target(facts,relation.target_snapshot.context['position'])
    elif root==TAIBAI_FEIYAN:
        from native_taibai_player_feiyan import validate_facts
        validate_facts(relation,facts)
        check_target(facts,relation.target_snapshot.context['position'])
    elif root==TAIBAI_CANGLONG:
        from native_player_combat_taibai_area import validate_canglong_facts
        validate_canglong_facts(relation,facts)
        check_target(facts,relation.target_snapshot.context['position'])
    elif root == TAIBAI_YULUO:
        from native_player_combat_taibai_area import validate_facts
        validate_facts(relation, facts, applying=apply is not None)
        check_target(facts, relation.target_snapshot.context['position'])
    else:
        leaves=SWORD_LEAVES if geometry['shape']==SWORD_SHAPE else LEAVES[DAFA]
        if (ordinal != 1 or facts['physical_ordinal'] != ordinal or facts['phase'] not in leaves
            or facts['position'] != facts['area_origin']):
            raise ValueError('道法天地真人请求的原手动连击阶段改变')
    return facts['physical_ordinal'], tuple(facts['position']), _stamp(facts)


def request_facts(relation, facts):
    if relation.zhenwu_area is None or relation.zhenwu_area[2] != _stamp(facts):
        raise ValueError('真武范围命中须使用原已签发的阶段事实')
    return facts


def control_kind(facts):
    if facts['pojun']:
        return None
    if facts['wuqu'] and facts['ordinal'] == 1:
        return 'suppression'
    if not facts['defer_guixuan_single'] and facts['target_count'] == 0 and not facts['control_used']:
        return 'knockdown'
    return None


def gather_intent(relation, transition, incoming, plan, facts):
    if not facts['qisha'] or not plan['hits'][0]['hit'] or plan['killed'] or plan['duel_defeat']:
        return None
    from native_player_combat_control import _resisted
    entry = transition.controller.entry
    if _resisted(entry, transition, incoming, plan['quoted_at']):
        return None
    return dict(event=relation.request_token, duel=relation.duel, scope=incoming.scope,
                origin=tuple(transition.controller.context['position']), center=tuple(facts['position']),
                battlefield=relation.battlefield_facts)


def poll_gather(service):
    gather = service.zhenwu_gather
    if gather is None:
        return ()
    from native_entry_motion import MAX_DRIFT, QUERY_SECONDS
    from native_career_counter_motion import grounded_path
    from native_player_combat_control import _array_ward, _immune_lease, superarmor
    from native_player_combat_pojun_field import discard_competing_pulls
    from native_raid_actor_protocol import build_move

    entry = service.entry
    host = service.host
    now = entry.clock()
    sample = host._sample()
    relations = service.manager.relations
    field_scope = (*service.tx.binding.scope[:3], 0)
    source_token = gather.field_source
    if gather.field_key is not None:
        from native_zhenwu_fusion import FIELD
        valid = (gather.scope == field_scope and any(
            source.lease.token == source_token and area['cast_key'] == gather.field_key
            for source, area in relations.liyuan_opponents(service.lease, FIELD)))
    elif gather.battlefield is None:
        valid = (gather.scope == service.tx.binding.scope
                 and relations.members.get(service.lease.token) == gather.duel)
    else:
        with relations.registry.lock:
            job = service.manager.transfers.jobs.get(gather.event)
            valid = job is not None and job.request.target is service.tx.binding and gather.scope == field_scope
            if valid:
                source_token = job.request.source.lease_token
    if valid and gather.battlefield is not None:
        valid = any(peer.token == source_token and sides is not None
                    and tuple(battlefield_side_facts(side) for side in sides) == gather.battlefield
                    for peer, _, sides in relations.combat_opponents(service.lease, incoming=True))
    if valid:
        from native_taibai_player_poxue_effects import published_control_suppressed
        if source_token is None:
            source_token = service.manager.transfers.jobs[gather.event].request.source.lease_token
        valid = not published_control_suppressed(relations, source_token, now)
    if (now >= gather.until or not valid
        or host.store.state.powers[0][0] <= 0 or sample is None or host.terrain is None):
        service.zhenwu_gather = None
        return ()
    origin = tuple(sample['physical_position']) + (sample['position'][3],)
    state = entry.fresh_state(gather.scope)
    if (origin[3] != gather.center[3] or math.dist(origin[:3], gather.center[:3]) > gather.radius
        or math.dist(origin[:3], gather.origin[:3]) > MAX_DRIFT
        or _immune_lease(entry, state, gather.scope, now) or superarmor(entry, state, gather.scope, now)
        or _array_ward(host, entry, gather.scope, origin, now)):
        service.zhenwu_gather = None
        return ()
    dx, dy = gather.center[0] - origin[0], gather.center[1] - origin[1]
    if round(math.hypot(dx, dy)) == 0:
        service.zhenwu_gather = None
        discard_competing_pulls(service, gather)
        return ()
    if gather.ticket is None:
        key = _stamp(gather.event)[:24]
        points = tuple(dict(key=f'zhenwu-gather:{key}:{i}', x=round(origin[0] + dx*i/3),
                       y=round(origin[1] + dy*i/3), layer=origin[3]) for i in range(4))
        ticket = host.terrain.request(gather.scope[2], entry.actor, gather.scope[1], list(points), sample['position'][2])
        service.zhenwu_gather = replace(gather, origin=origin, points=points, ticket=ticket,
            until=min(gather.until, now + QUERY_SECONDS)) if ticket else None
        return ()
    response = host.terrain.take(gather.ticket)
    if response is None:
        return ()
    service.zhenwu_gather = None
    event_prefix = 'player_guixuan' if gather.root == ROOT else 'player_pojun'
    try:
        path = grounded_path(host, gather.scope, gather.points, sample, response)
    except ValueError as error:
        host.emit(event_prefix+'_gather_rejected', source_event=gather.event, reason=str(error))
        return ()
    if len(path) <= 1 or path[0] == path[-1]:
        return ()
    direction = math.atan2(path[-1][1] - path[0][1], path[-1][0] - path[0][0])
    packet = build_move(entry.actor, path, direction, speed=600)
    discard_competing_pulls(service, gather)
    host.emit(event_prefix+'_gather_issued', source_event=gather.event, endpoint=path[-1], arrival_verified=False)
    return (packet,)


def _local_single(service, wave):
    """真人未实际命中时，已提交的唯一 NPC 恢复本次势沉。"""
    from native_career_effects import prepare, validate
    from native_career_target_registry import bind
    from native_zhenwu_mechanics import evaluate

    if wave.batch.actual_hit_count != 1:
        return None
    quote = next(q for q in wave.batch.quotes if any(row['hit'] for row in q['damage_plan']['hits']))
    actor = quote['target']
    node = service.host.state['mobs'].get(actor)
    if node is None or node['generation'] != quote['generation'] or node['hp'][0] <= 0:
        return None
    entry = service.entry
    facts = dict(wave.batch.phase.facts, target=actor, target_count=1, now=entry.clock(), hit=True,
                 defer_guixuan_single=False,
                 event_id=wave.batch.selection.receipt + ':single')
    if facts['ordinal'] == 1 and 18112100 in entry.profile.get('_knack_deco_groups', ()):
        return None
    facts['target_control_immune'] = bool(node.get('control_immune') or node.get('super_armor')
        or node.get('superarmor') or facts['now'] < node.get('super_armor_until', 0))
    hit = evaluate('hit', entry.profile, entry.state, facts)
    control = [a for a in hit.actions if a.get('feature') == 'guixuan.single']
    if not control:
        return None
    effects = prepare(entry, control, hit.install(entry.state), facts, registry=bind(service.host, entry, facts))
    validate(effects)
    return effects


def _install_local(effects,*,cooldowns=None):
    if effects is None:
        return ()
    from native_career_effects import install
    return install(effects,cooldowns=cooldowns)


def _battlefield_single(service, wave, connected):
    """Only the complete wave can determine whether 势沉 has one actual target."""
    if wave.phase['root'] != ROOT:
        return None, None
    if wave.batch.actual_hit_count + len(connected) != 1:
        return None, None
    if not connected:
        return _local_single(service, wave), None

    from native_zhenwu_mechanics import evaluate

    job = service.manager.transfers.jobs[connected[0]]
    service.manager.transfers._check(job)
    if not job.target_committed or not job.ack.accepted or not job.ack.value['hit']:
        raise ValueError('归玄势沉须使用本段唯一实际命中的受方回执')
    facts = job.request.payload['source']['facts']
    if facts['ordinal'] == 1 and facts['wuqu']:
        return None, None
    entry = service.entry
    facts = dict(facts, target_count=1, hit=True, now=entry.clock(), defer_guixuan_single=False,
                 target_control_immune=job.ack.value['target_facts']['target_control_immune'])
    hit = evaluate('hit', entry.profile, entry.state, facts)
    if not any(action.get('feature') == 'guixuan.single' for action in hit.actions):
        return None, None
    return None, (job.request, hit, facts)


def _install_single(service, single):
    if single is None:
        return
    from native_player_combat_control import SECONDS

    request, hit, facts = single
    entry = service.entry
    entry.state = hit.install(entry.state)
    transfers = service.manager.transfers
    plan = transfers.jobs[request.token].ack.value['plan']
    target = request.target
    if not facts['target_control_immune'] and plan['new_hp'][0] > 0 and transfers.bindings.get(target.lease_token) is target:
        service.manager.relations.guixuan_knockdowns.setdefault(target.lease_token, {})[request.token] = entry.clock() + SECONDS


def poll_guixuan_knockdown(service):
    from native_player_combat_control import (
        _array_ward, _immune_lease, install_movement_lock, movement_lock, superarmor,
    )
    from native_raid_actor_protocol import build_stop

    relations = service.manager.relations
    pending = relations.guixuan_knockdowns.get(service.lease.token)
    if not pending or service.blocked or service.c.fashion_youyu.blocked:
        return ()
    entry = service.entry
    host = service.host
    sample = host._sample()
    packets = []
    for token, until in tuple(pending.items()):
        job = service.manager.transfers.jobs.get(token)
        if job is None or entry.clock() >= until or job.request.target is not service.tx.binding:
            pending.pop(token)
            continue
        if sample is None:
            continue
        pending.pop(token)
        service.manager.transfers._check(job)
        if job.status != 'settled' or not job.target_committed or not job.ack.accepted or not job.ack.value['hit']:
            raise ValueError('归玄势沉须在原受方伤害提交及源方确认之后安装')
        request = job.request
        facts = request.payload['source']['facts']
        scope = (*service.tx.binding.scope[:3], 0)
        position = (*sample['physical_position'], sample['position'][3])
        state = entry.fresh_state(scope)
        now = entry.clock()
        from native_taibai_player_poxue_effects import published_control_suppressed
        if (published_control_suppressed(relations,request.source.lease_token,now)
                or host.store.state.powers[0][0] <= 0 or sample['position'][3] != facts['position'][3]
                or _immune_lease(entry, state, scope, now) or superarmor(entry, state, scope, now)
                or _array_ward(host, entry, scope, position, now)):
            continue
        wire = tuple(sample['position'])
        lease = movement_lock(service, state, scope, wire, control='knockdown', source=request.source.actor,
                              root=ROOT, flow=facts['flow'], event=token, until=until)
        if lease is not None:
            install_movement_lock(entry, state, lease)
            entry.cancel('player_knockdown')
            packets.append(build_stop(entry.actor, tuple(round(v) for v in wire[:3]) + (wire[3],), 0.))
    if not pending:
        relations.guixuan_knockdowns.pop(service.lease.token, None)
    if packets:
        service.c.fashion_youyu.publish_current()
    return packets


def settle(service, request, ack):
    from native_dungeon_packets import append_damage_feedback, build_unit_powers
    from native_zhenwu_mechanics import evaluate

    service.tx.validate_ack(request, ack)
    wave = service.zhenwu_area
    cohort=isinstance(wave,BattlefieldSecond)
    if cohort and not wave.applying:
        def validate_contact():
            service.tx.validate_ack(request,ack)
            if service.zhenwu_area is not wave or wave.payload!=request.payload:
                raise ValueError('破军二段原接触队列改变')

        def install_contact():
            contacts=wave.contacts
            failures=wave.blood_failures
            if ack.accepted and ack.value['hit']:
                if wave.phase['root']==TIANXIANG_BLOOD:
                    job=service.manager.transfers.jobs[request.token]
                    if (not job.contact_verified or job.target_committed
                        or request.target.actor!=wave.targets[0][0].target.actor):
                        raise ValueError('绝命伞接触必须保留本受方真实hit回执且不得提前提交伤害')
                    if request.target.actor not in {r.target.actor for r,_ in contacts}:
                        contacts=(*contacts,(wave.targets[0][0],request.token))
                else:
                    contacts=(*contacts,(wave.targets[0][0],request.token))
            elif not ack.accepted and wave.phase['root']==TIANXIANG_BLOOD:
                failures=(*failures,('contact',request.target.actor,ack.error))
            service.zhenwu_area=replace(wave,contacts=contacts,targets=wave.targets[1:],payload=None,
                blood_failures=failures,
                probe_rng=ack.value['after_rng'] if ack.accepted else wave.probe_rng)
            service.manager.relations.grants.pop(request.payload['relation'],None)
        return Prepared(None,validate_contact,install_contact,{},(),{})
    source = wave.payload['source']
    facts = source['facts']
    entry = service.entry
    packets = []
    hit = None
    hit_facts = None
    changes = {}
    source_combat = None
    local_single = None
    source_effects = None
    feiyan_attempt = None
    battlefield = isinstance(wave, BattlefieldWave)
    grouped = battlefield or isinstance(wave, FieldWave)
    damage_rows = wave.damage_rows if grouped else ()
    connected = wave.connected if battlefield else ()
    if ack.accepted:
        receipt = ack.value['quotation']
        plan = ack.value['plan']
        if (receipt['request'] != request.token or receipt['target'] != vars(request.target)
            or receipt['source'] != vars(request.source) or plan['skill_id'] != facts['phase']
            or plan['caster'] != entry.actor or plan['target'] != request.target.actor):
            raise ValueError('真武范围受方回执身份不符')
        if battlefield and (facts['root'] in (ROOT,TAIBAI_HUIFENG) or
                facts['root'] == TAIBAI_YULUO and facts['ordinal'] == 1) and ack.value['hit']:
            connected = (*connected, request.token)
        if plan['damage'] > 0:
            source_combat = renewed(entry.state['status'].get(combat_status), entry.scope, plan['quoted_at'],
                                    source_root=facts['root'], flow=facts['flow'], generation=facts['generation'],
                                    ordinal=facts['ordinal'], target=request.target.actor, target_generation=request.target.entry_id)
            damage = damage_row(plan['target'], plan)
            packets = [build_unit_powers(plan['target'], hp=plan['new_hp'], dingli=plan['new_dingli'])]
            if grouped:
                damage_rows = (*damage_rows, damage)
            else:
                packets.insert(0, append_damage_feedback(wave.visual, [damage]))
        if facts['root']==TAIBAI_FEIYAN:
            from native_taibai_player_feiyan import settled_attempt
            feiyan_attempt=settled_attempt(entry,entry.state,facts,plan)
            if plan['new_dingli']!=plan['expected_dingli'] and not plan['damage']:
                packets.append(build_unit_powers(plan['target'],hp=plan['new_hp'],dingli=plan['new_dingli']))
        if facts['root'] in (TAIBAI_YUNTAI,TAIBAI_CANGLONG) and ack.value['hit']:
            from native_taibai_mechanics import evaluate
            hit_facts=dict(facts,hit=True,damage=plan['damage'])
            if facts['root']==TAIBAI_CANGLONG:hit_facts['now']=ack.target_committed_at
        if facts['root'] == DAFA and ack.value['hit']:
            # 已提交的 NPC 命中与真人回执使用同一原阶段的一次返阴账本。
            hit_facts = dict(facts, hit=True)
        if facts['root'] == HEGUANG and ack.value['hit']:
            hit_facts = dict(facts, hit=True)
        if (facts['root'] == ROOT and ack.value['hit'] and control_kind(facts)
            and not ack.value['target_facts']['target_control_immune']):
            hit_facts = dict(facts, hit=True, target_count=facts['target_count'] + 1,
                             target_control_immune=False)
    if hit_facts is not None:
        hit = evaluate('hit', entry.profile, entry.state, hit_facts)
        changes = hit.power_changes()
        if facts['root'] in (TAIBAI_YUNTAI,TAIBAI_CANGLONG):
            from native_career_effects import prepare
            source_effects=prepare(entry,hit.actions,hit.install(entry.state),hit_facts,
                                   cooldowns=service.host.cooldowns)
            packets.extend(source_effects.packets)
        if changes:
            packets.append(build_unit_powers(entry.actor, powers=changes))
    if not battlefield and facts['root'] == ROOT and (not ack.accepted or not ack.value['hit']):
        local_single = _local_single(service, wave)
        if local_single is not None:
            packets.extend(local_single.packets)

    second = isinstance(wave,SecondWave)
    next_wave = _next_battlefield(wave) if grouped else None
    single = None
    if grouped and next_wave is None:
        if battlefield:
            local_single, single = _battlefield_single(service, wave, connected)
            if facts['root']==TAIBAI_HUIFENG or facts['root']==TAIBAI_YULUO and facts['ordinal']==1:
                from native_player_combat_taibai_area import group_effect
                local_single=group_effect(service,wave,connected)
        if local_single is not None:
            packets.extend(local_single.packets)
        packets[:0] = _battlefield_feedback(wave, damage_rows)

    feiyan_last=facts['root']==TAIBAI_FEIYAN and facts['last_phase'] and next_wave is None
    if feiyan_last:
        from native_taibai_current_source import finish_feiyan_visual
        packets.extend(finish_feiyan_visual(entry,wave.phase))

    def validate():
        service.tx.validate_ack(request, ack)
        if service.zhenwu_area is not wave or wave.payload != request.payload:
            raise ValueError('真武原范围草稿已改变')
        if feiyan_attempt is not None:
            feiyan_attempt.validate(entry.profile,entry.state,facts)
        if hit is not None:
            hit.validate(entry.profile, entry.state, hit_facts)
        if source_effects is not None:
            from native_career_effects import validate as validate_effects
            validate_effects(source_effects,cooldowns=service.host.cooldowns)
        if single is not None:
            single[1].validate(entry.profile, entry.state, single[2])
        if local_single is not None and local_single.cooldown_before:
            from native_career_effects import validate as validate_effects
            validate_effects(local_single,cooldowns=service.host.cooldowns)

    def install_wave():
        if cohort:
            failures=wave.blood_failures
            if wave.phase['root']==TIANXIANG_BLOOD and not(ack.accepted and ack.value['hit']):
                failures=(*failures,('apply',request.target.actor,ack.error))
            service.zhenwu_area=replace(wave,targets=wave.targets[1:],payload=None,
                applied=wave.applied or ack.accepted,packets=(*wave.packets,*packets),
                blood_failures=failures,
                committed=(*wave.committed,request.token) if ack.accepted and ack.value['hit'] else wave.committed)
            service.manager.relations.grants.pop(request.payload['relation'],None)
            return
        if second:
            service.zhenwu_area = _second_result(wave, entry, hit=ack.accepted and ack.value['hit'],
                rng=ack.value['after_rng'] if ack.accepted else None, packets=packets)
            service.manager.relations.grants.pop(request.payload['relation'], None)
            if ack.accepted and ack.value['defeat']:
                service.manager.relations.finish(service.lease, 'LOCAL_duel_defeat')
            return
        _install_local(local_single,cooldowns=service.host.cooldowns)
        _install_single(service, single)
        if feiyan_attempt is not None:
            entry.state=feiyan_attempt.apply_to_state(entry.state)
        if hit is not None:
            if source_effects is not None:
                _install_local(source_effects,cooldowns=service.host.cooldowns)
            else:
                entry.state = hit.install(entry.state)
            service.c.active[1].bag.effect_handler.powers.update(changes)
            if facts['root'] == HEGUANG:
                from native_player_combat_heguang_pojun_control import record_player_area
                record_player_area(service, hit, facts, request, ack)
        if ack.accepted:
            if facts['root']==WUDU_BAOHUN and ack.value.get('wudu_soul_planted'):
                from native_player_combat_wudu_soul import schedule
                schedule(service,request,ack)
            service.host.rng.setstate(ack.value['after_rng'])
            if ack.value['plan']['duel_defeat']:
                service.manager.relations.finish(service.lease, 'LOCAL_duel_defeat')
        service.manager.relations.grants.pop(request.payload['relation'], None)
        if next_wave is not None:
            next_rows = dict(damage_rows=damage_rows)
            if battlefield:next_rows['connected'] = connected
            service.zhenwu_area = replace(next_wave, **next_rows)
        else:
            service.zhenwu_area = None

    def install():
        install_wave()
        if feiyan_last:
            _end_feiyan_wave(entry,wave.phase)
        if isinstance(wave, FieldWave) and next_wave is None:
            _show_field_npc_damage(service, wave, packets)
        if source_combat is not None:
            if second:
                pending=service.zhenwu_area
                if pending.source_combat is None or pending.source_combat['until']<=source_combat['until']:
                    service.zhenwu_area=replace(pending,source_combat=source_combat)
            else:
                entry.state['status'][combat_status] = source_combat
        if not (cohort or second):
            service.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, () if second else tuple(packets), changes)
