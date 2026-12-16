"""八门唯一owner门序、原多连接目标事务和逐成员错门失败。

LOCAL固定门序、HP/100定力及五秒复起沿已验单人规则。
Registry只封存场次、目标和投递状态，各角色Store由本人线程提交。
"""
import copy
import hashlib
import uuid

ROUTES = {508499: (11305, 20908103), 508496: (11496, 20909103)}


def admit(manager, team, plane):
    from native_longshou_party import Encounter, Member
    from native_raid_team import TeamRejected
    registry = manager.registry
    with registry.lock:
        room = registry._room(team.lease)
        if room.team_type != 1 or not 2 <= len(room.members) <= 5:
            raise TeamRejected('共享八门需要2至5人的原普通队伍')
        encounter = manager.encounters.get(room.team_id)
        if encounter is not None and not encounter.closed and encounter.plane_id != plane:
            raise TeamRejected('当前队伍已有其他共享话本场次')
        if encounter is None or encounter.closed:
            if room.leader != team.actor:
                raise TeamRejected('请队长先进入本图神武门')
            mid, template = ROUTES[plane]
            instance = int.from_bytes(hashlib.sha256(uuid.uuid4().bytes).digest()[:8], 'big') or 1
            created = int(team.c.instances.wall_clock())
            encounter = Encounter(room.team_id, instance, team.lease, map_id=mid,
                                  plane_id=plane, boss_id=1, template_id=template, created=created)
            encounter.bamen = SharedBamen(encounter, registry)
            manager.encounters[room.team_id] = encounter
        if encounter.owner_lease not in room.members or room.leader != encounter.owner_lease.actor:
            raise TeamRejected('共享八门原队长已经离队或更换')
        registry._peer(encounter.owner_lease)
        if encounter.bamen.failure is not None:
            raise TeamRejected('八门本轮已经错破，请等待原场次重置')
        prior = encounter.members.get(team.lease.token)
        if prior is not None and not prior.closed:
            raise TeamRejected('当前连接已经预约共享八门')
        if sum(not m.closed for m in encounter.members.values()) >= 5:
            raise TeamRejected('神武门原五人容量已满')
        member = Member(manager, encounter, team)
        encounter.members[team.lease.token] = member
        return member


def failed(member):
    party = member.encounter.bamen
    return party is not None and party.failure is not None


def failure_pending(member):
    party = member.encounter.bamen
    return bool(party is not None and party.failure is not None
                and not party.failure['complete'] and not member.closed)


def poll_failure(member):
    party = member.encounter.bamen
    return [] if party is None else party.poll_failure(member)


def advancing(member):
    party = member.encounter.bamen
    return party is not None and party.next_boss_pending


def finish_owner(member):
    """前两位首领终杀结清后保留队伍，沿Runtime生成原下一首领。"""
    encounter = member.encounter
    if encounter.bamen is None or not member.is_owner or member.closed:
        return
    runtime = member.runtime
    boss = runtime.boss
    if boss is None or boss['hp'][0] > 0:
        return
    with member.manager.registry.lock:
        # 目标Store、源phase及后续已付款请求先由原Service结清或取消。
        if encounter.combat_active is not None or encounter.combat_queue:
            return
        peers = tuple(peer for peer in encounter.members.values() if not peer.closed)
        if any(peer.combat is not None and peer.combat.pending is not None for peer in peers):
            return
        if any(peer.outbox for peer in peers):
            return
        if boss['row']['boss_id'] == 1:
            if not encounter.bamen.complete:
                raise ValueError('八门尚未完成却请求下一首领')
            encounter.bamen.next_boss_pending = True
            return
        if boss['row']['boss_id'] == 2:
            food = encounter.bamen.haochuzi
            if (food.active_request is not None or food.reservation is not None
                    or any(not row['result_delivered']
                           and not encounter.members[row['source']].closed
                           for row in food.requests.values())
                    or any(peer.incoming is not None for peer in peers)):
                return
            encounter.bamen.next_boss_pending = True


