"""藏之缚共享轮次，Registry只传凭据，每份Store由本人socket线程提交。"""
from dataclasses import asdict, replace
import copy
import hashlib
import json
import math
import random

from native_dungeon_leizang import Leizang, LeizangHit, resources
from native_longshou_party import FRESH_SECONDS, LEIZANG
from native_longshou_party_combat import bind


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def store_signature(value):
    return hashlib.sha256(repr(value).encode()).hexdigest()


def rescue_signature(request):
    return fingerprint({key: request[key] for key in
                        ('command', 'token', 'round', 'generation', 'source', 'target', 'event')})


def local_state(runtime, token, now):
    return dict(token=token, boss_actor=runtime.shared_npc.encounter.npc['actor'],
                player_actor=runtime.mall.actor, round=0, serial=0,
                next_bind_ms=round(now * 1000) + resources()['rules']['first_bind_ms'],
                next_hit_ms=0, targets=[], phase_done=False)


def validate_saved(state, actor):
    required = {'owner', 'owner_lease', 'generation', 'round', 'serial', 'next_bind_ms',
                'next_hit_ms', 'bound', 'batch', 'done'}
    if type(state) is not dict or set(state) != required or state['owner'] != actor:
        raise ValueError('共享藏之缚存档owner不符')
    if type(state['owner_lease']) is not str or not state['owner_lease']:
        raise ValueError('共享藏之缚存档连接不符')
    for key in ('owner', 'generation', 'round', 'serial', 'next_bind_ms', 'next_hit_ms'):
        if type(state[key]) is not int or state[key] < 0:
            raise ValueError('共享藏之缚存档数值不符')
    if type(state['done']) is not bool or type(state['bound']) is not list:
        raise ValueError('共享藏之缚存档目标不符')
    batch = state['batch']
    if batch is not None:
        if set(batch) != {'serial', 'round', 'at_ms', 'binding', 'targets', 'index', 'seal'}:
            raise ValueError('共享藏之缚批次字段不符')
        sealed = {key: value for key, value in batch.items() if key not in ('index', 'seal')}
        if fingerprint(sealed) != batch['seal'] or not 0 <= batch['index'] <= len(batch['targets']) <= 5:
            raise ValueError('共享藏之缚封存目标被改写')
    for row in state['bound'] + ([] if batch is None else batch['targets']):
        if (type(row) is not dict or set(row) != {'lease', 'actor', 'scene', 'position', 'maximum'}
                or type(row['lease']) is not str or type(row['actor']) is not int
                or type(row['maximum']) is not int or row['maximum'] <= 0
                or type(row['position']) is not list or len(row['position']) != 4):
            raise ValueError('共享藏之缚真实成员记录不符')
    if len(state['bound']) > 5 or len({row['lease'] for row in state['bound']}) != len(state['bound']):
        raise ValueError('共享藏之缚目标重复')


def attach(member):
    encounter = member.encounter
    if encounter.plane_id not in LEIZANG or member.closed or not member.ready:
        return None
    with member.manager.registry.lock:
        team = encounter.leizang
        if team is not None and team.state['generation'] != encounter.generation:
            if not member.is_owner:
                return None
            team.retire('npc_generation_changed')
            team = None
        if team is None:
            if not member.is_owner or encounter.npc is None:
                return None
            if type(member.runtime.document_mechanics) is not Leizang:
                return None
            if member.snapshot is None:
                return None
            team = Team(member)
            encounter.leizang = team
        runtime = member.runtime
        if runtime.document_mechanics is None:
            runtime.document_mechanics = Leizang(runtime)
        return team


def paralyzed(runtime):
    member = runtime.shared_npc
    state = runtime.context.get('leizang') if runtime.context else None
    if member is None or not state or member.closed or member.encounter.closed:
        return False
    with member.manager.registry.lock:
        npc = member.encounter.npc
        team = member.encounter.leizang
        return bool(team is not None and not team.state['done'] and npc is not None
                    and npc['hp'][0] * 100 > npc['hp'][1] * team.spec['p1_end_percent']
                    and runtime.store.state.powers[0][0] > 0
                    and state['token'] == team.token and runtime.mall.actor in state['targets'])


