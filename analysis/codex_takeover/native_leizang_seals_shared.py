"""共享P2沿原Service预约，受方线程提交本人Store，NPC owner推进批次。"""
from dataclasses import asdict, replace
import copy

from native_career_action_read import now as action_now
from native_leizang_seals import (
    SealHit, damage_for, fingerprint, finished, initial,
)
from native_longshou_party_combat import bind


def current(member):
    team = member.encounter.leizang
    return None if team is None else team.owner.runtime.document_mechanics.seals


def selection_view(runtime):
    mechanic = runtime.document_mechanics
    if mechanic is None:
        return None
    from native_dungeon_leizang import Leizang
    if type(mechanic) is not Leizang:
        return None
    state = mechanic.seals.saved
    if state is None:
        return None
    return dict(token=runtime.context['leizang']['token'], round=state['round'], school=state['selection'])


def enqueue(member, command):
    with member.manager.registry.lock:
        member._own()
        seals = current(member)
        if seals is None or not seals.active():
            raise ValueError('共享三系结印场次已结束')
        request = dict(command=copy.deepcopy(command), lease=member.lease.token,
                       actor=member.lease.actor, scene=member.scene,
                       generation=member.encounter.generation, status='queued', proposal=None)
        request['seal'] = fingerprint({key: request[key] for key in
                                       ('command', 'lease', 'actor', 'scene', 'generation')})
        seals.commands.append(request)


def validate_command(member, request):
    sealed = {key: request[key] for key in ('command', 'lease', 'actor', 'scene', 'generation')}
    if (fingerprint(sealed) != request['seal'] or member.closed or not member.ready
            or member.lease.token != request['lease'] or member.lease.actor != request['actor']
            or member.scene != request['scene'] or member.encounter.generation != request['generation']):
        raise ValueError('共享三系变身原请求或连接已变化')


def save_owner(seals, state, event):
    member = seals.r.shared_npc
    service = bind(member)
    if seals.proposal is None:
        if not service.acquire_mechanic(event, member.lease.token):
            return False
        seals.proposal = seals.prepare_save(state, event)
    proposal = seals.proposal
    seals.commit_save(proposal)
    service.finish_mechanic(proposal['event'])
    seals.proposal = None
    if proposal['event'].startswith('lz-seal-warning:'):
        text = seals.snapshot()['text']
        with member.manager.registry.lock:
            for target in member.encounter.members.values():
                if target.ready and not target.closed:
                    target._queue(seals.r._notice(text))
    return True


def poll_command(member, seals):
    with member.manager.registry.lock:
        rejected = [request for request in seals.commands
                    if request['lease'] == member.lease.token and request['status'] == 'rejected']
        for request in rejected:
            seals.commands.remove(request)
    for request in rejected:
        member.runtime.document_mechanics.seals.portal_result(request, 'rejected', request['reason'])
    request = seals.shared_command
    if request is None or request['lease'] != member.lease.token or request['status'] != 'granted':
        return
    own = member.runtime.document_mechanics.seals
    if request['proposal'] is None:
        try:
            validate_command(member, request)
            state = own.form_state(request['command'], seals.saved)
        except ValueError as error:
            request.update(status='rejected', reason=str(error))
            own.portal_result(request, 'rejected', str(error))
            return
        request['proposal'] = own.prepare_save(state, request['command']['command_id'])
    # 同一预约内OSError保留实际Store对象、原选择及完整草稿。
    own.commit_save(request['proposal'])
    request['status'] = 'committed'
    own.portal_result(request, 'executed', '本轮变身已提交')
    member.publish()


def owner_poll(seals):
    member = seals.r.shared_npc
    team = member.encounter.leizang
    service = bind(member)
    if seals.proposal is not None:
        save_owner(seals, None, seals.proposal['event'])
        return []
    request = seals.shared_command
    if request is not None:
        with team.registry.lock:
            target = member.encounter.members.get(request['lease'])
            if request['status'] == 'granted' and (target is None or target.closed):
                request.update(status='rejected', reason='变身成员已经离场')
        if request['status'] in ('committed', 'rejected'):
            service.finish_mechanic(request['event'])
            seals.shared_command = None
        return []
    if not seals.active():
        with team.registry.lock:
            for request in seals.commands:
                request.update(status='rejected', reason='已离开本轮结印')
        return []
    if not seals.boss['aggro']:
        return []
    with team.registry.lock:
        if member.encounter.combat_active is not None:
            return []
        if seals.commands:
            request = seals.commands[0]
            if request['status'] == 'rejected':
                return []
            target = member.encounter.members.get(request['lease'])
            if target is None or target.closed:
                seals.commands.popleft()
                return []
            event = 'lz-seal-form:' + request['command']['command_id']
            if service.acquire_mechanic(event, target.lease.token):
                seals.shared_command = seals.commands.popleft()
                request.update(event=event, status='granted')
            return []
    now = action_now(seals.r)
    state = seals.saved
    if state is None:
        save_owner(seals, initial(now), 'lz-seal-start:' + seals.token)
        return []
    if state['form'] is None:
        if round(now * 1000) >= state['next_ms']:
            next_state = seals.warning(state, now)
            save_owner(seals, next_state, f'lz-seal-warning:{seals.token}:{next_state["round"]}')
        return []
    if round(now * 1000) < state['impact_ms']:
        return []
    batch = state['batch']
    if batch is None:
        with team.registry.lock:
            targets = []
            for target in sorted(member.encounter.members.values(), key=lambda item: item.lease.actor):
                if not team._eligible(target, now):
                    continue
                snapshot = target.snapshot
                view = snapshot['leizang_seal_form']
                selected = (view['school'] if view is not None and view['token'] == seals.token
                            and view['round'] == state['round'] else None)
                position = list(snapshot['position'])
                maximum = snapshot['hp'][1]
                targets.append(dict(lease=target.lease.token, actor=target.lease.actor,
                                    scene=target.scene, position=position, maximum=maximum, selection=selected,
                                    damage=damage_for(state['form'], position, seals.boss['spawn_physical'],
                                                      maximum, selected)))
        if not targets:
            return []
        batch = dict(round=state['round'], form=state['form'], at_ms=round(now * 1000), targets=targets)
        batch['seal'] = fingerprint(batch)
        batch['index'] = 0
        state = copy.deepcopy(state)
        state['batch'] = batch
        save_owner(seals, state, f'lz-seal-batch:{seals.token}:{state["round"]}')
        return []
    if batch['index'] == len(batch['targets']):
        save_owner(seals, finished(state), f'lz-seal-complete:{seals.token}:{state["round"]}')
        return []
    begin_hit(seals, batch)
    return []


