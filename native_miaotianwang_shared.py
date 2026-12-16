"""神武门当前第三首领共享缠影与Portal救援，各Store由本人连接提交。

靠近采用LOCAL三维300厘米且同层。原F与双首领分离另行验收。
"""
import copy
from dataclasses import asdict, dataclass, replace
import hashlib
import math
import random

from native_dungeon_hazard import HazardHit
from native_dungeon_miaotianwang import BOSSES, MiaoTianwang, contains, resources

ROUTES = {508499: (11305, BOSSES[11305]), 508496: (11496, BOSSES[11496])}
RESCUE_DISTANCE = 300


def signature(value):
    return hashlib.sha256(repr(value).encode('utf-8')).hexdigest()


def request_signature(request):
    return signature(tuple(request[key] for key in
        ('command', 'token', 'generation', 'source', 'target', 'bound_receipt', 'event')))


def current(runtime):
    member = runtime.shared_npc
    return None if member is None else member.encounter.miaotianwang


def bound(runtime):
    team = current(runtime)
    if team is None:
        mechanic = runtime.document_mechanics
        return type(mechanic) is MiaoTianwang and mechanic.bound()
    member = runtime.shared_npc
    saved = runtime.context.get('miaotianwang') if runtime.context else None
    return bool(saved and saved['bound'] and saved['token'] == team.token
                and runtime.store.state.powers[0][0] > 0 and not member.closed
                and not team.encounter.closed and team.encounter.npc is not None
                and team.encounter.npc['hp'][0] > 0)


def local_view(runtime):
    saved = runtime.context.get('miaotianwang') if runtime.context else None
    return dict(bound=bound(runtime), token=None if saved is None else saved['token'],
                receipt=None if saved is None or not saved['bound'] else
                saved.get('bound_receipt', 'legacy:' + saved['token'] + ':' + str(saved['actor'])))


def stage_boundary(runtime, draft):
    team = current(runtime)
    context = draft.travel.get('instance')
    if team is None or not context or 'miaotianwang' not in context:
        return
    state = context['miaotianwang']
    if (context['id'] != team.encounter.instance or context['phase'] != 'active'
            or runtime.shared_npc.closed or team.encounter.closed or state['token'] != team.token
            or team.encounter.npc is not None and team.encounter.npc['hp'][0] <= 0
            or draft.powers[0][0] <= 0):
        context.pop('miaotianwang')


def publish(runtime):
    """沿雷藏现成首领准入方式，发布队长已真实生成的第三首领。"""
    from native_raid_team import RaidTeam, TeamRejected
    from native_longshou_party import Encounter, Member, manager
    r = runtime
    if r.shared_npc is not None or not r.active() or r.context['plane_id'] not in ROUTES:
        return
    mechanic = r.document_mechanics
    if type(r.c.team) is not RaidTeam or type(mechanic) is not MiaoTianwang or mechanic.pending is not None:
        return
    if mechanic.saved is not None and mechanic.saved['warning'] is not None:
        return
    mid, template = ROUTES[r.context['plane_id']]
    if (r.index != 2 or r.boss['hp'][0] <= 0
            or (r.context['map_id'], r.boss['row']['template_id']) != (mid, template)):
        return
    service = manager(r.c.team)
    with service.registry.lock:
        peer = service.registry._peer(r.c.team.lease, owner=True)
        room = service.registry.rooms.get(peer.team_id)
        if room is None or room.team_type != 1 or room.leader != r.mall.actor or not 2 <= len(room.members) <= 5:
            return
        prior = service.encounters.get(room.team_id)
        if prior is not None and not prior.closed:
            raise TeamRejected('当前队伍已有其他共享场次')
        encounter = Encounter(room.team_id, r.context['id'], r.c.team.lease, map_id=mid,
                              plane_id=r.context['plane_id'], boss_id=3, template_id=template,
                              created=r.context['created'])
        owner = Member(service, encounter, r.c.team)
        encounter.members[owner.lease.token] = owner
        encounter.miaotianwang = Team(owner, mechanic)
        service.encounters[room.team_id] = encounter
        owner.committed()
        owner.loaded(r)
        r.shared_npc = owner


