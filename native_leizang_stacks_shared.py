"""P3原共享预约及逐式来袭，沿每个受方线程提交原Store。"""
from dataclasses import asdict, replace
import copy

from native_career_action_read import now as action_now
from native_leizang_seals import FORMS, SealHit, damage_for
from native_longshou_party_combat import bind
import native_leizang_stacks_state as state_owner


def current(member):
    team = member.encounter.leizang
    return None if team is None else team.owner.runtime.document_mechanics.stacks


def selection_view(runtime):
    from native_dungeon_leizang import Leizang
    mechanic = runtime.document_mechanics
    return None if type(mechanic) is not Leizang else copy.deepcopy(mechanic.stacks.choice)


def pending_batch(member):
    from native_longshou_party import LEIZANG
    if member.encounter.plane_id not in LEIZANG:
        return False
    stacks = current(member)
    state = None if stacks is None else stacks.saved
    return bool(stacks is not None and stacks.active() and state is not None and state['release'] is not None)


def continuation(member, event, target):
    """只让既已封存的P3批次先于后入队动作完成。"""
    if not member.is_owner or not pending_batch(member):
        return False
    stacks = current(member)
    state = stacks.saved
    release = state['release']
    if state['index'] == len(release['hits']):
        return target == member.lease.token and event == f'lz-stack-complete:{stacks.token}:{state["round"]}'
    row = release['hits'][state['index']]
    expected = f'lz-stack:{stacks.token}:{state["round"]}:{state["index"]}'
    return ((target == row['lease'] and event == expected)
            or target == member.lease.token and event == expected + ':retire')


def blocked(member):
    if member.closed or member.encounter.closed or not member.ready:
        return False
    return pending_batch(member)


def enqueue(member, command):
    with member.manager.registry.lock:
        member._own()
        stacks = current(member)
        if stacks is None or not stacks.active():
            raise ValueError('共享叠印场次已结束')
        request = dict(command=copy.deepcopy(command), lease=member.lease.token,
                       actor=member.lease.actor, scene=member.scene,
                       generation=member.encounter.generation, status='queued', proposal=None)
        request['seal'] = state_owner.fingerprint({key: request[key] for key in
                                                  ('command', 'lease', 'actor', 'scene', 'generation')})
        stacks.commands.append(request)


def poll_command(member, stacks):
    from native_leizang_seals_shared import validate_command
    request = stacks.shared_command
    if request is None or request['lease'] != member.lease.token or request['status'] != 'granted':
        return []
    own = member.runtime.document_mechanics.stacks
    if request['proposal'] is None:
        try:
            validate_command(member, request)
            request['proposal'] = own.choose(request['command'], stacks.saved)
        except ValueError as error:
            request.update(status='rejected', reason=str(error))
            own.portal_result(request, 'rejected', str(error))
            return []
    packets = own.commit_save(request['proposal'])
    request['status'] = 'committed'
    own.portal_result(request, 'executed', '卷轴已使用，本轮对应抗性已生效')
    member.publish()
    return packets


def owner_poll(stacks):
    member = stacks.r.shared_npc
    team = member.encounter.leizang
    service = bind(member)
    if not stacks.active():
        return stacks.cleanup()
    if stacks.proposal is not None:
        return stacks.save(None, stacks.proposal['event'])
    request = stacks.shared_command
    if request is not None:
        with team.registry.lock:
            target = member.encounter.members.get(request['lease'])
            if request['status'] == 'granted' and (target is None or target.closed):
                request.update(status='rejected', reason='使用卷轴的成员已经离场')
        if request['status'] in ('committed', 'rejected'):
            service.finish_mechanic(request['event'])
            stacks.shared_command = None
        return []
    with team.registry.lock:
        if member.encounter.combat_active is not None:
            return []
    packets = stacks.maintain_center()
    if packets:
        return packets
    if not stacks.boss['aggro']:
        return []
    with team.registry.lock:
        if stacks.commands and (stacks.saved is None or stacks.saved['release'] is None):
            request = stacks.commands[0]
            target = member.encounter.members.get(request['lease'])
            if target is None or target.closed:
                stacks.commands.popleft()
                return []
            event = 'lz-stack-form:' + request['command']['command_id']
            if service.acquire_mechanic(event, target.lease.token):
                stacks.shared_command = stacks.commands.popleft()
                request.update(event=event, status='granted')
            return []
    now = action_now(stacks.r)
    state = stacks.saved
    if state is None:
        return stacks.save(state_owner.initial(stacks.m.mid, now), 'lz-stack-start:' + stacks.token)
    if state['release'] is not None:
        if state['index'] == len(state['release']['hits']):
            return stacks.save(state_owner.complete(state), f'lz-stack-complete:{stacks.token}:{state["round"]}')
        return begin_hit(stacks)
    warning = state['warning']
    if warning is not None:
        if round(now * 1000) < warning['impact_ms']:
            return []
        with team.registry.lock:
            targets = []
            for target in sorted(member.encounter.members.values(), key=lambda item: item.lease.actor):
                if not team._eligible(target, now):
                    continue
                snapshot = target.snapshot
                choice = snapshot['leizang_stack_form']
                selected = (choice['school'] if choice is not None and choice['token'] == stacks.token
                            and choice['round'] == state['round'] else None)
                targets.append(dict(lease=target.lease.token, actor=target.lease.actor, scene=target.scene,
                                    position=list(snapshot['position']), maximum=snapshot['hp'][1], selection=selected))
        if not targets:
            return []
        sealed = state_owner.seal(state, now, targets, damage_for, stacks.boss['spawn_physical'])
        return stacks.save(sealed, f'lz-stack-release:{stacks.token}:{state["round"]}')
    if stacks.boss.get('battle_sequence') is not None:
        return []
    advanced = state_owner.advance(state, now, stacks.token, FORMS)
    if advanced is None:
        return []
    updated, kind = advanced
    return stacks.save(updated, f'lz-stack-{kind}:{stacks.token}:{updated["round"]}:{len(updated["layers"])}', notify=True)


