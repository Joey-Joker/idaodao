"""LOCAL雷藏P4借用既有共享Incoming预约与本人Store提交。"""
from dataclasses import asdict, replace
import copy
import math

from native_career_action_read import now as action_now
from native_dungeon_leizang_offline_attacks import FinalHit, RULES, POLICY, FEEDBACK
from native_dungeon_damage import DamageRejected


def attack_owner(member):
    owner = member.encounter.members[member.encounter.owner_lease.token]
    return owner.runtime.document_mechanics.offline_attacks


def validate_hit(source):
    from native_longshou_party_incoming import validate_source
    validate_source(source)
    member, attack = source.member, source.attack
    payload = attack['leizang_final_attack']
    owner = attack_owner(member)
    job = owner.job
    if not owner.active() or action_now(member.runtime) >= payload['deadline']:
        raise DamageRejected('local_leizang_final_attack_retired')
    if (job is None or job['event'] != payload['event'] or job['index'] != payload['index']
            or job['pending'] is not attack or payload['serial'] != owner.serial
            or member.runtime.document_mechanics.token != payload['receiver_token']):
        raise ValueError('LOCAL雷藏共享来袭批次或本人场次身份不符')


def environment(source):
    validate_hit(source)
    payload = source.attack['leizang_final_attack']
    r = source.member.runtime
    return FinalHit(r.document_mechanics, payload['serial'], (r.mall.actor,),
                    tuple(source.attack['aim']), payload['damage'], skill_id=FEEDBACK,
                    source_actor=source.actor, job=payload, shared_source=source)


def impact(owner, now):
    from native_leizang_shared import attach
    from native_longshou_party_combat import bind
    from native_longshou_party_incoming import Pending, seal_attack
    from native_dungeon_units import position as npc_position
    r, job = owner.r, owner.job
    member = r.shared_npc
    encounter, registry = member.encounter, member.manager.registry
    team = attach(member)
    if job['targets'] is None:
        with registry.lock:
            job['targets'] = tuple(dict(lease=m.lease.token, actor=m.lease.actor, scene=m.scene)
                                   for m in sorted(encounter.members.values(), key=lambda m: m.lease.actor)
                                   if team._eligible(m, registry.clock()))
    previous = job['pending']
    if previous is not None:
        if previous['status'] not in ('rejected', 'retired_committed', 'complete'):
            return []
        job['index'] += 1
        job['pending'] = None
    if job['index'] == len(job['targets']):
        owner.finish()
        return []
    row = job['targets'][job['index']]
    with registry.lock:
        target = encounter.members.get(row['lease'])
        if (target is None or target.scene != row['scene']
                or not team._eligible(target, registry.clock())):
            job['index'] += 1
            return []
        event = job['event'] + ':' + str(job['index'])
        if not bind(member).acquire_incoming(event, target.lease.token):
            return []
        active = encounter.combat_active
        npc = copy.deepcopy(active['npc'])
        caster = replace(r._npc(), position=npc_position(npc, active['npc_at'])[0])
        payload = {key: copy.deepcopy(job[key]) for key in
                   ('event', 'kind', 'origin', 'end', 'path', 'deadline', 'index')}
        payload.update(serial=owner.serial,
                       receiver_token=target.runtime.document_mechanics.token,
                       damage=max(1, math.ceil(target.snapshot['hp'][1]
                                              * RULES[job['kind'] + '_percent'] / 100)))
        attack = dict(event=event, owner=member.lease.token, target=target.lease.token,
                      target_scene=target.scene, npc=npc, npc_identity=active['npc_identity'],
                      generation=active['generation'], skill=FEEDBACK, flow=(r.flow + 1) & 65535,
                      phase=3, job=None, offset=0, skill_count=1, data={},
                      npc_combat=asdict(caster), rng_before=r.rng.getstate(), status='pending',
                      target_committed=False, before_flow=r.flow,
                      aim=tuple(target.snapshot['position']), provider=False,
                      leizang_final_attack=payload)
        attack['seal'] = seal_attack(attack)
        job['pending'] = attack
        member.incoming = Pending(attack, member)
        if target is not member:
            target.incoming = Pending(attack, target)
    r.emit('leizang_final_local_queued', receipt=event, kind=job['kind'],
           actor=target.lease.actor, policy=POLICY, at=now)
    return []


def completed(pending):
    """仅由既有共享收尾在反击提交、广播和预约释放之后调用。"""
    owner = attack_owner(pending.member)
    job, attack = owner.job, pending.attack
    if job is None or job['pending'] is not attack:
        raise ValueError('LOCAL雷藏P4完成回执批次已变化')
    owner.r.emit('leizang_final_local_member_complete', receipt=attack['event'],
                 kind=job['kind'], actor=attack.get('result', {}).get('target_actor'),
                 committed=attack['target_committed'], policy=POLICY)
    job['index'] += 1
    job['pending'] = None
    if job['index'] == len(job['targets']):
        owner.finish()