def blocked(member):
    team = member.encounter.leizang
    if team is None:
        return False
    with member.manager.registry.lock:
        job = member.encounter.combat_active
        rescuer = None if team.active_rescue is None else team.active_rescue['source']
        return bool(job is not None and job['kind'] == 'leizang'
                    and member.lease.token in (job['source'], job['target'], rescuer))


def poll(member):
    team = attach(member)
    if team is None:
        return []
    return team.poll(member)


def stage_boundary(runtime, draft):
    context = draft.travel.get('instance')
    if not context or context['id'] != runtime.instance or 'leizang' not in context:
        return
    member = runtime.shared_npc
    state = context['leizang']
    with member.manager.registry.lock:
        npc = member.encounter.npc
        team = member.encounter.leizang
        hp = context['hp'].get(str(state['boss_actor']), npc['hp'] if npc else (0, 1))
    spec = resources()['encounters'][str(context['map_id'])]
    if context['phase'] != 'active' or member.closed or member.encounter.closed:
        context.pop('leizang')
    elif team is not None and state['token'] != team.token:
        context.pop('leizang')
    elif hp[0] * 100 <= hp[1] * spec['p1_end_percent']:
        state.update(targets=[], next_hit_ms=0, phase_done=True)
        if 'shared' in state:
            state['shared'].update(done=True, bound=[], next_hit_ms=0)
    elif draft.powers[0][0] <= 0:
        state.update(targets=[], next_hit_ms=0)


def environment(source):
    if source.attack['leizang'].get('p3'):
        from native_leizang_stacks_shared import environment as stack_environment
        return stack_environment(source)
    if source.attack['leizang'].get('p2'):
        from native_leizang_seals_shared import environment as seal_environment
        return seal_environment(source)
    member = source.member
    runtime = member.runtime
    payload = source.attack['leizang']
    return LeizangHit(runtime.document_mechanics, payload['serial'], (member.lease.actor,),
                      tuple(payload['target']['position']), payload['damage'],
                      skill_id=source.skill, source_actor=source.actor,
                      interval=resources()['rules']['lightning_interval_ms'] / 1000,
                      at=payload['at_ms'] / 1000, binding=payload['binding'], shared_source=source)


def validate_hit(hit):
    from native_longshou_party_incoming import validate_source
    source = hit.shared_source
    validate_source(source)
    payload = source.attack['leizang']
    team = source.member.encounter.leizang
    if (team is None or payload['token'] != team.token or team.state['done']
            or source.member.runtime.document_mechanics is not hit.controller
            or hit.actors != (source.member.lease.actor,) or hit.serial != payload['serial']
            or hit.binding != payload['binding'] or hit.damage != payload['damage']
            or hit.at != payload['at_ms'] / 1000 or hit.skill_id != source.skill
            or hit.source_actor != source.actor or hit.ordinary_skill != 0 or hit.before != ''
            or hit.position != tuple(payload['target']['position'])
            or hit.interval != team.rules['lightning_interval_ms'] / 1000):
        raise ValueError('共享藏之缚来袭身份被改写')
    batch = team.state['batch']
    if batch is None or batch['seal'] != payload['batch'] or batch['index'] != payload['index']:
        raise ValueError('共享藏之缚批次已变化')


def stage_hit(hit, draft, control):
    validate_hit(hit)
    runtime = hit.controller.r
    if hit.receipt in runtime.context['casts']:
        raise ValueError('共享藏之缚来袭重复提交')
    payload = hit.shared_source.attack['leizang']
    state = draft.travel['instance'].get('leizang')
    if state is None or state['token'] != payload['token']:
        state = local_state(runtime, payload['token'], hit.at)
    state = copy.deepcopy(state)
    state.update(round=payload['round'], serial=max(state['serial'] + 1, payload['round']),
                 next_bind_ms=payload['at_ms'] + resources()['rules']['repeat_bind_ms'])
    bound = control is not None if hit.binding else runtime.mall.actor in state['targets']
    state['targets'] = [runtime.mall.actor] if bound and draft.powers[0][0] > 0 else []
    state['next_hit_ms'] = payload['at_ms'] + resources()['rules']['lightning_interval_ms'] if state['targets'] else 0
    draft.travel['instance']['leizang'] = state