def begin_hit(stacks):
    from native_dungeon_units import position as npc_position
    from native_longshou_party_incoming import Pending, seal_attack
    member = stacks.r.shared_npc
    team = member.encounter.leizang
    state = stacks.saved
    release = state['release']
    row = release['hits'][state['index']]
    event = f'lz-stack:{stacks.token}:{state["round"]}:{state["index"]}'
    with team.registry.lock:
        target = member.encounter.members.get(row['lease'])
        room = team.registry.rooms.get(member.encounter.team_id)
        valid = (target is not None and room is not None and target.lease in room.members
                 and not target.closed and target.ready and target.scene == row['scene']
                 and target.snapshot is not None and target.snapshot['hp'][0] > 0)
    if not valid:
        return stacks.save(state_owner.consume(state), event + ':retire')
    service = bind(member)
    if not service.acquire_incoming(event, row['lease']):
        return []
    with team.registry.lock:
        active = member.encounter.combat_active
        caster = replace(stacks.r._npc(), position=npc_position(active['npc'], active['npc_at'])[0])
        payload = dict(p3=True, token=stacks.token, round=state['round'], serial=row['serial'],
                       at_ms=release['at_ms'], form=row['form'], target=copy.deepcopy(row),
                       batch=release['seal'], index=state['index'], damage=row['damage'])
        attack = dict(event=event, owner=member.lease.token, target=target.lease.token,
                      target_scene=target.scene, npc=copy.deepcopy(active['npc']),
                      npc_identity=active['npc_identity'], generation=active['generation'],
                      skill=stacks.m.spec['feedback_skill'], flow=(stacks.r.flow + 1) & 65535,
                      phase=0, job=None, offset=0, skill_count=1, data={}, npc_combat=asdict(caster),
                      rng_before=stacks.r.rng.getstate(), status='pending', target_committed=False,
                      before_flow=stacks.r.flow, aim=tuple(row['position']), provider=False, leizang=payload)
        attack['seal'] = seal_attack(attack)
        member.incoming = Pending(attack, member)
        if target is not member:
            target.incoming = Pending(attack, target)
    stacks.r.emit('leizang_stack_queued', receipt=event, serial=row['serial'],
                  form=row['form'], actor=row['actor'], logical_at=release['at_ms'] / 1000)
    return []


def environment(source):
    payload = source.attack['leizang']
    return SealHit(source.member.runtime.document_mechanics.stacks, payload['serial'],
                   (source.member.lease.actor,), tuple(payload['target']['position']), payload['damage'],
                   skill_id=source.skill, source_actor=source.actor, at=payload['at_ms'] / 1000,
                   form=payload['form'], selection=payload['target']['selection'], shared_source=source)


def validate_batch(stacks, payload):
    state = stacks.saved
    release = None if state is None else state['release']
    if (release is None or release['seal'] != payload['batch'] or state['index'] != payload['index']
            or release['round'] != payload['round'] or release['at_ms'] != payload['at_ms']
            or release['hits'][state['index']] != payload['target']):
        raise ValueError('共享叠印原批次已变化')


def validate_hit(hit):
    from native_longshou_party_incoming import validate_source
    source = hit.shared_source
    validate_source(source)
    payload = source.attack['leizang']
    stacks = current(source.member)
    if (stacks is None or not stacks.active() or payload['token'] != stacks.token
            or hit.controller is not source.member.runtime.document_mechanics.stacks
            or hit.actors != (source.member.lease.actor,) or hit.serial != payload['serial']
            or hit.form != payload['form'] or hit.selection != payload['target']['selection']
            or hit.damage != payload['target']['damage'] or hit.damage != payload['damage']
            or hit.at != payload['at_ms'] / 1000 or hit.skill_id != source.skill
            or hit.source_actor != source.actor or hit.position != tuple(payload['target']['position'])
            or hit.before != '' or hit.ordinary_skill != 0 or hit.interval != 1.):
        raise ValueError('共享叠印逐式来源被改写')
    validate_batch(stacks, payload)


def finish_state(member, payload, draft):
    stacks = current(member)
    validate_batch(stacks, payload)
    draft.travel['instance']['leizang']['stacks'] = state_owner.consume(stacks.saved)


def poll(member):
    stacks = current(member)
    if stacks is None:
        return []
    packets = owner_poll(stacks) if member.is_owner else []
    packets.extend(poll_command(member, stacks))
    return member.broadcast(packets) if member.is_owner and packets else packets
