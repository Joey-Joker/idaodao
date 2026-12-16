"""成员原技能阶段经团长 Actions 提交唯一阿筑目标。

源方 Service 保留原付款、报价和本人安装。目标方只接收独立报价，
在自己的 PollBoundary 之前完成环境历史，再封存原 Combat/Store 提案。
"""
import copy
import hashlib
import math
import pickle
import threading
import time
from dataclasses import dataclass


_SEAL = object()


def _digest(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()


@dataclass(frozen=True, eq=False)
class SourceProposal:
    seal: object
    service: object
    before_store: object
    draft: object
    finish_identity: int
    at: float
    signature: str

    def digest(self, payload):
        return _digest((id(self.service), id(self.before_store), id(self.draft),
            self.finish_identity, self.at, payload, self.before_store, self.draft))


def seal_source(service, job):
    """只在原源线程、stage 已完成后捕获原待安装提案。"""
    r = service.member.runtime
    proposed = service.proposed if job['kind'] != 'cast' else None
    from dataclasses import replace
    finish_identity = id(service.finish) if job['kind'] != 'cast' else id(None)
    at = round(r.clock() * 1_000_000_000) / 1_000_000_000
    proof = SourceProposal(_SEAL, service, r.store.state, proposed, finish_identity, at, '')
    job['azhu_source'] = replace(proof, signature=proof.digest(job['payload']))


def validate_source(service, job):
    proof = job['azhu_source']
    if (type(proof) is not SourceProposal or proof.seal is not _SEAL or proof.service is not service
            or service.member.runtime.store.state is not proof.before_store
            or proof.signature != proof.digest(job['payload'])
            or job['kind'] != 'cast' and (service.proposed is not proof.draft or id(service.finish) != proof.finish_identity)):
        raise ValueError('阿筑成员原阶段 Store/报价/安装回调已变化')
    from native_azhu_paid_cast import validate_source as validate_paid_cast
    validate_paid_cast(service, job)
    return proof


def waiting_for_source(owner):
    member = owner.c.shared_npc
    if member is None or not member.encounter.azhu_admission or not member.is_owner:
        return False
    with member.manager.registry.lock:
        job = member.encounter.combat_active if member.combat is not None else None
        if job is not None and job['status'] in ('target_fault', 'source_fault'):
            raise RuntimeError('阿筑共享伤害提交后异常，禁止推进后续动作 ' + job['error'])
        return job is not None and job['status'] == 'committed'


def owner_action(coordinator):
    from native_career_action_read import active
    member = coordinator.shared_npc
    return (member is not None and member.encounter.azhu_admission and member.is_owner
            and active(coordinator.dungeon) is not None and not waiting_for_source(coordinator.dungeon))


def poll_owner(service):
    """由原 Member.poll 调用，blocked 时仍能推进已入队的团长动作。"""
    member = service.member
    c = member.team.c
    encounter = member.encounter
    actions = c._azhu_actions
    if actions is None or actions.closed:
        if actions is not None and actions.closed:
            with member.manager.registry.lock:
                job = encounter.combat_active
                if job is not None and job['status'] in ('target_fault', 'source_fault'):
                    raise RuntimeError('阿筑共享伤害提交后异常，禁止重放 ' + job['error'])
                if job is not None and job['status'] in ('granted', 'prepared'):
                    source = encounter.members[job['source']]
                    if job['kind'] != 'cast':
                        source.combat.pending['cancel_reason'] = 'azhu_encounter_closed'
                    encounter.combat_history[(job['source'], job['event'])] = 'cancelled_azhu_encounter'
                    encounter.combat_active = None
                while encounter.combat_queue:
                    queued = encounter.combat_queue.popleft()
                    source = encounter.members[queued['source']]
                    if queued['kind'] != 'cast':
                        source.combat.pending['cancel_reason'] = 'azhu_encounter_closed'
                    encounter.combat_history[(queued['source'], queued['event'])] = 'cancelled_azhu_encounter'
        return []
    packets = []
    if actions.pending:
        packets.extend(actions.poll())
        if actions.pending or actions.closed or waiting_for_source(member.runtime):
            return packets
    with member.manager.registry.lock:
        job = encounter.combat_active
        if job is None and encounter.combat_queue and not actions.pending:
            while encounter.combat_queue:
                queued = encounter.combat_queue.popleft()
                source = encounter.members.get(queued['source'])
                if source is None or source.closed or (queued['source'], queued['event']) in encounter.combat_history:
                    continue
                if member.runtime.boss is None or member.runtime.boss['hp'][0] <= 0:
                    if queued['kind'] != 'cast':
                        source.combat.pending['cancel_reason'] = 'shared_npc_defeated'
                    encounter.combat_history[(queued['source'], queued['event'])] = 'cancelled_npc_defeated'
                    continue
                if queued['kind'] == 'cast':
                    lifetime = (member.runtime.boss['actor'], encounter.generation)
                    if (queued['payload']['cast_lifetime'] != lifetime
                            or any(value != lifetime for value in queued['payload']['target_lifetimes'])):
                        encounter.combat_history[(queued['source'], queued['event'])] = 'cancelled_npc_lifetime'
                        continue
                job = service._base(queued)
                encounter.combat_active = job
                from native_azhu_paid_cast import can_requote
                job['status'] = ('prepared' if job['kind']=='gold' or job['kind']=='cast'
                                 and not can_requote(job['payload']) else 'granted')
                break
        if job is None:
            return packets
        if job['status'] in ('target_fault', 'source_fault'):
            raise RuntimeError('阿筑共享伤害提交后异常，禁止重放 ' + job['error'])
        if job['status'] != 'prepared':
            return packets
        if not any(row.callback == c._action_azhu_shared_damage and row.args[0] is job
                   for row in actions.pending):
            actions.shared_damage(job)
    packets.extend(actions.poll())
    return packets


def _target_install(service, job, action, transition):
    """用原共享补丁规则在写盘前准备唯一目标安装值与原反馈。"""
    from native_longshou_party_combat import apply_npc_patch, control_feedback_at
    from native_dungeon_packets import build_npc_stop
    from native_dungeon_units import position
    from native_player_combat_heguang import FIRST_SLOW_MS
    from native_wudu_soul_shared import KEY as WUDU_SOUL_KEY

    r = service.member.runtime
    before = r.boss
    after = copy.deepcopy(before)
    payload = job['payload']
    packets = []
    cancel_walk = False
    actor = before['actor']
    hp = tuple(transition.payload['hp'][str(actor)]) if transition is not None else tuple(before['hp'])
    dp = tuple(transition.payload['dp'][str(actor)]) if transition is not None else tuple(before['dingli'])
    if payload['quotes'] or payload.get('dingli_effects'):
        after.update(hp=hp, dingli=dp, aggro=True)
    bases = dict(payload.get('patch_bases', ()))
    for target, node in payload['patches']:
        if target != actor:
            raise ValueError('阿筑共享补丁只能更新本次原首领')
        after, stop = apply_npc_patch(after, bases.get(actor, job['npc']), node, action.at)
        after['hp'] = hp
        if tuple(after['dingli']) != dp:
            raise ValueError('阿筑共享定力效果须接续原 Combat 的逐命中报价')
        slowed = (hp[0] > 0 and node.get('heguang_slow_serial') != job['npc'].get('heguang_slow_serial')
                  and 'heguang_slow_serial' in node)
        if slowed:
            after['heguang_slow_until'] = action.at + FIRST_SLOW_MS / 1000
            node = dict(node, heguang_slow_until=after['heguang_slow_until'])
        if slowed and stop is None and 'start' in (after.get('step') or {}):
            physical, wire = position(after, action.at)
            after.update(physical=physical, wire=wire, step=None)
            stop = build_npc_stop(actor, tuple(round(v) for v in wire[:3]) + (wire[3],), 0.)
        if stop is not None:
            packets.append(stop)
        if stop is not None or slowed:
            cancel_walk = True
        if stop is not None or slowed or 'career_poxue_marker' in node and hp[0]:
            packets.extend(control_feedback_at(payload.get('control_feedback', ()), node, action.at))
    for row in payload['target_statuses']:
        key = str(row['source_actor']) + ':' + row['key']
        after.setdefault('shared_conditions', {})[key] = copy.deepcopy(row)
    soul_rows = after.get(WUDU_SOUL_KEY)
    if soul_rows is not None:
        scope = (r.context['map_id'], service.member.instance)
        active = {key: row for key, row in soul_rows.items() if action.at < row['until']
                  and row['generation'] == job['generation'] and (row['scope'][1], row['scope'][3]) == scope}
        if active:
            after[WUDU_SOUL_KEY] = active
        else:
            after.pop(WUDU_SOUL_KEY, None)
    packets.extend(payload.get('target_feedback', ()))
    movement = payload.get('target_motion')
    if movement is not None:
        if (movement['actor'], movement['generation'], movement['expected_hp']) != (actor, job['generation'], hp):
            raise ValueError('阿筑共享位移与本次原目标报价不符')
        reason = movement['reason']
        if not reason and (after.get('control_immune') is True or after.get('super_armor') is True
                           or action.at < after.get('super_armor_until', 0)):
            reason = 'latest_explicit_immunity'
        if not reason:
            physical, wire = movement['physical'], movement['wire']
            end_at = action.at + movement['duration']
            cancel_walk = True
            after.update(physical=physical[0], wire=wire[0], step=None,
                         next_attack=max(after['next_attack'], end_at))
            if wire[0] != wire[-1]:
                after['step'] = dict(path=physical, wires=wire, begin=action.at, end_at=end_at,
                    career_gather_direction=movement['direction'],
                    lengths=tuple(math.dist(a[:2], b[:2]) for a, b in zip(physical, physical[1:])))
                after.update(owned_facing_radians=movement['direction'], owned_facing_verified=True,
                             owned_facing_origin='shared grounded NPC Move direction')
            packets.extend(movement['packets'])
    if transition is not None:
        after.update(hp=hp, dingli=dp, visible=True, enemy=not transition.payload['state']['closed'])
    return after, tuple(packets), cancel_walk


@dataclass(frozen=True, eq=False)
class TargetProposal:
    seal: object
    service: object
    job: object
    source: SourceProposal
    boundary: object
    previous: object
    before_store: object
    draft: object
    transition: object
    target: object
    before_target: dict
    after_target: dict
    before_rng: tuple
    after_rng: tuple
    next_stage: object
    packets: tuple
    cancel_walk: bool
    unchanged: str
    signature: str

    def digest(self):
        return _digest((self.source.signature, self.before_store, self.draft,
            self.job['payload'], self.before_target, self.after_target,
            self.before_rng, self.after_rng, self.next_stage, self.packets, self.cancel_walk, self.unchanged,
            None if self.transition is None else self.transition.sha256))

    def validate_before(self, action):
        r = self.service.member.runtime
        if (self.seal is not _SEAL or self.boundary is not action.boundary or self.previous is not action.previous
                or r is not action.owner or r.store.state is not self.before_store
                or action.before.before_store is not self.before_store or r.boss is not self.target
                or r.boss != self.before_target or r.rng.getstate() != self.before_rng
                or _unchanged(r) != self.unchanged
                or self.signature != self.digest() or self.job['azhu_source'] is not self.source):
            raise ValueError('阿筑共享目标封存提案或原动作边界已变化')
        validate_source(self.source.service, self.job)
        from native_dungeon_azhu_combat import validate
        validate(self.transition, self.draft)


@dataclass(frozen=True, eq=False)
class CompletedSharedDamage:
    seal: object
    action: object
    proposal: TargetProposal
    after_store: object
    installed_at: float
    committed: bool = True

    def validate(self, action):
        p = self.proposal
        r = action.owner
        if (self.seal is not _SEAL or self.action is not action or p.job.get('azhu_completed') is not self
                or p.boundary is not action.boundary or p.previous is not action.previous
                or action.before.before_store is not p.before_store or r.store.state is not self.after_store
                or self.after_store != p.draft or p.signature != p.digest()
                or r.boss is not p.target or r.boss != _installed_target(p, action.at, self.installed_at)
                or r.rng.getstate() != p.after_rng or r.next_stage != p.next_stage
                or _unchanged(r) != p.unchanged
                or p.job['payload']['receipt'] not in r.context['casts']):
            raise ValueError('阿筑共享目标缺少原封存提案的完整安装')
        from native_dungeon_azhu_combat import validate
        validate(p.transition, self.after_store, after_store=True)
        if p.transition is not None and r.document_mechanics.finished_serial != p.transition.payload['state']['serial']:
            raise ValueError('阿筑共享目标的机制安装尚未完成')
        return self


def _installed_target(proposal, quoted_at, installed_at):
    after = proposal.after_target
    # 只平移本击提交的破穴状态，不给此前的控制续时。
    for key, buff in (('poxue_received_statuses', 160030), ('poxue_seal_received_statuses', 161090)):
        rows = after.get(key)
        if rows is None or rows == proposal.before_target.get(key):
            continue
        source, serial, deadline = rows[buff]
        until = installed_at + (deadline - quoted_at)
        after = dict(after, **{key: {buff: (source, serial, until)}})
        if buff == 160030:
            after['taibai_poxue_until'] = until
        else:
            after['career_control_until'] = max(after['career_control_until'], until)
            after['next_attack'] = max(after['next_attack'], until)
    receipts = after.get('feiyan_received_statuses')
    if receipts is None or receipts == proposal.before_target.get('feiyan_received_statuses'):
        return after
    # 阿筑原动作时间用于报价，飞燕本次受方状态从实际保存成功时起算。
    elapsed = installed_at - quoted_at
    refreshed = {buff: (source, serial, deadline + elapsed) for buff, (source, serial, deadline) in receipts.items()}
    source, _, until = refreshed[1005]
    suppressions = dict(after['shangshan_suppression'])
    suppressions[str(source)] = until
    return dict(after, feiyan_received_statuses=refreshed, shangshan_suppression=suppressions)


def _unchanged(owner):
    from native_career_lifecycle import runtime_stamp
    entry = owner.c.active[0].entry_skills
    return _digest((entry.state, runtime_stamp(entry), owner.effect.powers,
                    owner.cooldowns, owner.flow, owner.dead_at))


def _prepare(service, job, action):
    from dataclasses import replace
    from native_dungeon_azhu_combat import begin
    from native_dungeon_units import stage_hits

    r = action.owner
    source = validate_source(service.member.encounter.members[job['source']].combat, job)
    if source.at > action.at:
        raise ValueError('阿筑目标动作不能早于实际成员报价')
    payload = job['payload']
    if any(q['target'] != r.boss['actor'] for q in payload['quotes']):
        raise ValueError('阿筑共享阶段含其他目标')
    if payload['receipt'] in r.context['casts']:
        raise ValueError('阿筑共享阶段已有持久化回执')
    draft = copy.deepcopy(r.store.state)
    rng = copy.deepcopy(r.rng)
    combat = begin(r, draft)
    # 原奖励的 IO 时间只取一次，重试继续同 draft。
    death_at = int(r.store.wall_clock())
    if job['kind']=='gold':
        from native_azhu_party_gold import stage_target
        stage_target(combat,draft,job)
    stage_hits(r, draft, payload['quotes'], rng, jiuchi=combat,
               impact_receipt=payload['receipt'], death_at=death_at)
    from native_career_action_owner import advance_dingli_effects
    advance_dingli_effects(combat, draft, payload['receipt'],
                          payload.get('dingli_effects', ()), rng)
    transition = combat.seal(draft)
    draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [payload['receipt']])[-256:]
    after, packets, cancel_walk = _target_install(service, job, action, transition)
    next_stage = action.at + 3 if after['hp'][0] <= 0 else r.next_stage
    p = TargetProposal(_SEAL, service, job, source, action.boundary, action.previous,
        r.store.state, draft, transition, r.boss, copy.deepcopy(r.boss), after,
        r.rng.getstate(), rng.getstate(), next_stage, packets, cancel_walk, _unchanged(r), '')
    return replace(p, signature=p.digest())