class Team:
    def __init__(self, owner):
        self.owner = owner
        self.encounter = owner.encounter
        self.registry = owner.manager.registry
        self.spec = resources()['encounters'][str(self.encounter.map_id)]
        self.rules = resources()['rules']
        self.token = owner.runtime.document_mechanics.token
        self.state = dict(owner=owner.lease.actor, owner_lease=owner.lease.token,
                          generation=self.encounter.generation,
                          round=0, serial=0, next_bind_ms=0, next_hit_ms=0,
                          bound=[], batch=None, done=False)
        self.proposal = None
        self.rescues = {}
        self.active_rescue = None
        saved = owner.runtime.context.get('leizang')
        if saved is not None:
            self.state.update(round=saved['round'], serial=saved['serial'],
                              next_bind_ms=saved['next_bind_ms'], next_hit_ms=saved['next_hit_ms'],
                              done=saved['phase_done'])
            if 'shared' in saved:
                self.state.update(round=max(saved['round'], saved['shared']['round']),
                                  serial=max(saved['serial'], saved['shared']['serial']))
            if saved['targets']:
                self.state['bound'] = [dict(lease=owner.lease.token, actor=owner.lease.actor,
                    scene=owner.scene, position=list(owner.snapshot['position']),
                    maximum=owner.snapshot['hp'][1])]
        bind(owner)

    def _install(self):
        saved = self.owner.runtime.context.get('leizang')
        if (saved is not None and 'shared' in saved
                and saved['shared']['owner_lease'] == self.owner.lease.token
                and saved['shared']['generation'] == self.state['generation']):
            with self.registry.lock:
                self.state = copy.deepcopy(saved['shared'])
        elif self.owner.runtime.context['phase'] != 'active':
            with self.registry.lock:
                self.state = dict(self.state, done=True, bound=[], next_hit_ms=0)

    def _eligible(self, member, now):
        room = self.registry.rooms.get(self.encounter.team_id)
        peer = self.registry.peers.get(member.lease.token)
        value = member.snapshot
        npc = self.encounter.npc
        if (room is None or member.lease not in room.members or member.closed or not member.ready
                or peer is None or peer.lease is not member.lease or peer.connection.fileno() < 0
                or not peer.ready or peer.scene != member.scene
                or (peer.member['map_id'], peer.member.get('instance', 0)) != (self.encounter.map_id, self.encounter.instance)
                or member.delivered != self.encounter.generation or not value
                or value['scene'] != member.scene or value['hp'][0] <= 0
                or not 0 <= now - value['at'] <= FRESH_SECONDS
                or now < value['untargetable_to_others_until']
                or npc is None or value['position'][3] != npc['physical'][3]):
            return False
        leash = max(3000, int(npc['row']['original_definition']['attributes'].get('nChaseRange', 8000)))
        return math.dist(value['position'][:3], npc.get('leash_center', npc['spawn_physical'])[:3]) <= leash

    def _targets(self, binding, now):
        with self.registry.lock:
            self.owner._own()
            bound = {row['lease'] for row in self.state['bound']}
            members = sorted(self.encounter.members.values(), key=lambda member: member.lease.actor)
            return [dict(lease=member.lease.token, actor=member.lease.actor, scene=member.scene,
                         position=list(member.snapshot['position']), maximum=member.snapshot['hp'][1])
                    for member in members if (binding or member.lease.token in bound)
                    and self._eligible(member, now)][:self.spec['target_count']]

    def _save(self, state, event):
        runtime = self.owner.runtime
        service = bind(self.owner)
        if self.proposal is None:
            if not service.acquire_mechanic(event, self.owner.lease.token):
                return False
            before = runtime.store.state
            draft = copy.deepcopy(before)
            local = draft.travel['instance'].setdefault('leizang', local_state(runtime, self.token, runtime.clock()))
            local['shared'] = copy.deepcopy(state)
            runtime.document_mechanics.stage_boundary(draft)
            self.proposal = dict(before=before, draft=draft, hash=store_signature(draft), event=event)
        proposal = self.proposal
        if proposal.get('committed_fault'):
            raise RuntimeError('共享藏之缚owner Store已提交后失败，禁止重放')
        if runtime.store.state is not proposal['before'] or store_signature(proposal['draft']) != proposal['hash']:
            raise ValueError('共享藏之缚owner提案提交前改变')
        try:
            runtime._commit(proposal['draft'])
        except Exception:
            if runtime.store.state is not proposal['before']:
                proposal['committed_fault'] = True
            raise
        self._install()
        service.finish_mechanic(proposal['event'])
        self.proposal = None
        return True

    def _owner_poll(self):
        runtime = self.owner.runtime
        if self.proposal is not None:
            self._save(None, self.proposal['event'])
            return
        self._install()
        with self.registry.lock:
            active = self.encounter.combat_active
        if active is not None:
            request = self.active_rescue
            if request is not None and request['status'] == 'fault':
                raise RuntimeError(request['reason'])
            if request is not None and request['status'] == 'queued' and not request['committing']:
                with self.registry.lock:
                    try:
                        self._rescue_members(request)
                    except ValueError as error:
                        request.update(status='rejected', reason=str(error))
                        request['history'].append('rejected')
            if self.active_rescue is not None and self.active_rescue['status'] == 'committed':
                self._finish_rescue(self.active_rescue)
            elif self.active_rescue is not None and self.active_rescue['status'] == 'rejected':
                bind(self.owner).finish_mechanic(self.active_rescue['event'])
                self.active_rescue = None
            return
        npc = runtime.boss
        if self.encounter.closed or npc is None or npc['hp'][0] <= 0:
            return
        if npc['hp'][0] * 100 <= npc['hp'][1] * self.spec['p1_end_percent']:
            if not self.state['done']:
                self._save(dict(self.state, done=True, bound=[], next_hit_ms=0), 'leizang-end:' + self.token)
            return
        if self.state['done'] or not npc['aggro']:
            return
        if self.active_rescue is not None:
            return
        for request in tuple(self.rescues.values()):
            if request['status'] == 'queued':
                self._grant_rescue(request)
                return
        batch = self.state['batch']
        if batch is not None and batch['index'] < len(batch['targets']):
            self._begin_hit(batch)
            return
        with self.registry.lock:
            retained = [row for row in self.state['bound']
                        if (target := self.encounter.members.get(row['lease'])) is not None
                        and not target.closed and target.scene == row['scene']
                        and (target.snapshot is None or target.snapshot['hp'][0] > 0)]
        if retained != self.state['bound']:
            self._save(dict(self.state, bound=retained, next_hit_ms=self.state['next_hit_ms'] if retained else 0),
                       f'leizang-retire:{self.token}:{self.state["serial"]}')
            return
        now = runtime.clock()
        if not self.state['next_bind_ms']:
            self._save(dict(self.state, next_bind_ms=round(now * 1000) + self.rules['first_bind_ms']),
                       'leizang-start:' + self.token)
            return
        binding = not self.state['bound']
        due = self.state['next_bind_ms'] if binding else self.state['next_hit_ms']
        if round(now * 1000) < due:
            return
        targets = self._targets(binding, now)
        if not targets:
            return
        batch = dict(serial=self.state['serial'], round=self.state['round'] + int(binding),
                     at_ms=round(now * 1000), binding=binding, targets=targets)
        batch['seal'] = fingerprint(batch)
        batch['index'] = 0
        state = copy.deepcopy(self.state)
        state.update(batch=batch, serial=state['serial'] + 1, round=batch['round'],
                     next_hit_ms=batch['at_ms'] + self.rules['lightning_interval_ms'])
        if binding:
            state['bound'] = []
            state['next_bind_ms'] = batch['at_ms'] + self.rules['repeat_bind_ms']
        if self._save(state, f'leizang-round:{self.token}:{batch["serial"]}'):
            runtime.emit('leizang_shared_sealed', token=self.token, round=batch['round'],
                         serial=batch['serial'], actors=[row['actor'] for row in targets], seal=batch['seal'])

    def _begin_hit(self, batch):
        from native_longshou_party_incoming import Pending, seal_attack
        runtime = self.owner.runtime
        target_row = batch['targets'][batch['index']]
        event = f'lz:{self.token}:{batch["serial"]}:{batch["index"]}'
        with self.registry.lock:
            target = self.encounter.members.get(target_row['lease'])
            valid = (target is not None and not target.closed and target.ready
                     and target.scene == target_row['scene']
                     and (target.snapshot is None or target.snapshot['hp'][0] > 0)
                     and (batch['binding'] or target_row['lease'] in {row['lease'] for row in self.state['bound']}))
        if not valid:
            state = copy.deepcopy(self.state)
            state['batch']['index'] += 1
            state['bound'] = [row for row in state['bound'] if row['lease'] != target_row['lease']]
            self._save(state, event + ':cancel')
            return
        with self.registry.lock:
            if not self._eligible(target, runtime.clock()):
                return
        service = bind(self.owner)
        if not service.acquire_incoming(event, target.lease.token):
            return
        from native_dungeon_units import position as npc_position
        active = self.encounter.combat_active
        caster = replace(runtime._npc(), position=npc_position(active['npc'], active['npc_at'])[0])
        with self.registry.lock:
            active = self.encounter.combat_active
            npc = copy.deepcopy(active['npc'])
            payload = dict(token=self.token, round=batch['round'], serial=batch['serial'],
                           at_ms=batch['at_ms'], binding=batch['binding'], target=copy.deepcopy(target_row),
                           batch=batch['seal'], index=batch['index'],
                           damage=max(1, math.ceil(target_row['maximum'] * self.rules['damage_percent'] / 100)))
            attack = dict(event=event, owner=self.owner.lease.token, target=target.lease.token,
                          target_scene=target.scene, npc=npc, npc_identity=active['npc_identity'],
                          generation=active['generation'], skill=self.spec['feedback_skill'],
                          flow=(runtime.flow + 1) & 65535, phase=0, job=None, offset=0, skill_count=1,
                          data={}, npc_combat=asdict(caster), rng_before=runtime.rng.getstate(),
                          status='pending', target_committed=False, before_flow=runtime.flow,
                          aim=tuple(target_row['position']), provider=False, leizang=payload)
            attack['seal'] = seal_attack(attack)
            self.owner.incoming = Pending(attack, self.owner)
            if target is not self.owner:
                target.incoming = Pending(attack, target)
        runtime.emit('leizang_shared_queued', receipt=event, actor=target.lease.actor,
                     round=batch['round'], serial=batch['serial'])

    def poll(self, member):
        if member.is_owner:
            self._owner_poll()
        packets = []
        request = self.active_rescue
        if request is not None and request['target'] == member.lease.token and request['status'] == 'queued':
            packets.extend(self._receive_rescue(member, request))
        for request in tuple(self.rescues.values()):
            if request['source'] == member.lease.token:
                for status in request['history'][request['delivered']:]:
                    self._portal_result(member, request, status)
                    request['delivered'] += 1
                    if status == 'executed':
                        packets.extend(member.runtime._notice('藏之缚救援已完成。'))
        runtime = member.runtime
        saved = runtime.context.get('leizang') if runtime.context else None
        if not member.blocked and saved and (saved['token'] != self.token or saved['targets'] and
                      (self.state['done'] or runtime.store.state.powers[0][0] <= 0)):
            draft = copy.deepcopy(runtime.store.state)
            if saved['token'] != self.token:
                draft.travel['instance'].pop('leizang')
            else:
                draft.travel['instance']['leizang'].update(targets=[], next_hit_ms=0, phase_done=self.state['done'])
            runtime._commit(draft)
        return packets

    def _rescue_members(self, request):
        if rescue_signature(request) != request['seal']:
            raise ValueError('藏之缚救援请求被改写')
        if (request['token'] != self.token or request['round'] != self.state['round']
                or request['generation'] != self.encounter.generation or self.state['done']):
            raise ValueError('藏之缚救援旧轮次')
        source = self.encounter.members.get(request['source'])
        target = self.encounter.members.get(request['target'])
        now = self.registry.clock()
        if source is None or target is None or source is target:
            raise ValueError('藏之缚不能自救或救援无效成员')
        if not self._eligible(source, now) or not self._eligible(target, now):
            raise ValueError('藏之缚救援者或目标已经死亡、离场或缺少当前位置')
        if source.snapshot['leizang_paralyzed']:
            raise ValueError('藏之缚麻痹者不能救援')
        if target.lease.token not in {row['lease'] for row in self.state['bound']}:
            raise ValueError('藏之缚目标已解除或不属于本轮')
        a, b = source.snapshot['position'], target.snapshot['position']
        if a[3] != b[3] or math.dist(a[:3], b[:3]) > self.rules['rescue_distance']:
            raise ValueError('藏之缚救援需要同层且距离不超过300')
        return source, target

    def enqueue(self, member, command):
        cid = command['command_id']
        key = (member.lease.token, cid)
        with self.registry.lock:
            member._own()
            if key in self.rescues:
                if self.rescues[key]['command'] != command:
                    raise ValueError('藏之缚救援command_id被复用')
                return
            operation = command['operation']
            if not operation.startswith('rescue:'):
                raise ValueError('无效藏之缚救援操作')
            actor = int(operation.removeprefix('rescue:'))
            target = next((m for m in self.encounter.members.values() if m.lease.actor == actor), None)
            if target is None:
                raise ValueError('藏之缚救援目标未准入')
            request = dict(command=copy.deepcopy(command), token=command['mechanic_token'],
                           round=command['mechanic_round'], generation=self.encounter.generation,
                           source=member.lease.token, target=target.lease.token,
                           event='lz-rescue:' + member.lease.token + ':' + cid, status='queued', delivered=1, committing=False,
                           history=['queued'], prepared=None)
            request['seal'] = rescue_signature(request)
            self._rescue_members(request)
            self.rescues[key] = request
        member.runtime.emit('leizang_rescue_receipt', command_id=cid, status='queued', actor=member.lease.actor)

    def _grant_rescue(self, request):
        with self.registry.lock:
            try:
                self._rescue_members(request)
            except ValueError as error:
                request.update(status='rejected', reason=str(error))
                request['history'].append('rejected')
                return
            if not bind(self.owner).acquire_mechanic(request['event'], request['target']):
                return
            self.active_rescue = request

    def _receive_rescue(self, member, request):
        runtime = member.runtime
        with self.registry.lock:
            try:
                self._rescue_members(request)
            except ValueError as error:
                request.update(status='rejected', reason=str(error))
                request['history'].append('rejected')
                return []
        before = runtime.store.state
        if request['prepared'] is None:
            state = runtime.context['leizang']
            if state['token'] != self.token or state['round'] != request['round'] or state['targets'] != [member.lease.actor]:
                raise ValueError('藏之缚受救者原Store轮次不符')
            draft = copy.deepcopy(before)
            draft.travel['instance']['leizang'].update(targets=[], next_hit_ms=0)
            draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [request['event']])[-256:]
            runtime.document_mechanics.stage_boundary(draft)
            request['prepared'] = dict(before=before, draft=draft, hash=store_signature(draft))
        proposal = request['prepared']
        if before is not proposal['before'] or store_signature(proposal['draft']) != proposal['hash']:
            raise ValueError('藏之缚救援原Store提案被改写')
        with self.registry.lock:
            self._rescue_members(request)
            if request['status'] != 'queued':
                raise ValueError('藏之缚救援预约已退休')
            request['committing'] = True
        try:
            runtime._commit(proposal['draft'])
        except Exception:
            with self.registry.lock:
                request['committing'] = False
                if runtime.store.state is not before:
                    request.update(status='fault', reason='目标Store提交后失败，禁止重放')
                    request['history'].append('fault')
            raise
        with self.registry.lock:
            request['committing'] = False
            request['status'] = 'committed'
            request['history'].append('committed')
        runtime.emit('leizang_rescue_receipt', command_id=request['command']['command_id'],
                     status='committed', actor=member.lease.actor)
        return runtime._notice('队友已解除藏之缚麻痹。')

    def _finish_rescue(self, request):
        runtime = self.owner.runtime
        state = copy.deepcopy(self.state)
        state['bound'] = [row for row in state['bound'] if row['lease'] != request['target']]
        if not state['bound']:
            state['next_hit_ms'] = 0
        if 'owner_proposal' not in request:
            draft = copy.deepcopy(runtime.store.state)
            draft.travel['instance']['leizang']['shared'] = state
            runtime.document_mechanics.stage_boundary(draft)
            request['owner_proposal'] = dict(before=runtime.store.state, draft=draft, hash=store_signature(draft))
        proposal = request['owner_proposal']
        if runtime.store.state is not proposal['before'] or store_signature(proposal['draft']) != proposal['hash']:
            raise ValueError('藏之缚救援owner完成提案被改写')
        try:
            runtime._commit(proposal['draft'])
        except Exception:
            if runtime.store.state is not proposal['before']:
                request.update(status='fault', reason='owner Store提交后失败，禁止重放')
                request['history'].append('fault')
            raise
        self._install()
        bind(self.owner).finish_mechanic(request['event'])
        with self.registry.lock:
            request['status'] = 'executed'
            request['history'].append('executed')
            self.active_rescue = None

    def _portal_result(self, member, request, status):
        portal = member.runtime.c.portal
        cid = request['command']['command_id']
        with portal.lock:
            portal.seen[cid] = status
            portal.last_result = dict(command_id=cid, status=status,
                                      message=request.get('reason', '藏之缚救援' + status))
        member.runtime.emit('leizang_rescue_portal', command_id=cid, status=status)

    def retire(self, reason, member=None):
        # Registry锁内只撤销未写入请求。已经开始的本人Store保留其真实完成状态。
        for request in self.rescues.values():
            if member is not None and member.lease.token not in (request['source'], request['target']):
                continue
            if request['status'] == 'queued' and not request['committing']:
                request.update(status='rejected', reason=reason)
                request['history'].append('rejected')
        if member is None:
            self.state = dict(self.state, done=True)

    def snapshot(self, member):
        with self.registry.lock:
            targets = [row['actor'] for row in self.state['bound']]
            operations = []
            for row in self.state['bound']:
                command = dict(command_id='view', operation='rescue:' + str(row['actor']),
                               mechanic_token=self.token, mechanic_round=self.state['round'])
                request = dict(command=command, token=self.token, event='view',
                               round=self.state['round'], generation=self.encounter.generation,
                               source=member.lease.token, target=row['lease'])
                request['seal'] = rescue_signature(request)
                try:
                    self._rescue_members(request)
                    enabled = True
                except ValueError:
                    enabled = False
                operations.append(dict(id=command['operation'], label='救援 ' + str(row['actor']), enabled=enabled))
            return dict(kind='leizang', title='雾隐雷藏·藏之缚', token=self.token,
                        round=self.state['round'], targets=targets, requested_target_count=self.spec['target_count'],
                        available_players=sum(self._eligible(m, self.registry.clock()) for m in self.encounter.members.values()),
                        text='队友近身300救援，麻痹者持续受雷击。', operations=operations, entities=[],
                        multiplayer_ready=True, original_f_verified=False)