def begin_hit(seals, batch):
    from native_dungeon_units import position as npc_position
    from native_longshou_party_incoming import Pending, seal_attack
    member = seals.r.shared_npc
    team = member.encounter.leizang
    row = batch['targets'][batch['index']]
    event = f'lz-seal:{seals.token}:{batch["round"]}:{batch["index"]}'
    with team.registry.lock:
        target = member.encounter.members.get(row['lease'])
        valid = (target is not None and not target.closed and target.ready
                 and target.scene == row['scene'] and target.snapshot is not None
                 and target.snapshot['hp'][0] > 0)
    if not valid:
        state = copy.deepcopy(seals.saved)
        state['batch']['index'] += 1
        save_owner(seals, state, event + ':cancel')
        return
    service = bind(member)
    if not service.acquire_incoming(event, row['lease']):
        return
    with team.registry.lock:
        active = member.encounter.combat_active
        caster = replace(seals.r._npc(), position=npc_position(active['npc'], active['npc_at'])[0])
        payload = dict(p2=True, token=seals.token, round=batch['round'], serial=batch['round'],
                       at_ms=batch['at_ms'], form=batch['form'], target=copy.deepcopy(row),
                       batch=batch['seal'], index=batch['index'], damage=row['damage'])
        attack = dict(event=event, owner=member.lease.token, target=target.lease.token,
                      target_scene=target.scene, npc=copy.deepcopy(active['npc']),
                      npc_identity=active['npc_identity'], generation=active['generation'],
                      skill=seals.m.spec['feedback_skill'], flow=(seals.r.flow + 1) & 65535,
                      phase=0, job=None, offset=0, skill_count=1, data={}, npc_combat=asdict(caster),
                      rng_before=seals.r.rng.getstate(), status='pending', target_committed=False,
                      before_flow=seals.r.flow, aim=tuple(row['position']), provider=False, leizang=payload)
        attack['seal'] = seal_attack(attack)
        member.incoming = Pending(attack, member)
        if target is not member:
            target.incoming = Pending(attack, target)


def environment(source):
    payload = source.attack['leizang']
    return SealHit(source.member.runtime.document_mechanics.seals, payload['serial'],
                   (source.member.lease.actor,), tuple(payload['target']['position']), payload['damage'],
                   skill_id=source.skill, source_actor=source.actor, at=payload['at_ms'] / 1000,
                   form=payload['form'], selection=payload['target']['selection'], shared_source=source)


def validate_batch(seals, payload):
    state = seals.saved
    batch = None if state is None else state['batch']
    if (batch is None or batch['seal'] != payload['batch'] or batch['index'] != payload['index']
            or batch['round'] != payload['round'] or batch['form'] != payload['form']
            or batch['at_ms'] != payload['at_ms']
            or batch['targets'][batch['index']] != payload['target']):
        raise ValueError('共享三系结印原批次已变化')
    return batch


def validate_hit(hit):
    from native_longshou_party_incoming import validate_source
    source = hit.shared_source
    validate_source(source)
    payload = source.attack['leizang']
    seals = current(source.member)
    if (seals is None or not seals.active() or payload['token'] != seals.token
            or hit.controller is not source.member.runtime.document_mechanics.seals
            or hit.actors != (source.member.lease.actor,) or hit.serial != payload['serial']
            or hit.form != payload['form'] or hit.selection != payload['target']['selection']
            or hit.damage != payload['target']['damage'] or hit.damage != payload['damage']
            or hit.at != payload['at_ms'] / 1000 or hit.skill_id != source.skill
            or hit.source_actor != source.actor or hit.position != tuple(payload['target']['position'])
            or hit.before != '' or hit.ordinary_skill != 0 or hit.interval != 1.):
        raise ValueError('共享三系结印来袭来源被改写')
    validate_batch(seals, payload)


def stage_hit(hit, draft):
    from native_leizang_shared import local_state
    source = hit.shared_source
    member = source.member
    seals = current(member)
    context = draft.travel['instance']
    state = context.setdefault('leizang', local_state(member.runtime, seals.token, hit.at))
    state.update(targets=[], next_hit_ms=0, phase_done=True)
    if member.is_owner:
        state['seals']['selection'] = None
    else:
        state['seals'] = finished(seals.saved)


def finish_state(member, payload, draft):
    seals = current(member)
    validate_batch(seals, payload)
    state = copy.deepcopy(seals.saved)
    state['batch']['index'] += 1
    draft.travel['instance']['leizang']['seals'] = state


def poll(member):
    seals = current(member)
    if seals is None:
        return []
    packets = owner_poll(seals) if member.is_owner else []
    poll_command(member, seals)
    return packets