def poll(coordinator, job):
    """唯一目标 Store 写入入口，必须处于本团长的真实 ActionRead 中。"""
    from native_career_action_read import active
    from native_dungeon_azhu_combat import installed, finish_targets
    from native_dungeon_units import install_hits
    from native_dungeon_packets import build_unit_dead

    r = coordinator.dungeon
    action = active(r)
    member = coordinator.shared_npc
    if action is None or member is None or not member.is_owner or not member.encounter.azhu_admission:
        raise ValueError('阿筑共享目标提交须由原团长 Actions 签发')
    service = member.combat
    with member.manager.registry.lock:
        member._own(live=False)
        if member.encounter.combat_active is not job:
            return [], None
        if job['status'] != 'prepared':
            raise ValueError('阿筑共享目标必须持有已报价原阶段')
        source = member.encounter.members[job['source']]
        if source.closed or member.closed:
            member.encounter.combat_active = None
            return [], None
        p = job.get('azhu_target')
        if p is None and job['kind']=='gold':
            from native_azhu_party_gold import rejection
            reason=rejection(service,job)
            if reason is not None:
                source.combat.pending['cancel_reason']=reason
                member.encounter.combat_history[(job['source'],job['event'])]='cancelled_gold'
                member.encounter.combat_active=None
                return [],None
        if p is None and job['kind'] == 'tick' and action.at >= job['payload']['deadline']:
            job['status'] = 'expired'
            return [], None
        if p is None and job['kind'] == 'cast':
            if (r.boss is None or r.boss['hp'][0] <= 0
                    or job['payload']['cast_lifetime'] != (r.boss['actor'], member.encounter.generation)):
                member.encounter.combat_history[(job['source'], job['event'])] = 'cancelled_npc_lifetime'
                member.encounter.combat_active = None
                return [], None
        if p is None and (id(r.boss) != job['npc_identity'] or member.encounter.generation != job['generation']
                          or r.boss != job['npc']):
            job.update(service._base(job))
            from native_azhu_paid_cast import can_requote
            if job['kind'] not in('cast','gold') or job['kind']=='cast' and can_requote(job['payload']):
                job['status'] = 'granted'
                r.emit('azhu_shared_requote', receipt=job['event'], at=action.at)
                return [], None
            # 已付款首片保留原封存源效果，由原目标补丁 owner 重新准备。
            # 伤害仍受 stage_hits 的原 HP CAS 约束。
            r.emit('azhu_shared_cast_requote', receipt=job['event'], at=action.at)
        if p is None and job['kind'] == 'cast':
            job['npc_at'] = action.at
        if p is None:
            p = _prepare(service, job, action)
            job['azhu_target'] = p
        p.validate_before(action)
        job['target_finished'] = threading.Event()
        job['status'] = 'target_committing'
    try:
        r._commit(p.draft)
    except Exception as error:
        with member.manager.registry.lock:
            if r.store.state is p.before_store:
                job['status'] = 'prepared'
            else:
                job['status'] = 'target_fault'
                job['error'] = str(error)
            job['target_finished'].set()
        raise
    try:
        installed_at = max(action.at, r.clock())
        after_target = _installed_target(p, action.at, installed_at)
        packets = installed(p.transition)
        packets.extend(install_hits(r, job['payload']['quotes']))
        if p.cancel_walk:
            r._cancel_walk_query()
        r.boss.clear()
        r.boss.update(copy.deepcopy(after_target))
        packets.extend(p.packets)
        packets.extend(finish_targets(p.transition))
        r.next_stage = p.next_stage
        r.rng.setstate(p.after_rng)
        service._threat(job, job['payload'])
        if any(q['damage_plan']['killed'] for q in job['payload']['quotes']):
            packets.append(build_unit_dead(r.boss['actor'], timestamp=int(time.time())))
        completed = CompletedSharedDamage(_SEAL, action, p, r.store.state, installed_at)
        job['azhu_completed'] = completed
        completed.validate(action)
        job['status'] = 'target_committed'
        r.emit('azhu_shared_target_committed', receipt=job['event'], source=source.lease.actor,
               at=action.at, source_at=p.source.at, hp=r.boss['hp'], serial=r.document_mechanics.serial)
        return packets, completed
    except Exception as error:
        job['status'] = 'target_fault'
        job['error'] = str(error)
        job['target_finished'].set()
        raise RuntimeError('阿筑共享目标已提交后安装失败，禁止重放') from error


def relayed(relay):
    """原窗口接力成功后才向源线程开放其本人收益安装。"""
    for receipt in relay.action.shared_damage:
        receipt.validate(relay.action)
        p = receipt.proposal
        member = p.service.member
        with member.manager.registry.lock:
            if member.encounter.combat_active is not p.job or p.job['status'] != 'target_committed':
                raise ValueError('阿筑共享目标接力前原预约被替换')
            p.job['status'] = 'committed'
            member.encounter.combat_history[(p.job['source'], p.job['event'])] = 'target_committed'
            if p.job['kind'] == 'cast' and 'requote_rng_after' not in p.job['payload']:
                p.job['status'] = 'settled'
                member.encounter.combat_active = None
                member.encounter.combat_history[(p.job['source'], p.job['event'])] = 'settled'
            if (p.job['kind']=='gold' and (member.closed
                    or member.encounter.members[p.job['source']].closed)):
                from native_azhu_party_gold import retire_committed
                retire_committed(p.service,p.job,'共享场次或成员已退出，金扇领取失效。')
            p.job['target_finished'].set()