def finish_attack(pending):
    """原受方回执到达后，唯一NPC owner同Store提交反击和本轮推进。"""
    from native_dungeon_units import stage_hits, install_hits
    from native_longshou_party_combat import apply_npc_patch, control_feedback_at
    member = pending.member
    runtime = member.runtime
    team = member.encounter.leizang
    attack = pending.attack
    result = attack.get('result')
    if (id(runtime.boss) != attack['npc_identity'] or runtime.flow != attack['before_flow']
            or member.encounter.generation != attack['generation']):
        raise ValueError('共享藏之缚原owner或flow改变')
    payload = attack['leizang']
    if payload.get('p3'):
        from native_leizang_stacks_shared import current, validate_batch
        validate_batch(current(member), payload)
    elif payload.get('p2'):
        from native_leizang_seals_shared import current, validate_batch
        validate_batch(current(member), payload)
    else:
        batch = team.state['batch']
        if batch is None or batch['seal'] != payload['batch'] or batch['index'] != payload['index']:
            raise ValueError('共享藏之缚完成回执批次不符')
    if 'owner_proposal' not in attack:
        if not payload.get('p2') and not payload.get('p3'):
            state = copy.deepcopy(team.state)
            state['batch']['index'] += 1
            if result is not None or payload['binding']:
                state['bound'] = [row for row in state['bound'] if row['lease'] != attack['target']]
            if result is not None and result['leizang_bound']:
                state['bound'].append(copy.deepcopy(payload['target']))
        rng = random.Random()
        rng.setstate(result['npc_rng_after'] if result is not None else attack['rng_before'])
        draft = copy.deepcopy(runtime.store.state)
        quotes = () if result is None else result['quotes']
        if quotes:
            stage_hits(runtime, draft, quotes, rng, impact_receipt=attack['event'] + ':counter')
        if payload.get('p3'):
            from native_leizang_stacks_shared import finish_state
            finish_state(member, payload, draft)
        elif payload.get('p2'):
            from native_leizang_seals_shared import finish_state
            finish_state(member, payload, draft)
        else:
            draft.travel['instance']['leizang']['shared'] = state
        after = copy.deepcopy(runtime.boss)
        packets = []
        visuals = ()
        cancel_walk = False
        if result is not None:
            for actor, node in result['patches']:
                if actor != after['actor']:
                    raise ValueError('共享藏之缚反击补丁首领不符')
                after, stop = apply_npc_patch(after, attack['npc'], node, runtime.clock())
                if stop is not None:
                    cancel_walk = True
                    packets.extend((stop, *control_feedback_at(result['control_feedback'], node, runtime.clock())))
                    if result['counter_visuals'] and runtime.clock() < node['career_shared_control']['suppression'][1]:
                        visuals = result['counter_visuals']
            after.update(owned_facing_radians=result['direction'], owned_facing_verified=True,
                         owned_facing_origin='shared Leizang actual receiver')
        runtime.document_mechanics.stage_boundary(draft)
        attack['owner_proposal'] = dict(before=runtime.store.state, draft=draft, hash=store_signature(draft),
                                        rng=rng.getstate(), npc=after, packets=packets, quotes=quotes,
                                        visuals=visuals, cancel_walk=cancel_walk)
    proposal = attack['owner_proposal']
    if runtime.store.state is not proposal['before'] or store_signature(proposal['draft']) != proposal['hash']:
        raise ValueError('共享藏之缚完成提案被改写')
    try:
        runtime._commit(proposal['draft'])
    except Exception:
        if runtime.store.state is not proposal['before']:
            attack['counter_committed'] = True
        raise
    attack['counter_committed'] = True
    packets = list(proposal['packets'])
    if proposal['quotes']:
        packets.extend(install_hits(runtime, proposal['quotes']))
    after = proposal['npc']
    after['hp'] = tuple(runtime.context['hp'][str(after['actor'])])
    runtime.boss.clear()
    runtime.boss.update(after)
    runtime.flow = attack['flow']
    runtime.rng.setstate(proposal['rng'])
    if proposal['cancel_walk']:
        runtime._cancel_walk_query()
    team._install()
    if result is not None:
        if proposal['quotes']:
            bind(member).committed_counter_threat(attack)
        with member.manager.registry.lock:
            for other in member.encounter.members.values():
                if not other.closed and other.ready and other.lease.token != attack['target']:
                    other._queue(result['packets'])
            if proposal['visuals']:
                for other in member.encounter.members.values():
                    if not other.closed and other.ready:
                        other._queue(proposal['visuals'])
    from native_longshou_party import Frame
    packets = [packet for packet in member.broadcast(packets) if type(packet) is not Frame]
    bind(member).finish_incoming(attack['event'])
    attack['status'] = 'complete'
    runtime.emit('leizang_shared_executed', receipt=attack['event'], actor=payload['target']['actor'],
                 round=payload['round'], serial=payload['serial'])
    return packets
