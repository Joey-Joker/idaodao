"""成员金扇由原Service预约，团长消费实体，本人安装token与冷却。"""
import copy
import hashlib
import json
import math
import re
from dataclasses import replace


def inventory(state):
    # 已发布的version=4存档尚无金扇字段，首次实际交互才写入。
    return state.get('gold', dict(tokens=[], use_after=0, receipts=[]))


def cycle_at(elapsed):
    return max(-1, int((elapsed - 65000) // 100000))


def validate_inventory(state):
    from native_dungeon_azhu_state import fields, number, point
    bag = inventory(state)
    fields(bag, ('tokens', 'use_after', 'receipts'), '成员金扇')
    number(bag['use_after'], 0, 2**53 - 1, '成员投扇冷却')
    if type(bag['tokens']) is not list or len(bag['tokens']) > 4:
        raise ValueError('成员金扇token数量不符')
    ids = set()
    for item in bag['tokens']:
        fields(item, ('id', 'cycle', 'position', 'receipt'), '成员金扇token')
        if (type(item['cycle']) is not int or not 0 <= item['cycle'] <= cycle_at(state['elapsed'])
                or type(item['id']) is not str or re.fullmatch(
                    state['generation'] + ':' + str(item['cycle']) + r':gold:[0-3]', item['id']) is None
                or item['id'] in ids):
            raise ValueError('成员金扇token代次或唯一性不符')
        ids.add(item['id'])
        point(item['position'], '成员金扇原掉落位置')
        if type(item['receipt']) is not str or not item['receipt'].startswith('shared:gold:'):
            raise ValueError('成员金扇缺少原领取回执')
    receipts = bag['receipts']
    if (type(receipts) is not list or len(receipts) > 256 or len(set(receipts)) != len(receipts)
            or any(type(row) is not str or not 1 <= len(row) <= 160 for row in receipts)):
        raise ValueError('成员金扇操作回执不符')


def validate_claims(state):
    from native_dungeon_azhu_state import fields, integer
    claims = state.get('party_gold', {})
    if type(claims) is not dict or len(claims) > 4:
        raise ValueError('共享金扇领取记录不符')
    occupied = {item['id'] for key in ('gold', 'tokens', 'flights') for item in state[key]}
    for identity, claim in claims.items():
        if (type(identity) is not str or re.fullmatch(
                state['generation'] + ':' + str(state['cycle']) + r':gold:[0-3]', identity) is None
                or identity in occupied):
            raise ValueError('共享金扇领取与地面/token/flight重复')
        fields(claim, ('actor', 'lease', 'receipt'), '共享金扇领用人')
        integer(claim['actor'], 1, 2**64 - 1, '金扇领用actor')
        if type(claim['lease']) is not str or re.fullmatch('[0-9a-f]{32}', claim['lease']) is None:
            raise ValueError('共享金扇领用租约不符')
        if type(claim['receipt']) is not str or not claim['receipt'].startswith('shared:gold:'):
            raise ValueError('共享金扇领取回执不符')
    if len(occupied) + len(claims) > 4 or state['closed'] and claims:
        raise ValueError('共享金扇总量或终态不符')


def prune(state):
    if 'gold' not in state:
        return
    bag = state['gold']
    bag['tokens'] = [item for item in bag['tokens']
                     if not state['closed'] and item['cycle'] == cycle_at(state['elapsed'])]
    if state['closed']:
        bag['use_after'] = 0


def snapshot(mechanic):
    member = mechanic.member
    with member.manager.registry.lock:
        mechanic.validate_source()
        owner = mechanic.hub.owner.runtime
        source = owner.document_mechanics
        if not source.ready or source.token != mechanic.token:
            raise ValueError('共享金扇原场地尚未就绪')
        return copy.deepcopy(source.state), copy.deepcopy(owner.boss)


def offerings(mechanic, source):
    state = mechanic.state
    bag = inventory(state)
    position = state['position']
    center = source['ground']['center']
    enabled = (mechanic.active() and not state['paused'] and not source['closed'] and not source['paused']
               and cycle_at(state['elapsed']) == source['cycle'])
    result = []
    for kind, items in (('pickup', source['gold']), ('throw', bag['tokens'])):
        for index, item in enumerate(items, 1):
            request = dict(generation=state['generation'], epoch=state['epoch'],
                           cycle=source['cycle'], item=copy.deepcopy(item), kind=kind,
                           actor=mechanic.member.lease.actor, lease=mechanic.member.lease.token)
            signature = json.dumps(request, sort_keys=True, separators=(',', ':'))
            identity = 'azhu-member:' + hashlib.sha256(signature.encode()).hexdigest()
            allowed = enabled and item['cycle'] == source['cycle']
            if kind == 'pickup':
                allowed = (allowed and len(bag['tokens']) < 4 and position[3] == item['position'][3]
                           and math.dist(position[:3], item['position'][:3]) <= 180)
                label = '拾取金扇 ' + str(index) + '（1.8米内）'
            else:
                allowed = (allowed and position[3] == center[3]
                           and math.dist(position[:3], center[:3]) <= 4000
                           and state['elapsed'] >= bag['use_after'])
                label = '投掷金扇 ' + str(index) + '（朝阿筑）'
            result.append((dict(id=identity, label=label, enabled=allowed), request))
    return result


def public(mechanic):
    if not mechanic.ready:
        mechanic.portal_operations = {}
        return dict(title='阿筑 · LOCAL 共享金扇', text='正在等待本人位置就绪。',
                    token=mechanic.query_token, round=-1, operations=[], geometry=None)
    source, boss = snapshot(mechanic)
    offers = offerings(mechanic, source)
    mechanic.portal_operations = {operation['id']: request for operation, request in offers}
    state = mechanic.state
    bag = inventory(state)
    from native_dungeon_azhu import fan_position, wave_time
    now = source['elapsed']
    geometry = dict(kind='azhu', elapsed=state['elapsed'], closed=state['closed'],
        paused=state['paused'], reason=state['reason'], center=list(source['ground']['center']),
        player=dict(position=list(state['position']), radius=40),
        boss=dict(position=list(boss['physical']), hp=list(boss['hp'])),
        lanterns=[dict(position=list(point), radius=160) for point in source['ground']['lanterns']],
        paths=copy.deepcopy(source['ground']['paths']), marks=[],
        fans=[dict(id=item['id'], kind=item['kind'], position=fan_position(item, now),
                   radius=item['radius']) for item in source['fans']],
        flowers=[dict(item, radius=250) for item in source['flowers']],
        gold=copy.deepcopy(source['gold']), tokens=copy.deepcopy(bag['tokens']),
        flights=copy.deepcopy(source['flights']), stacks=state['stacks'],
        stacks_until=state['stacks_until'], use_after=bag['use_after'],
        next_dance=wave_time((source['wave_index'] // 18) * 18), cue=None)
    return dict(title='阿筑 · LOCAL 共享金扇',
        text='本人实际走到金扇1.8米内拾取，40米内投向阿筑。冷却2秒，飞行1秒，离线补充伤害500000。',
        token=state['generation'], round=source['cycle'],
        operations=[operation for operation, _ in offers], geometry=geometry)


def enqueue(runtime, command):
    from native_career_action_read import active
    from native_longshou_party_combat import bind
    from native_azhu_party_service import remember
    from native_azhu_shared_damage import seal_source

    mechanic = runtime.document_mechanics
    action = active(runtime)
    if action is None:
        raise ValueError('成员金扇必须从本人原Actions进入')
    mechanic.check_time()
    source, _ = snapshot(mechanic)
    if command['mechanic_token'] != mechanic.token or command['mechanic_round'] != source['cycle']:
        raise ValueError('成员金扇场次或轮次已变化')
    request = next((request for operation, request in offerings(mechanic, source)
                    if operation['id'] == command['operation'] and operation['enabled']), None)
    if request is None or mechanic.portal_operations.get(command['operation']) != request:
        raise ValueError('成员金扇操作或实际位置已变化')
    cid = command['command_id']
    if cid in inventory(mechanic.state)['receipts']:
        raise ValueError('成员金扇指令已提交')
    member = mechanic.member
    service = bind(member)
    with member.manager.registry.lock:
        member._own()
        if service.blocked:
            raise ValueError('成员尚有原共享事务等待结清')
        remember(service)
        event = 'gold:' + cid
        receipt = 'shared:gold:' + member.lease.token + ':' + cid
        draft = copy.deepcopy(runtime.store.state)
        state = draft.travel['instance']['mechanics']['state']
        bag = state.setdefault('gold', dict(tokens=[], use_after=0, receipts=[]))
        if request['kind'] == 'pickup':
            bag['tokens'].append(dict(request['item'], receipt=receipt))
        else:
            bag['tokens'].remove(request['item'])
            bag['use_after'] = state['elapsed'] + 2000
        bag['receipts'] = (bag['receipts'] + [cid])[-256:]
        state['serial'] += 1
        payload = dict(receipt=receipt, command=copy.deepcopy(command), request=request,
            position=tuple(action.position), source_at=action.at, source_serial=mechanic.serial,
            quotes=(), patches=(), actions=(), target_statuses=(), dingli_effects=())
        service.pending = dict(event=event, gold_command=copy.deepcopy(command))
        service.proposed = draft
        service.finish = finish_source
        job = dict(kind='gold', source=member.lease.token, event=event, status='queued', payload=payload)
        seal_source(service, job)
        proof = replace(job['azhu_source'], at=action.at)
        job['azhu_source'] = replace(proof, signature=proof.digest(payload))
        member.encounter.combat_queue.append(job)
    return []


def rejection(service, job):
    """仅检查已封存请求在目标边界是否仍可执行；原来源凭据另作严格验证。"""
    from native_azhu_shared_damage import validate_source
    member = service.member
    source = member.encounter.members[job['source']]
    proof = validate_source(source.combat, job)
    request = job['payload']['request']
    mechanic = member.runtime.document_mechanics
    state = mechanic.state
    own = proof.before_store.travel['instance']['mechanics']['state']
    if (source.closed or not source.ready or proof.before_store.powers[0][0] <= 0
            or source.runtime.document_mechanics.hub is not member.encounter.azhu_party
            or request['generation'] != state['generation'] or request['cycle'] != state['cycle']
            or state['closed'] or state['paused']):
        return '金扇原成员、场次或轮次已结束。'
    if (request['actor'], request['lease'], request['epoch'], job['payload']['source_serial']) != (
            source.lease.actor, source.lease.token, own['epoch'], own['serial']):
        raise ValueError('成员金扇缺少原本人身份/epoch/Store序号')
    item = request['item']
    point = job['payload']['position']
    if tuple(own['position']) != point:
        raise ValueError('成员金扇位置必须来自原已结清历史')
    if request['kind'] == 'pickup':
        if item not in state['gold']:
            return '这把金扇已被领取。'
        if len(inventory(own)['tokens']) >= 4 or point[3] != item['position'][3] or math.dist(point[:3], item['position'][:3]) > 180:
            raise ValueError('成员金扇拾取缺少原180cm位置')
    else:
        if request['kind'] != 'throw' or item not in inventory(own)['tokens']:
            raise ValueError('成员金扇投掷缺少本人原token')
        claim = state.get('party_gold', {}).get(item['id'])
        if claim != dict(actor=source.lease.actor, lease=source.lease.token, receipt=item['receipt']):
            return '这把金扇的原领取凭据已失效。'
        center = state['ground']['center']
        if (point[3] != center[3] or math.dist(point[:3], center[:3]) > 4000
                or own['elapsed'] < inventory(own)['use_after']):
            raise ValueError('成员金扇投掷缺少原40米范围或2秒冷却')
    return None


def stage_target(combat, draft, job):
    combat.validate_base()
    combat.m.check_time()
    request = job['payload']['request']
    state = combat.state
    claims = state.setdefault('party_gold', {})
    item = request['item']
    if request['kind'] == 'pickup':
        state['gold'].remove(item)
        claims[item['id']] = dict(actor=request['actor'], lease=request['lease'],
                                  receipt=job['payload']['receipt'])
    else:
        claims.pop(item['id'])
        state['flights'].append(dict(id=item['id'], due=state['elapsed'] + 1000))
    state['receipts'] = (state['receipts'] + [job['payload']['receipt']])[-256:]
    combat.controls.append(request['kind'])


def cancel_source(service, reason):
    pending = service.pending
    if pending is not None and 'gold_command' in pending:
        service.member.team.c.portal.cancel_azhu_command(pending['gold_command'], reason)


def retire_committed(service, job, reason):
    """目标已接力后场次退役，领取失效或已发射flight保留，不再发放可重用token。"""
    encounter = service.member.encounter
    if encounter.combat_active is not job or job['kind'] != 'gold' or job['status'] != 'committed':
        raise ValueError('共享金扇退役须原已接力目标')
    source = encounter.members[job['source']].combat
    source.pending['cancel_reason'] = reason
    encounter.combat_history[(job['source'], job['event'])] = 'retired_gold_committed'
    job['status'] = 'retired_gold_committed'
    encounter.combat_active = None


def finish_source(service, job):
    from native_career_action_read import active
    from native_azhu_shared_damage import validate_source
    from native_dungeon_azhu_combat import member_control, validate, installed, finish_targets

    member = service.member
    runtime = member.runtime
    action = active(runtime)
    if action is None or action.boundary is not service.party_boundary:
        raise ValueError('成员金扇收尾必须保持原请求边界')
    with member.manager.registry.lock:
        member._own(live=False)
        validate_source(service, job)
        if member.encounter.combat_active is not job or job['status'] != 'committed':
            raise ValueError('成员金扇收尾缺少原目标提交')
        transition = member_control(runtime.document_mechanics, service.proposed, job['payload']['request']['kind'])
        validate(transition, service.proposed)
    packets = []
    def after_store():
        packets.extend(installed(transition))
        packets.extend(finish_targets(transition))
    before = runtime.store.state
    try:
        runtime._commit(service.proposed, after_store=after_store)
        action.record_control(transition)
    except Exception as error:
        if runtime.store.state is not before:
            job.update(status='source_fault', error=str(error))
        raise
    with member.manager.registry.lock:
        job['status'] = 'settled'
        member.encounter.combat_history[(job['source'], job['event'])] = 'settled'
        member.encounter.combat_active = None
        command = service.pending['gold_command']
        service.pending = None
        service.proposed = None
        service.finish = None
    portal = member.team.c.portal
    with portal.lock:
        portal.seen[command['command_id']] = 'executed'
        portal.last_result = dict(command_id=command['command_id'], status='executed',
                                  message='已拾取金扇。' if transition.payload['controls'] == ['pickup'] else '金扇已投出，1秒后抵达阿筑。')
    runtime.emit('azhu_member_gold_committed', command_id=command['command_id'],
                 kind=job['payload']['request']['kind'], receipt=job['payload']['receipt'])
    return packets
