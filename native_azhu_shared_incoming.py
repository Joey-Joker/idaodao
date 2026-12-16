
"""阿筑普通来袭共享原NPC调度，并由各连接的历史动作结算。"""
from dataclasses import dataclass

from native_dungeon_damage import DamageRejected
from npc_position_history import HistoryPaused


@dataclass(frozen=True)
class Aim:
    action: object
    hub: object
    target: object
    position: tuple

    def validate(self, action):
        if action is not self.action or self.hub.owner.runtime is not action.owner:
            raise ValueError('阿筑选敌不属于本次原动作')
        self.hub.validate()
        return self.position


def select(action, hub):
    at = action.boundary.received_ns
    try:
        sight = hub.snapshot(at, at)
    except HistoryPaused:
        return None
    poses = {hub.owner.lease.token: (action.position, action.wire_position)}
    for participant in sight.living(at):
        if participant.lease_token == hub.owner.lease.token:
            continue
        path = sight.paths.get(participant)
        if path is not None:
            point = path.position_at(at)
            poses[participant.lease_token] = point['physical'], point['wire']
    with hub.registry.lock:
        choice = hub.owner.choose(poses=poses, at=action.at)
        if choice is None:
            return None
        target = hub.encounter.members[hub.encounter.selected]
        return Aim(action, hub, target, choice['position'])


@dataclass(frozen=True)
class Completion:
    action: object
    pending: object
    store: object

    @property
    def committed(self):
        return self.store is not self.action.before.before_store

    def validate(self, action):
        member = self.pending.member
        attack = self.pending.attack
        if (action is not self.action or member.runtime is not action.owner
                or self.store is not action.owner.store.state or 'azhu_at' not in attack):
            raise ValueError('阿筑普通来袭完成凭据与原动作或存档不符')
        if member.is_owner:
            if attack['status'] != 'complete' or action.owner.flow != attack['flow']:
                raise ValueError('阿筑NPC原调度尚未安装')
        elif (not self.committed or not self.pending.committed
                or not attack['target_committed'] or attack['target'] != member.lease.token
                or self.store is not self.pending.prepared['store']):
            raise ValueError('阿筑普通来袭未安装在实际受方存档')


def poll(member):
    pending = member.incoming
    attack = pending.attack
    status = attack['status']
    if not pending.blocked:
        member.incoming = None
        return []
    if status in ('target_fault', 'owner_fault'):
        raise RuntimeError('阿筑共享来袭已提交后异常，禁止重放：' + attack['error'])
    c = member.team.c
    actions = c._azhu_actions
    if actions is None:
        from native_azhu_scheduler import for_coordinator
        scheduler = for_coordinator(c)
        if scheduler is None:
            return []
        actions = scheduler.actions
    if actions.closed:
        if member.is_owner:
            from native_longshou_party_incoming import close
            close(member, 'azhu_owner_actions_closed')
        elif status == 'pending':
            with member.manager.registry.lock:
                if attack['status'] == 'pending':
                    attack.update(status='missed', reason='azhu_receiver_actions_closed')
        return []
    if actions.pending:
        return actions.poll()
    if member.is_owner:
        # 受方原时间戳可能比发招稍晚，团长只推进历史，不发起下一击。
        boundary = attack.get('azhu_receiver_boundary')
        if status in ('received', 'missed') or (
                status == 'pending' and boundary is not None
                and member.encounter.azhu_party.end_ns < boundary.received_ns):
            return actions.autonomous('azhu_incoming', args=(pending,))
    elif status == 'pending':
        from native_career_counter_motion import incoming_ready
        if incoming_ready(member.runtime, c.active[0].entry_skills):
            boundary = c._request_source.poll()
            with member.manager.registry.lock:
                attack['azhu_receiver_boundary'] = boundary
            return actions.autonomous('azhu_incoming', args=(pending,), boundary=boundary)
    return []


def execute(coordinator, pending):
    from native_career_action_read import active
    from native_career_incoming import Deferred
    from native_dungeon_control import AwaitGround
    from native_longshou_party_incoming import _finish, _receive

    action = active(coordinator.dungeon)
    member = pending.member
    attack = pending.attack
    if member is not coordinator.shared_npc or member.incoming is not pending or not pending.blocked:
        return []
    if member.is_owner:
        if attack['status'] not in ('received', 'missed'):
            return []
        try:
            packets = _finish(pending, action=action)
        except Exception as error:
            if attack.get('counter_committed') or member.runtime.store.state is not action.before.before_store:
                attack.update(status='owner_fault', error=str(error))
            raise
    else:
        if attack['status'] != 'pending' or attack['azhu_receiver_boundary'] is not action.boundary:
            return []
        try:
            packets = _receive(pending, action=action)
        except DamageRejected as error:
            with member.manager.registry.lock:
                if attack['status'] == 'pending':
                    attack.update(status='missed', reason=error.code)
            return []
        except (AwaitGround, Deferred):
            return []
        except OSError:
            if attack['target_committed'] or member.runtime.store.state is not action.before.before_store:
                attack.update(status='target_fault', error='受方Store已提交')
                raise
            with member.manager.registry.lock:
                attack['target_commit_started'] = False
                if attack['status'] == 'retired_commit_pending':
                    attack['status'] = 'rejected'
                    member.encounter.incoming_history[attack['event']]['status'] = 'retired_uncommitted'
                pending.prepared = None
            raise
        except Exception as error:
            if attack['target_committed'] or member.runtime.store.state is not action.before.before_store:
                attack.update(status='target_fault', error=str(error))
            raise
    action.record_party_incoming(Completion(action, pending, action.owner.store.state))
    return packets


def relayed(relay):
    for receipt in relay.action.party_incoming:
        receipt.validate(relay.action)
        pending = receipt.pending
        member = pending.member
        if not member.is_owner:
            with member.manager.registry.lock:
                a = pending.attack
                if a['status'] == 'target_committed':
                    a['status'] = 'received'
