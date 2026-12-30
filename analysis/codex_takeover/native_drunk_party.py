"""Run cross-guild admission on each member's game connection."""
from contextlib import ExitStack
from dataclasses import dataclass, field
import hashlib

import family_drunk_protocol as wire
import family_drunk_state as state
from family_protocol import LOCAL_REJECT
from native_family import HOME_MAP, formal_home_member
from native_purchase_store import PurchaseError, transaction_lock


@dataclass
class PartyVisit:
    team_id: int
    revision: int
    leases: tuple
    raw: bytes
    home: int
    summon: dict
    cost: int
    started: int
    deadline: float
    party: dict
    tokens: dict = field(default_factory=dict)
    packets: dict = field(default_factory=dict)
    delivered: set = field(default_factory=set)
    arrivals: dict = field(default_factory=dict)
    released: set = field(default_factory=set)
    activating: int = 0
    committed: bool = False
    failure: str = ''


class PartyVisits:
    """The social lock serializes the batch. Only the owner writes each save."""

    def __init__(self, registry):
        self.registry = registry
        self.visits = {}

    def _current(self, lease):
        return next((visit for visit in self.visits.values()
                     if lease in visit.leases and lease.actor not in visit.released), None)

    def _online(self, visit):
        return {lease.actor for lease in visit.leases
                if (peer := self.registry.peers.get(lease.token)) is not None
                and peer.lease is lease and peer.connection.fileno() >= 0}

    def _roster_valid(self, visit):
        room = self.registry.rooms.get(visit.team_id)
        return (room is not None and room.revision == visit.revision
                and room.members == visit.leases
                and len(self._online(visit)) == len(room.members))

    def _discard_finished(self):
        for key, visit in list(self.visits.items()):
            if self._online(visit) <= visit.released:
                del self.visits[key]

    def reserved_slots(self, family):
        with self.registry.lock:
            return sum(len(visit.party['members']) - len(visit.tokens) for visit in self.visits.values()
                       if visit.summon['family'] == family and not visit.failure and not visit.committed
                       and self.registry.clock() < visit.deadline and self._roster_valid(visit))

    def start(self, service, room, home, summon, cost, raw, now):
        team = service.c.team
        with self.registry.lock:
            self._discard_finished()
            current = self._current(team.lease)
            if current and current.party['leader'] == team.actor and current.raw == raw:
                return []
            if any(self._current(lease) is not None for lease in room['leases']):
                return [wire.challenge_result(error=LOCAL_REJECT), service._chat('队伍已有醉侠入场申请。')]
            key = hashlib.sha256(service.c.instances.nonce.encode() + raw).hexdigest()
            party = dict(leader=team.actor, key=key, members=list(room['members']))
            visit = PartyVisit(room['team_id'], room['revision'], room['leases'], raw, home, summon,
                               cost, now, self.registry.clock() + 60, party)
            if not self._roster_valid(visit):
                return [wire.challenge_result(error=-52374)]
            if self.registry.scene_population(HOME_MAP, summon['family']) + self.reserved_slots(
                    summon['family']) + len(room['members']) > state.CROSS_CAPACITY:
                return [wire.challenge_result(error=-52373)]
            if service.store.state.wallets.get('bound_silver', 0) < cost:
                return [wire.challenge_result(error=LOCAL_REJECT), service._chat('碎银不足。')]
            self.visits[key] = visit
        return []

    def stage_load(self, service, raw):
        party = state.pending_party(service.store.state.travel)
        if party is None:
            return False
        with self.registry.lock:
            with service.c.social.lock:
                team = service.c.team
                self.registry._peer(team.lease, owner=True)
                visit = self.visits.get(party['key'])
                if visit is None or team.lease not in visit.leases:
                    return True
                actor = team.actor
                if visit.activating == actor:
                    return False
                if not visit.failure and actor in visit.delivered:
                    visit.arrivals.setdefault(actor, raw)
                return True

    def poll(self, service):
        team = service.c.team
        actor = team.actor
        with ExitStack() as locks:
            with self.registry.lock:
                # 保持 social 覆盖后续事务，但先释放 Registry。
                locks.enter_context(service.c.social.lock)
                self._discard_finished()
                visit = self._current(team.lease)
                if visit is None:
                    return []
                self.registry._peer(team.lease, owner=True)
                if not visit.failure and not visit.committed:
                    if self.registry.clock() >= visit.deadline:
                        visit.failure = '小队加载超时。'
                    elif not self._roster_valid(visit):
                        visit.failure = '小队成员或连接发生变化。'
                    elif service.c.social.membership(actor)['family_id'] != visit.home:
                        visit.failure = '小队成员已离开原帮派。'
            if visit.failure:
                return self._rollback(service, visit)
            if actor not in visit.tokens:
                try:
                    self._prepare(service, visit)
                except (OSError, ValueError) as error:
                    service.emit('family_drunk_party_reservation_failed', actor=actor, reason=str(error))
                    visit.failure = '小队成员入场保留失败。'
                    return self._rollback(service, visit)
            if len(visit.tokens) != len(visit.party['members']):
                return []
            if actor not in visit.delivered:
                visit.delivered.add(actor)
                return visit.packets.pop(actor)
            if visit.committed:
                return self._activate(service, visit)
            if actor == visit.party['leader'] and len(visit.arrivals) == len(visit.party['members']):
                locks.close()
                return self._commit(service, visit)
            return []

    def _prepare(self, service, visit):
        c, store, actor = service.c, service.store, service.mall.actor
        target = visit.summon['family']
        if formal_home_member(c) != visit.home or not store.state.powers[0][0] or c.world_mobs is None:
            raise ValueError('小队成员已离开可入场的本帮驻地')
        visits = state.weekly_visits(store.state.social['drunk_challenge'], visit.started)
        if state.admission_error(visits, target, visit.started):
            raise ValueError('小队成员的本周挑战资格已改变')
        cost = 0
        if actor == visit.party['leader']:
            cost = state.CROSS_COSTS[len(visits)]
            if cost != visit.cost:
                raise ValueError('队长的当前入场费用已改变')
        with transaction_lock(store):
            store.assert_current_save()
            packets = c.instances.enter_drunk_visit(visit.raw, visit.summon, cost,
                                                    party=visit.party, started=visit.started)
            if state.pending_party(store.state.travel) != visit.party:
                raise ValueError('小队成员未获得本次入场保留')
            visit.tokens[actor] = c.instances.context['admission']
            visit.packets[actor] = packets

    def _commit(self, service, visit):
        social, store = service.c.social, service.store
        family = visit.summon['family']
        with ExitStack() as locks:
            with self.registry.lock:
                locks.enter_context(social.lock)
                try:
                    summon, damage = social.drunk_encounter(family)
                    valid = (summon == visit.summon and state.open_encounter(
                        summon, damage, store.wall_clock()) and social.drunk_party_reserved(
                            visit.party, state.token(visit.summon), visit.tokens))
                except (OSError, ValueError) as error:
                    service.emit('family_drunk_party_validation_failed', actor=service.mall.actor,
                                 reason=str(error))
                    valid = False
                valid = (valid and not visit.failure and self._roster_valid(visit)
                         and self.registry.clock() < visit.deadline
                         and self.registry.scene_population(HOME_MAP, family) <= state.CROSS_CAPACITY)
            if valid:
                return self._activate(service, visit)
            visit.failure = '小队或目标场次已变更。'
            return self._rollback(service, visit)

    def _activate(self, service, visit):
        c, store, actor = service.c, service.store, service.mall.actor
        leader = actor == visit.party['leader']
        visit.activating = actor
        try:
            with transaction_lock(store):
                store.assert_current_save()
                packets = c._handle_request(0xd47, visit.arrivals[actor])
        except (OSError, PurchaseError) as error:
            service.emit('family_drunk_party_load_failed', actor=actor, reason=str(error))
            c.scene_ready = False
            if leader and store.state.travel['pending'] is not None:
                visit.failure = '队长入场提交失败。'
            return []
        finally:
            visit.activating = 0
            if leader:
                receipt = store.state.social['drunk_challenge']['visits'].get(visit.party['key'])
                if receipt is not None and receipt.get('party_members') == visit.party['members']:
                    visit.committed = True
        if store.state.travel['pending'] is not None:
            raise RuntimeError('小队加载回执未提交')
        visit.released.add(actor)
        return packets

    def _rollback(self, service, visit):
        c, store, actor = service.c, service.store, service.mall.actor
        packets = []
        if state.pending_party(store.state.travel) == visit.party:
            try:
                with transaction_lock(store):
                    store.assert_current_save()
                    leave_home = c.social.membership(actor)['family_id'] != visit.home
                    packets = c.travel.cancel_pending(leave_instance=leave_home)
            except (OSError, PurchaseError) as error:
                service.emit('family_drunk_party_refund_failed', actor=actor, reason=str(error))
                return []
            if actor == visit.party['leader']:
                packets.append(service.mall.money())
        visit.released.add(actor)
        if actor in visit.delivered:
            packets.insert(0, wire.challenge_quit_result())
        elif actor == visit.party['leader']:
            packets.insert(0, wire.challenge_result(error=LOCAL_REJECT))
        return [*packets, service._chat(visit.failure + ' 已撤销小队入场。')]