def packet_actor(packet):
    op = int.from_bytes(packet[4:8], 'big')
    if op == 0x58d:
        return int.from_bytes(packet[58:66], 'big')
    if op in (0x597, 0xda3, 0x161, 0x162, 0x168, 7, 0xb):
        return int.from_bytes(packet[12:20], 'big')
    if op in (0x533, 0x15f):
        return int.from_bytes(packet[16:24], 'big')
    return None


class SharedBamen:
    def __init__(self, encounter, registry):
        self.encounter = encounter
        self.registry = registry
        self.nodes = {}
        self.identities = {}
        self.step = 0
        self.complete = False
        self.token = None
        self.failure = None
        self.reservation = None
        self.next_boss_pending = False
        self.haochuzi = None

    def view(self):
        return dict(generation=self.encounter.generation, boss_id=self.encounter.boss_id,
                    next_boss_pending=self.next_boss_pending, step=self.step,
                    complete=self.complete, failed=self.failure is not None,
                    token=self.token, nodes=copy.deepcopy(self.nodes))

    def _queue_nodes(self, member, nodes):
        from native_dungeon_shenwumen_bamen import ShenwumenBamen
        frames = []
        for node in nodes:
            if node['hp'][0] <= 0 or not node.get('visible', True):
                continue
            if node['actor'] == self.encounter.npc['actor']:
                current = member._queue_boss_snapshot()
            else:
                current = member._queue(ShenwumenBamen._spawn_packets(node), spawn=True)
            current[-1].bamen_actor = node['actor']
            frames.extend(current)
        if frames:
            frames[-1].bamen_view = self.view()
        return tuple(frames)

    def queue_snapshot(self, member):
        return self._queue_nodes(member, self.nodes.values())

    def delivered(self, member, packet):
        actor = packet.bamen_actor
        member.bamen_delivered[actor] = packet.generation
        if actor == self.encounter.npc['actor']:
            member.delivered = packet.generation
            member.runtime.document_control.actor = actor

    def broadcast(self, member, packets):
        from native_longshou_party import Frame
        if not member.is_owner:
            raise ValueError('八门状态只能由唯一NPC owner发布')
        runtime = member.runtime
        boss = runtime.boss
        if boss is None:
            if not self.next_boss_pending or not self.nodes:
                return packets
            with self.registry.lock:
                member._own()
                raw = [p for p in packets if type(p) is not Frame
                       and packet_actor(p) in self.nodes]
                output = ()
                for peer in self.encounter.members.values():
                    if peer.closed or not peer.ready:
                        continue
                    frames = peer._queue(raw)
                    peer.delivered = 0
                    peer.bamen_delivered.clear()
                    if peer is member:
                        output = frames
                self.nodes = {}
                self.identities = {}
                self.encounter.npc = None
                self.encounter.npc_identity = None
            return [*(p for p in packets if p not in raw), *output]
        mechanic = runtime.document_mechanics
        if boss['row']['boss_id'] == 3:
            from native_dungeon_miaotianwang import MiaoTianwang
            from native_miaotianwang_shared import Team
            expected = runtime.rows[2]
            with self.registry.lock:
                member._own()
                if (not self.next_boss_pending or self.encounter.boss_id != 2
                        or self.nodes or self.haochuzi.active_request is not None
                        or type(mechanic) is not MiaoTianwang
                        or (boss['row']['boss_id'], boss['row']['template_id'])
                        != (expected['boss_id'], expected['template_id'])):
                    raise ValueError('第三首领缺少原郝厨子结清及真实苗天王生成')
                self.encounter.boss_id = 3
                self.encounter.template_id = expected['template_id']
                self.encounter.miaotianwang = Team(member, mechanic)
                self.next_boss_pending = False
                self.haochuzi = None
                self.encounter.bamen = None
            return member.broadcast(packets)
        from native_dungeon_shenwumen_bamen import ShenwumenBamen
        from native_dungeon_haochuzi import Haochuzi
        gate = boss['row']['boss_id'] == 1
        expected = runtime.rows[0 if gate else 1]
        if ((boss['row']['boss_id'], boss['row']['template_id'])
                != (expected['boss_id'], expected['template_id'])):
            raise ValueError('共享首领与实际原顺序或模板不符')
        if gate:
            if type(mechanic) is not ShenwumenBamen:
                raise ValueError('八门共享缺少原机关owner')
            live = {boss['actor']: boss, **mechanic.nodes}
        else:
            if type(mechanic) is not Haochuzi or not (self.next_boss_pending
                    or self.encounter.boss_id == 2):
                raise ValueError('第二首领缺少真实八门衔接或原郝厨子owner')
            live = {boss['actor']: boss}
        with self.registry.lock:
            member._own()
            previous = self.nodes
            new_round = self.encounter.npc_identity != id(boss)
            fresh = set(live) if new_round else set(live) - set(previous)
            if new_round:
                self.encounter.generation += 1
                self.encounter.npc_identity = id(boss)
                self.encounter.threat.clear()
                self.encounter.threat_receipts.clear()
                self.encounter.selected = None
                self.failure = None
                self.reservation = None
                for peer in self.encounter.members.values():
                    peer.delivered = 0
                    peer.bamen_delivered.clear()
            self.nodes = copy.deepcopy(live)
            self.identities = {actor: id(node) for actor, node in live.items()}
            if gate:
                self.step, self.complete, self.token = mechanic.step, mechanic.complete, mechanic.token
            else:
                self.encounter.boss_id = boss['row']['boss_id']
                self.encounter.template_id = boss['row']['template_id']
                if new_round:
                    self.next_boss_pending = False
                from native_haochuzi_shared import Team
                if self.haochuzi is None or self.haochuzi.mechanic is not mechanic:
                    self.haochuzi = Team(member, mechanic)
                self.haochuzi.publish()
            self.encounter.npc = self.nodes[boss['actor']]
            actors = set(previous) | set(live)
            raw = [p for p in packets if type(p) is not Frame and packet_actor(p) in actors]
            output = ()
            for peer in self.encounter.members.values():
                if peer.closed or not peer.ready:
                    continue
                # 新实体的spawn/powers由同一快照生成一次，原leave继续按顺序交付。
                kept = [p for p in raw if not (packet_actor(p) in fresh
                        and int.from_bytes(p[4:8], 'big') in (0x58d, 0xda3))]
                frames = peer._queue(kept)
                frames += self._queue_nodes(peer, (live[a] for a in live if a in fresh))
                if frames:
                    frames[-1].bamen_view = self.view()
                if peer is member:
                    output = frames
        return [*(p for p in packets if p not in raw), *output]

    def target(self, member, registry, actor):
        from native_longshou_party import SharedNpcTarget, _SEAL
        from native_dungeon_units import position
        with self.registry.lock:
            member._own()
            node = self.nodes.get(actor)
            if (not member.ready or node is None or node['hp'][0] <= 0
                    or not node.get('visible', True)
                    or member.bamen_delivered.get(actor) != self.encounter.generation):
                raise ValueError('八门目标尚未完整交付或已经离场')
            if self.failure is not None:
                raise ValueError('八门本轮已错破')
            before = copy.deepcopy(node)
            physical, wire = position(before, member.runtime.clock())
            return SharedNpcTarget(_SEAL, member, registry, actor,
                                   self.encounter.generation, before, physical, wire)

    def living_target(self, member, registry, actor):
        with self.registry.lock:
            node = self.nodes.get(actor)
            if (node is None or node['hp'][0] <= 0 or not node.get('visible', True)
                    or self.failure is not None or not member.ready
                    or member.bamen_delivered.get(actor) != self.encounter.generation):
                return None
            from native_longshou_party_combat import selected
            return selected(registry, actor)

    def within(self, member, registry, origin, radius, *, height_cm=None):
        from native_career_target_registry import inside_radius
        with self.registry.lock:
            targets = tuple(self.living_target(member, registry, actor) for actor in self.nodes)
            return tuple(t for t in targets if t is not None
                         and inside_radius(origin, t.physical, radius, height_cm=height_cm))

    def capture(self, job, runtime):
        live = {runtime.boss['actor']: runtime.boss}
        if self.encounter.boss_id == 1:
            live.update(runtime.document_mechanics.nodes)
        job['bamen_nodes'] = copy.deepcopy(live)
        job['bamen_identities'] = {actor: id(node) for actor, node in live.items()}

    def prepare_target(self, service, job):
        from native_dungeon_units import target, stage_hits
        from native_longshou_party_combat import apply_npc_patch
        runtime = service.member.runtime
        if 'bamen_prepared' in job:
            saved = job['bamen_prepared']
            if runtime.store.state is not saved['before'] or saved['draft'] != saved['content']:
                raise ValueError('八门共享原Store或封存提案已改变')
            return saved['draft'], saved['rng']
        payload = job['payload']
        actors = {q['target'] for q in payload['quotes']} | {a for a, _ in payload['patches']}
        for actor in actors:
            node = target(runtime, actor)
            before = job['bamen_nodes'][actor]
            if (id(node) != job['bamen_identities'][actor]
                    or tuple(node['hp']) != tuple(before['hp'])
                    or tuple(node['dingli']) != tuple(before['dingli'])):
                raise ValueError('八门目标预约内权威状态已改变')
        draft = copy.deepcopy(runtime.store.state)
        rng = copy.deepcopy(runtime.rng)
        if (job['kind'] in ('phase', 'tick') and job['source'] == service.member.lease.token
                and payload['rng_after'] is not None):
            rng.setstate(payload['rng_after'])
        stage_hits(runtime, draft, payload['quotes'], rng, impact_receipt=payload['receipt'])
        transition = (runtime.document_mechanics.stage_hits(draft, payload['quotes'], shared=True,
                                                           dingli_effects=payload['dingli_effects'])
                      if self.encounter.boss_id == 1 else None)
        draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [payload['receipt']])[-256:]
        bases = dict(payload.get('patch_bases', ()))
        for actor, proposal in payload['patches']:
            apply_npc_patch(target(runtime, actor), bases.get(actor, job['bamen_nodes'][actor]),
                            proposal, runtime.clock())
        movement = payload.get('target_motion')
        if movement is not None:
            actor = movement['actor']
            quote = next((q for q in reversed(payload['quotes']) if q['target'] == actor), None)
            hp = tuple(quote['damage_plan']['new_hp'] if quote else job['bamen_nodes'][actor]['hp'])
            if movement['generation'] != job['generation'] or movement['expected_hp'] != hp:
                raise ValueError('八门目标位移与本次伤害提案不符')
        if self.encounter.boss_id == 2:
            runtime.document_mechanics.stage_boundary(draft)
        job['bamen_prepared'] = dict(before=runtime.store.state, draft=draft,
                                    content=copy.deepcopy(draft), rng=rng, transition=transition)
        return draft, rng

    def install_target(self, service, job, runtime, payload, quotes, rng):
        from native_dungeon_units import target, install_hits
        from native_dungeon_packets import build_unit_dead
        import time
        packets = install_hits(runtime, quotes)
        actors = dict.fromkeys([q['target'] for q in quotes] + [a for a, _ in payload['patches']])
        statuses = payload['target_statuses']
        status_actor = payload.get('context', {}).get('target')
        if statuses:
            actors[status_actor] = None
        movement = payload.get('target_motion')
        if movement is not None:
            actors[movement['actor']] = None
        for actor in actors:
            node = target(runtime, actor)
            local = dict(payload,
                patches=tuple((a, p) for a, p in payload['patches'] if a == actor),
                target_statuses=statuses if actor == status_actor else (),
                target_feedback=(), target_motion=movement if movement and movement['actor'] == actor else None)
            selected = dict(job, npc=job['bamen_nodes'][actor])
            packets.extend(service._install_target_effects(selected, runtime, node, local))
        packets.extend(payload.get('target_feedback', ()))
        transition = job['bamen_prepared']['transition']
        if transition is not None:
            if transition['failed']:
                runtime.document_mechanics.failed = True
                self.seal_failure(service.member, transition)
            else:
                packets.extend(runtime.document_mechanics.install_hits(transition))
        if job['source'] == service.member.lease.token and job['kind'] in ('phase', 'tick'):
            job['target_rng_after'] = rng.getstate()
        else:
            runtime.rng.setstate(rng.getstate())
        service._threat(job, payload)
        for quote in quotes:
            if quote['damage_plan']['killed']:
                packets.append(build_unit_dead(quote['target'], timestamp=int(time.time())))
        service.member.broadcast(packets)
        self.encounter.combat_history[(job['source'], job['event'])] = 'target_committed'
        job['status'] = 'committed'

    def seal_failure(self, owner, transition):
        with self.registry.lock:
            if self.failure is not None:
                raise ValueError('八门错误事件已经封存')
            self.failure = dict(event=transition['receipt'], reason=transition['reason'],
                at=owner.runtime.clock(), generation=self.encounter.generation, complete=False,
                targets={m.lease.token: dict(member=m, scene=m.scene, prepared=None, status='pending')
                         for m in self.encounter.members.values() if not m.closed})

    def poll_failure(self, member):
        from native_longshou_party_combat import bind
        from native_dungeon_failure import prepare, commit
        with self.registry.lock:
            if self.failure is None or self.failure['complete'] or member.closed:
                return []
            batch = self.failure
            member._own()
            if member.is_owner and self.reservation is None:
                service = bind(member)
                pending = any(m.combat is not None and m.combat.pending is not None
                              for m in self.encounter.members.values() if not m.closed)
                if not pending and service.acquire_mechanic(batch['event'], member.lease.token):
                    self.reservation = self.encounter.combat_active
            if self.reservation is None:
                return []
            row = batch['targets'].get(member.lease.token)
            if row is None or not member.ready:
                return []
            if row['scene'] is None:
                row['scene'] = member.scene
            if (member.scene != row['scene'] or self.encounter.generation != batch['generation']
                    or self.encounter.combat_active is not self.reservation):
                raise ValueError('八门失败凭据已离开原场次')
            if row['status'] == 'fault':
                raise RuntimeError('八门失败Store提交后异常，禁止重放')
            runtime = member.runtime
            if row['status'] == 'pending':
                if runtime.store.state.powers[0][0] <= 0:
                    row['status'] = 'already_dead'
                else:
                    if row['prepared'] is None:
                        # 队员没有生成机关，由独立失败接收对象接受原个人死亡安装。
                        mechanic = runtime.document_mechanics if member.is_owner else FailureReceiver()
                        row['prepared'] = prepare(runtime, mechanic, batch['event'], batch['reason'])
                    row['status'] = 'committing'
        packets = []
        if row['status'] == 'committing':
            proposal = row['prepared']
            try:
                packets = commit(proposal, at=batch['at'])
                member.publish()
            except OSError as error:
                with self.registry.lock:
                    row['status'] = 'fault' if runtime.store.state is not proposal['before'] else 'pending'
                if row['status'] == 'fault':
                    raise
                runtime.emit('shared_bamen_failure_write_retry', receipt=batch['event'], error=str(error))
                return []
            except Exception:
                with self.registry.lock:
                    row['status'] = 'fault' if runtime.store.state is not proposal['before'] else 'pending'
                raise
            with self.registry.lock:
                row['status'] = 'committed'
                for peer in self.encounter.members.values():
                    if peer is not member and not peer.closed and peer.ready:
                        peer._queue(packets)
        if member.is_owner:
            with self.registry.lock:
                for target in batch['targets'].values():
                    peer = target['member']
                    if target['status'] == 'pending' and (peer.closed
                            or self.encounter.members.get(peer.lease.token) is not peer):
                        target['status'] = 'retired'
                if any(t['status'] == 'fault' for t in batch['targets'].values()):
                    raise RuntimeError('八门全队失败含已提交异常')
                if all(t['status'] in ('committed', 'already_dead', 'retired')
                       for t in batch['targets'].values()):
                    bind(member).finish_mechanic(batch['event'])
                    batch['complete'] = True
                    self.reservation = None
                    self.encounter.inactive_at = self.registry.clock()
        return packets


class FailureReceiver:
    def __init__(self):
        self.failed = False