def available(team, plane):
    from native_raid_team import RaidTeam
    from native_longshou_party import manager
    if type(team) is not RaidTeam or plane not in ROUTES:
        return False
    service = manager(team)
    with service.registry.lock:
        peer = service.registry._peer(team.lease, owner=True)
        room = service.registry.rooms.get(peer.team_id)
        if room is None:
            return False
        encounter = service.encounters.get(room.team_id)
        return bool(encounter is not None and not encounter.closed and encounter.plane_id == plane
                    and encounter.miaotianwang is not None)


def admit(team, plane):
    from native_raid_team import TeamRejected
    from native_longshou_party import Member, manager
    service = manager(team)
    with service.registry.lock:
        room = service.registry._room(team.lease)
        encounter = service.encounters.get(room.team_id)
        if (room.team_type != 1 or encounter is None or encounter.closed or encounter.plane_id != plane
                or encounter.miaotianwang is None or encounter.owner_lease not in room.members
                or room.leader != encounter.owner_lease.actor):
            raise TeamRejected('请队长先生成本图苗天王场次')
        owner = encounter.members[encounter.owner_lease.token]
        peer = service.registry._peer(encounter.owner_lease)
        if (not owner.ready or not peer.ready or peer.scene != owner.scene
                or peer.member['instance'] != encounter.instance or encounter.npc is None
                or encounter.npc['hp'][0] <= 0):
            raise TeamRejected('苗天王原场次已失效')
        prior = encounter.members.get(team.lease.token)
        if prior is not None and not prior.closed:
            raise TeamRejected('本人已在该共享场次')
        if sum(not m.closed for m in encounter.members.values()) >= 5:
            raise TeamRejected('神武门原五人容量已满')
        member = Member(service, encounter, team)
        encounter.members[team.lease.token] = member
        return member


def blocked(member):
    team = member.encounter.miaotianwang
    if team is None or team.active_rescue is None or member.closed:
        return False
    request = team.active_rescue
    return request['status'] in ('queued', 'committing', 'committed') and member.lease.token in (
        request['source'], request['target'], team.owner.lease.token)


def pending_batch(member):
    team = member.encounter.miaotianwang
    return bool(team is not None and team.slash_batch is not None
                and not member.encounter.closed and not team.owner.closed)


def continuation(member, event, target):
    if not member.is_owner or not pending_batch(member):
        return False
    batch = member.encounter.miaotianwang.slash_batch
    if batch['pending'] is not None or batch['index'] == len(batch['targets']):
        return False
    row = batch['targets'][batch['index']]
    return target == row['lease'] and event == batch['event'] + ':' + str(batch['index'])


@dataclass(frozen=True)
class SharedHit(HazardHit):
    shared_source: object = None
    kind: str = ''

    @property
    def source(self):
        return self.shared_source.attack['npc']

    @property
    def receipt(self):
        return self.shared_source.attack['event']

    def validate(self):
        from native_longshou_party_incoming import validate_source
        validate_source(self.shared_source)
        attack = self.shared_source.attack
        if (self.controller.encounter.miaotianwang is not self.controller
                or attack['miaotianwang']['token'] != self.controller.token
                or self.kind != attack['miaotianwang']['warning']['kind']
                or self.actors != (self.shared_source.member.lease.actor,)):
            raise ValueError('苗天王共享来袭封存来源改变')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan['notes'] = ['苗天王资料行为沿原职业防护，周期/几何/伤害为LOCAL。']
        return plan

    def stage(self, draft, control):
        self.validate()
        runtime = self.shared_source.member.runtime
        context = draft.travel['instance']
        old = context.get('miaotianwang')
        if old is None or old['token'] != self.controller.token:
            old = dict(token=self.controller.token, actor=runtime.mall.actor, serial=0,
                       bound=False, warning=None, knife_left=0,
                       next_bind_ms=0, next_knife_ms=0, next_slash_ms=0)
        state = copy.deepcopy(old)
        if self.kind == 'bind' and control is not None and draft.powers[0][0] > 0:
            state.update(bound=True, bound_receipt=self.receipt)
        context['miaotianwang'] = state
        stage_boundary(runtime, draft)


def environment(source):
    from native_dungeon_damage import DamageRejected
    attack = source.attack
    team = source.member.encounter.miaotianwang
    payload = attack['miaotianwang']
    sample = source.member.runtime._sample()
    if sample is None or not contains(payload['warning'], sample[0], team.rules):
        raise DamageRejected('outside_miaotianwang_warning')
    kind = payload['warning']['kind']
    return SharedHit(team, payload['serial'], (source.member.lease.actor,), tuple(sample[0]),
                     team.rules[kind]['damage'], skill_id=source.skill, source_actor=source.actor,
                     shared_source=source, kind=kind)


class Team:
    def __init__(self, owner, mechanic):
        self.owner = owner
        self.r = mechanic.r
        self.mechanic = mechanic
        self.encounter = owner.encounter
        self.registry = owner.manager.registry
        self.token = mechanic.token
        self.rules = mechanic.rules
        self.rescues = {}
        self.active_rescue = None
        self.reservation = None
        self.slash_batch = None

    def eligible(self, member):
        from native_longshou_party import FRESH_SECONDS
        room = self.registry.rooms.get(self.encounter.team_id)
        if member is None or room is None or member.lease not in room.members or member.closed or not member.ready:
            return False
        peer = self.registry.peers.get(member.lease.token)
        value = member.snapshot
        return bool(peer is not None and peer.lease is member.lease and peer.ready
                    and peer.connection.fileno() >= 0 and peer.scene == member.scene
                    and (peer.member['map_id'], peer.member.get('instance', 0)) == (self.encounter.map_id, self.encounter.instance)
                    and value is not None and value['hp'][0] > 0
                    and member.delivered == self.encounter.generation
                    and 0 <= self.registry.clock() - value['at'] <= FRESH_SECONDS)

    def synchronize(self):
        mechanic = self.owner.runtime.document_mechanics
        if type(mechanic) is MiaoTianwang and mechanic is not self.mechanic:
            self.retire(None, 'boss_generation_changed')
            self.mechanic, self.token = mechanic, mechanic.token

    def sample(self, warning):
        with self.registry.lock:
            target_token = self.encounter.selected if warning is None else warning['shared_target']['lease']
            target = self.encounter.members.get(target_token)
            if not self.eligible(target):
                return None
            if warning is not None and (warning['shared_target']['scene'] != target.scene
                    or warning['shared_target']['generation'] != self.encounter.generation):
                return None
            return dict(lease=target.lease.token, scene=target.scene, generation=self.encounter.generation,
                        position=tuple(target.snapshot['position']), bound=target.snapshot['miaotianwang']['bound'])

    def begin_slash(self, warning):
        with self.registry.lock:
            self.owner._own()
            if self.slash_batch is None:
                if self.encounter.combat_active is not None or self.encounter.combat_queue or self.active_rescue is not None:
                    return []
                targets = tuple(dict(lease=member.lease.token, scene=member.scene,
                                     generation=self.encounter.generation)
                                for member in sorted(self.encounter.members.values(), key=lambda member: member.lease.actor)
                                if self.eligible(member))
                serial = self.mechanic.saved['serial']
                self.slash_batch = dict(event=f'miao-shared:{self.r.instance}:{self.token}:{serial}:slash',
                    token=self.token, generation=self.encounter.generation,
                    npc_identity=self.encounter.npc_identity, serial=serial,
                    warning=copy.deepcopy(warning), targets=targets, index=0, pending=None, closing=False)
        return self.poll_slash()

    def poll_slash(self):
        with self.registry.lock:
            self.owner._own(live=False)
            batch = self.slash_batch
            if (self.owner.closed or self.encounter.closed or batch['token'] != self.token
                    or batch['generation'] != self.encounter.generation
                    or batch['npc_identity'] != id(self.r.boss)):
                self.slash_batch = None
                return []
            previous = batch['pending']
            if previous is not None:
                if previous['status'] not in ('complete', 'rejected', 'retired_committed'):
                    return []
                batch['index'] += 1
                batch['pending'] = None
            if self.r.boss['hp'][0] <= 0:
                self.slash_batch = None
                return []
            while batch['index'] < len(batch['targets']):
                row = batch['targets'][batch['index']]
                target = self.encounter.members.get(row['lease'])
                if not self.eligible(target) or target.scene != row['scene']:
                    batch['index'] += 1
                    continue
                return self.begin(dict(row, position=tuple(target.snapshot['position'])),
                                  batch['warning'], batch=batch)
            # 每个受方已由原Incoming完成源回执，再一次结束本次预警。
            if self.r.store.state.powers[0][0] <= 0:
                self.slash_batch = None
                return []
            if not batch['closing']:
                if (self.mechanic.saved['serial'] != batch['serial']
                        or self.mechanic.saved['warning'] != batch['warning']):
                    raise ValueError('苗天王大劈批次结束前原预警改变')
                after = self.mechanic.resolved_state()
                after['serial'] -= 1
                self.mechanic.prepare(after, 'slash_complete')
                batch['closing'] = True
            proposal = self.mechanic.pending
        try:
            packets = self.mechanic.finish()
        except OSError:
            if self.r.store.state is not proposal['before']:
                raise
            return []
        with self.registry.lock:
            self.slash_batch = None
        self.r.emit('miaotianwang_shared_slash_complete', receipt=batch['event'],
                    serial=batch['serial'] + 1, recipients=len(batch['targets']))
        return packets

    def begin(self, target_row, warning, *, batch=None):
        from native_longshou_party_combat import bind
        from native_longshou_party_incoming import Pending, seal_attack
        from native_dungeon_units import position
        runtime = self.owner.runtime
        serial = self.mechanic.saved['serial'] if batch is None else batch['serial']
        event = (f'miao-shared:{runtime.instance}:{self.token}:{serial}' if batch is None
                 else batch['event'] + ':' + str(batch['index']))
        service = bind(self.owner)
        if not service.acquire_incoming(event, target_row['lease']):
            return []
        with self.registry.lock:
            active = self.encounter.combat_active
            npc = copy.deepcopy(active['npc'])
            caster = replace(runtime._npc(), position=position(npc, active['npc_at'])[0])
            attack = dict(event=event, owner=self.owner.lease.token, target=target_row['lease'],
                target_scene=target_row['scene'], npc=npc, npc_identity=active['npc_identity'],
                generation=active['generation'], skill=resources()['encounters'][str(self.encounter.map_id)]['feedback_skill'],
                flow=(runtime.flow + 1) & 65535, phase=0, job=None, offset=0, skill_count=1, data={},
                npc_combat=asdict(caster), rng_before=runtime.rng.getstate(), status='pending',
                target_committed=False, before_flow=runtime.flow, aim=target_row['position'], provider=False,
                miaotianwang=dict(token=self.token, serial=serial, warning=copy.deepcopy(warning)))
            if batch is not None:
                attack['miaotianwang']['slash_index'] = batch['index']
                batch['pending'] = attack
            attack['seal'] = seal_attack(attack)
            target = self.encounter.members[target_row['lease']]
            self.owner.incoming = Pending(attack, self.owner)
            if target is not self.owner:
                target.incoming = Pending(attack, target)
        runtime.emit('miaotianwang_shared_queued', receipt=event, actor=target.lease.actor, hit_kind=warning['kind'])
        return []

    def members(self, request):
        if request_signature(request) != request['seal']:
            raise ValueError('缠影救援请求内容改变')
        if (self.encounter.closed or request['token'] != self.token
                or request['generation'] != self.encounter.generation
                or self.encounter.npc is None or self.encounter.npc['hp'][0] <= 0):
            raise ValueError('缠影救援场次已结束')
        source = self.encounter.members.get(request['source'])
        target = self.encounter.members.get(request['target'])
        if source is target or not self.eligible(source) or not self.eligible(target):
            raise ValueError('救援需要同场存活且已交付的另一名队友')
        if source.snapshot['miaotianwang']['bound']:
            raise ValueError('被缠者不能救援')
        saved = target.snapshot['miaotianwang']
        if not saved['bound'] or (saved['token'], saved['receipt']) != (self.token, request['bound_receipt']):
            raise ValueError('原束缚已解除或换代')
        a, b = source.snapshot['position'], target.snapshot['position']
        if a[3] != b[3] or math.dist(a[:3], b[:3]) > RESCUE_DISTANCE:
            raise ValueError('救援需要同层且距离不超过LOCAL300厘米')
        return source, target

    def make_request(self, member, command):
        operation = command['operation']
        if not operation.startswith('rescue:') or not operation[7:].isdigit():
            raise ValueError('无效缠影救援操作')
        actor = int(operation[7:])
        target = next((m for m in self.encounter.members.values() if m.lease.actor == actor), None)
        if target is None or target.snapshot is None:
            raise ValueError('救援目标未在本场发布')
        request = dict(command=copy.deepcopy(command), token=command['mechanic_token'],
            generation=self.encounter.generation, source=member.lease.token, target=target.lease.token,
            bound_receipt=target.snapshot['miaotianwang']['receipt'],
            event='miao-rescue:' + member.lease.token + ':' + command['command_id'],
            status='queued', prepared=None, delivered=1, history=['queued'])
        request['seal'] = request_signature(request)
        return request

    def enqueue(self, member, command):
        key = (member.lease.token, command['command_id'])
        with self.registry.lock:
            member._own()
            if key in self.rescues:
                if self.rescues[key]['command'] != command:
                    raise ValueError('救援command_id已被复用')
                return
            request = self.make_request(member, command)
            self.members(request)
            self.rescues[key] = request
        member.runtime.emit('miaotianwang_rescue', receipt=request['event'], status='queued')

    def receive(self, member, request):
        runtime = member.runtime
        with self.registry.lock:
            member._own()
            self.members(request)
            if self.reservation is not self.encounter.combat_active:
                raise ValueError('缠影救援原预约已改变')
            if request['prepared'] is None:
                if local_view(runtime)['receipt'] != request['bound_receipt'] or not bound(runtime):
                    raise ValueError('缠影救援本人Store束缚已改变')
                before = runtime.store.state
                draft = copy.deepcopy(before)
                after = draft.travel['instance']['miaotianwang']
                after['bound'] = False
                after.pop('bound_receipt', None)
                draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [request['event']])[-256:]
                if type(runtime.document_mechanics) is MiaoTianwang:
                    runtime.document_mechanics.stage_boundary(draft)
                stage_boundary(runtime, draft)
                request['prepared'] = dict(before=before, draft=draft, signature=signature(draft))
            proposal = request['prepared']
            if runtime.store.state is not proposal['before'] or signature(proposal['draft']) != proposal['signature']:
                raise ValueError('缠影救援原Store提案已改变')
            request['status'] = 'committing'
        try:
            runtime._commit(proposal['draft'])
        except Exception:
            with self.registry.lock:
                request['status'] = 'fault' if runtime.store.state is not proposal['before'] else 'queued'
            raise
        with self.registry.lock:
            request['status'] = 'committed'
            request['history'].append('committed')
        runtime.emit('miaotianwang_rescue', receipt=request['event'], status='committed', actor=member.lease.actor)
        member.publish()
        return runtime._notice('队友已解除缠影。')

    def poll(self, member):
        from native_longshou_party_combat import bind
        packets = []
        if self.slash_batch is not None:
            return self.poll_slash() if member.is_owner else []
        with self.registry.lock:
            if member.is_owner and self.active_rescue is None and not member.closed:
                for request in self.rescues.values():
                    if request['status'] != 'queued':
                        continue
                    try:
                        self.members(request)
                    except ValueError as error:
                        request.update(status='rejected', reason=str(error))
                        request['history'].append('rejected')
                        continue
                    if bind(member).acquire_mechanic(request['event'], request['target']):
                        self.active_rescue = request
                        self.reservation = self.encounter.combat_active
                    break
            request = self.active_rescue
        if request is not None and request['status'] == 'fault':
            raise RuntimeError('缠影救援Store提交后失败，禁止重放')
        if request is not None and request['target'] == member.lease.token and request['status'] == 'queued':
            try:
                packets.extend(self.receive(member, request))
            except OSError as error:
                if request['status'] == 'fault':
                    raise
                member.runtime.emit('miaotianwang_rescue_retry', receipt=request['event'], error=str(error))
            except ValueError as error:
                if request['status'] == 'fault':
                    raise
                with self.registry.lock:
                    request.update(status='rejected', reason=str(error))
                    request['history'].append('rejected')
        with self.registry.lock:
            if member.is_owner and request is not None and request['status'] in ('committed', 'rejected'):
                if self.encounter.combat_active is self.reservation:
                    bind(member).finish_mechanic(request['event'])
                if request['status'] == 'committed':
                    request['status'] = 'executed'
                    request['history'].append('executed')
                self.active_rescue = None
                self.reservation = None
            for request in self.rescues.values():
                if request['source'] != member.lease.token:
                    continue
                portal = member.runtime.c.portal
                for status in request['history'][request['delivered']:]:
                    with portal.lock:
                        portal.seen[request['command']['command_id']] = status
                        portal.last_result = dict(command_id=request['command']['command_id'], status=status,
                            message=request.get('reason', '缠影救援' + status))
                    request['delivered'] += 1
        if member.is_owner:
            self.finish_owner()
        return packets

    def finish_owner(self):
        from native_career_action_read import now as action_now
        from npc_protocol import build_npc_leave
        runtime = self.owner.runtime
        boss = runtime.boss
        if self.owner.closed or boss is None or boss['hp'][0] > 0 or action_now(runtime) < runtime.next_stage:
            return
        with self.registry.lock:
            if (self.encounter.combat_active is not None or self.encounter.combat_queue
                    or self.active_rescue is not None or self.reservation is not None):
                return
            peers = tuple(peer for peer in self.encounter.members.values() if not peer.closed)
            if any(peer.incoming is not None or peer.combat is not None and peer.combat.pending is not None
                   for peer in peers):
                return
            # 原Frame必须先实际送达，_retire随后排入唯一NPC leave。
            if any(peer.outbox for peer in peers):
                return
            runtime._cancel_walk_query()
            packets = self.mechanic.cleanup()
            for actor, node in runtime.dungeon_units.items():
                if node.get('visible', True):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            self.owner._retire('miaotianwang_last_boss_finished')
            for peer in peers:
                peer.return_pending = False
                peer._queue(packets)
            self.encounter.npc = None
            self.encounter.npc_identity = None
            runtime.boss = None
            runtime.document_mechanics = None
            runtime.index += 1

    def retire(self, member, reason):
        if member is None:
            self.slash_batch = None
        for request in self.rescues.values():
            if member is not None and member.lease.token not in (request['source'], request['target']):
                continue
            if request['status'] == 'queued':
                request.update(status='rejected', reason=reason)
                request['history'].append('rejected')

    def snapshot(self, member):
        with self.registry.lock:
            operations, targets = [], []
            for target in self.encounter.members.values():
                if target.closed or target.snapshot is None or not target.snapshot['miaotianwang']['bound']:
                    continue
                targets.append(target.lease.actor)
                command = dict(command_id='view', operation='rescue:' + str(target.lease.actor),
                               mechanic_token=self.token, mechanic_round=self.encounter.generation)
                request = self.make_request(member, command)
                try:
                    self.members(request)
                    enabled = True
                except ValueError:
                    enabled = False
                operations.append(dict(id=command['operation'], label='解救 ' + str(target.lease.actor), enabled=enabled))
            return dict(kind='miaotianwang', title='苗天王·队友解缠', token=self.token,
                round=self.encounter.generation, targets=targets, operations=operations, entities=[],
                text='未被缠的存活队友可在同层300厘米内解缠，距离为LOCAL。',
                original_f_verified=False, multiplayer_ready=True)


def finish_attack(pending):
    from native_longshou_party_combat import bind, apply_npc_patch, control_feedback_at
    from native_longshou_party import Frame
    from native_dungeon_units import stage_hits, install_hits
    member, attack = pending.member, pending.attack
    runtime = member.runtime
    team = member.encounter.miaotianwang
    mechanic = runtime.document_mechanics
    if (id(runtime.boss) != attack['npc_identity'] or runtime.flow != attack['before_flow']
            or member.encounter.generation != attack['generation']):
        raise ValueError('苗天王共享来袭原owner已改变')
    payload = attack['miaotianwang']
    result = attack.get('result')
    batch = None
    if 'slash_index' in payload:
        batch = team.slash_batch
        if (batch is None or batch['pending'] is not attack or batch['index'] != payload['slash_index']
                or batch['token'] != payload['token'] or batch['serial'] != payload['serial']
                or batch['warning'] != payload['warning']):
            raise ValueError('苗天王大劈受方批次或原预警改变')
    owner_died = (attack['target'] == member.lease.token and result is not None
                  and result['plan']['killed'] and runtime.store.state.powers[0][0] <= 0)
    if batch is not None and runtime.store.state.powers[0][0] <= 0:
        owner_died = True
    if (mechanic.token != payload['token'] or not owner_died and (mechanic.saved is None
            or mechanic.saved['serial'] != payload['serial'] or mechanic.saved['warning'] != payload['warning'])):
        raise ValueError('苗天王共享来袭原预警已改变')
    if 'owner_proposal' not in attack:
        draft = copy.deepcopy(runtime.store.state)
        rng = random.Random()
        rng.setstate(attack['rng_before'] if result is None else result['npc_rng_after'])
        quotes = () if result is None else result['quotes']
        stage_hits(runtime, draft, quotes, rng, impact_receipt=attack['event'] + ':counter')
        if not owner_died and batch is None:
            draft.travel['instance']['miaotianwang'] = mechanic.resolved_state()
        draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [attack['event'] + ':finish'])[-256:]
        mechanic.stage_boundary(draft)
        stage_boundary(runtime, draft)
        attack['owner_proposal'] = dict(before=runtime.store.state, draft=draft,
                                        signature=signature(draft), rng=rng, quotes=quotes)
    proposal = attack['owner_proposal']
    if runtime.store.state is not proposal['before'] or signature(proposal['draft']) != proposal['signature']:
        raise ValueError('苗天王来袭完成Store提案被改写')
    try:
        runtime._commit(proposal['draft'])
    except Exception:
        if runtime.store.state is not proposal['before']:
            attack.update(status='owner_fault', error='苗天王调度Store成功后失败')
        raise
    attack['counter_committed'] = True
    packets = install_hits(runtime, proposal['quotes'])
    visuals = ()
    if result is not None:
        for actor, patch in result['patches']:
            if actor != runtime.boss['actor']:
                raise ValueError('苗天王来袭反击目标不符')
            after, stop = apply_npc_patch(runtime.boss, attack['npc'], patch, runtime.clock())
            after['hp'] = tuple(runtime.context['hp'][str(actor)])
            runtime.boss.clear()
            runtime.boss.update(after)
            if stop is not None:
                runtime._cancel_walk_query()
                packets.extend((stop, *control_feedback_at(result['control_feedback'], patch, runtime.clock())))
                if result['counter_visuals'] and runtime.clock() < patch['career_shared_control']['suppression'][1]:
                    visuals = result['counter_visuals']
        if proposal['quotes']:
            bind(member).committed_counter_threat(attack)
        with member.manager.registry.lock:
            for peer in member.encounter.members.values():
                if not peer.closed and peer.ready and peer.lease.token != attack['target']:
                    peer._queue(result['packets'])
    runtime.rng.setstate(proposal['rng'].getstate())
    runtime.flow = attack['flow']
    packets = [p for p in member.broadcast(packets) if type(p) is not Frame]
    if visuals:
        with member.manager.registry.lock:
            for peer in member.encounter.members.values():
                if not peer.closed and peer.ready:
                    peer._queue(visuals)
    bind(member).finish_incoming(attack['event'])
    attack['status'] = 'complete'
    runtime.emit('miaotianwang_shared_complete', receipt=attack['event'], hit_kind=payload['warning']['kind'])
    return packets
