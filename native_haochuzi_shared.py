"""Shared Haochuzi Portal feeding, with each Store committed on its owning thread.

Food, table positions, periods and distances retain the original LOCAL rules.
"""
import copy
import hashlib
import math
import threading

from native_career_action_read import now as action_now
from native_dungeon_haochuzi import resources


def signature(value):
    return hashlib.sha256(repr(value).encode('utf-8')).hexdigest()


def current(runtime):
    if runtime is None:
        return None
    member = runtime.shared_npc
    party = None if member is None else member.encounter.bamen
    return None if party is None else party.haochuzi


def blocked(member):
    team = None if member.encounter.bamen is None else member.encounter.bamen.haochuzi
    request = None if team is None else team.active_request
    return bool(request is not None and member.lease.token in (
        request['source'], team.owner.lease.token))


def preclose(member):
    team = None if member.encounter.bamen is None else member.encounter.bamen.haochuzi
    if team is None:
        return
    while True:
        team.wait_writes(member)
        with team.registry.lock:
            request = team.active_request
            related = request is not None and (member.is_owner or request['source'] == member.lease.token)
            if related and request['status'] in ('target_committing', 'personal_committing'):
                continue
            team.retire(None if member.is_owner else member, 'scene_retired')
            break
    team.poll(member)


class ExitRecovery:
    """Use the original exit Store to seal food consumption for load rollback."""
    def __init__(self, team, member):
        self.team, self.member = team, member

    def prepare(self, draft):
        previous = draft.travel['pending']['previous_instance']
        if previous['id'] != self.team.encounter.instance:
            raise ValueError('共享投食退出原场次不符')
        with self.team.registry.lock:
            for request in self.team.requests.values():
                if (request['source'] == self.member.lease.token
                        and request['status'] in ('target_committed', 'retired_target_committed')):
                    previous['haochuzi'] = copy.deepcopy(request['after_personal'])
                    if request['event'] not in previous['casts']:
                        previous['casts'] = (previous['casts'] + [request['event']])[-256:]
        if 'haochuzi' in previous:
            previous['haochuzi']['carried'] = None

    def scene_packets(self, packets):
        return packets

    def installed(self):
        return []


def stage_boundary(runtime, draft):
    team = current(runtime)
    context = draft.travel.get('instance')
    if team is None or runtime.shared_npc.is_owner or not context or 'haochuzi' not in context:
        return
    if (context['id'] != team.encounter.instance or context['phase'] != 'active'
            or context['haochuzi']['token'] != team.token or runtime.shared_npc.closed):
        context.pop('haochuzi')
    elif draft.powers[0][0] <= 0:
        context['haochuzi']['carried'] = None


class Team:
    def __init__(self, owner, mechanic):
        self.owner, self.mechanic = owner, mechanic
        self.encounter, self.registry = owner.encounter, owner.manager.registry
        self.token = mechanic.token
        self.rules = mechanic.rules
        self.wall_origin = mechanic.wall_origin
        self.requests = {}
        self.active_request = None
        self.reservation = None
        self.saved = None
        self.public = None
        self.exiting = set()

    def wait_writes(self, member):
        while True:
            with self.registry.lock:
                request = self.active_request
                related = request is not None and (member.is_owner or request['source'] == member.lease.token)
                waiting = request['write_finished'] if related and request['status'] in (
                    'target_committing', 'personal_committing') else None
                if related and request['status'] == 'fault':
                    raise RuntimeError('共享投食Store提交后失败，保留结算等待核对')
            if waiting is None:
                return
            if not waiting.wait(30):
                raise RuntimeError('共享投食原Store写盘尚未结束')

    def leave(self, member, travel, target, token, ack):
        # 只在原锁内标记退出边界。原Store和socket仍由本人在线程锁外执行。
        while True:
            self.wait_writes(member)
            with self.registry.lock:
                request = self.active_request
                related = request is not None and (member.is_owner or request['source'] == member.lease.token)
                if related and request['status'] in ('target_committing', 'personal_committing'):
                    continue
                self.exiting.add(member.lease.token)
                break
        try:
            return travel.change_instance(target, None, token, ack, exit_recovery=ExitRecovery(self, member))
        finally:
            with self.registry.lock:
                self.exiting.remove(member.lease.token)

    def may_commit(self, request):
        return (self.active_request is request and request['status'] in ('queued', 'target_prepared', 'target_committed')
            and not request.get('retire_reason')
            and request['source'] not in self.exiting and self.owner.lease.token not in self.exiting)

    def publish(self):
        with self.registry.lock:
            self.saved = copy.deepcopy(self.mechanic.saved)
            self.public = copy.deepcopy(self.mechanic.snapshot())

    def eligible(self, member):
        from native_longshou_party import FRESH_SECONDS
        room = self.registry.rooms.get(self.encounter.team_id)
        if member is None or room is None or member.lease not in room.members or member.closed or not member.ready:
            return False
        peer = self.registry.peers.get(member.lease.token)
        snapshot = member.snapshot
        return bool(peer is not None and peer.lease is member.lease and peer.ready
            and peer.connection.fileno() >= 0 and peer.scene == member.scene
            and (peer.member['map_id'], peer.member.get('instance', 0)) == (
                self.encounter.map_id, self.encounter.instance)
            and snapshot is not None and snapshot['hp'][0] > 0
            and member.delivered == self.encounter.generation
            and 0 <= self.registry.clock() - snapshot['at'] <= FRESH_SECONDS)

    def carried(self, saved):
        if (saved is None or self.saved is None or self.saved['requested'] is None
                or (saved['token'], saved['round']) != (self.token, self.saved['round'])):
            return None
        return saved['carried']

    def validate(self, request):
        if signature(request['identity']) != request['seal']:
            raise ValueError('共享投食封存请求已改变')
        identity = request['identity']
        command = identity['command']
        source = self.encounter.members.get(request['source'])
        if (self.encounter.closed or not self.eligible(self.owner) or not self.eligible(source)
                or self.encounter.boss_id != 2 or self.encounter.npc is None
                or self.encounter.npc['hp'][0] <= 0 or self.encounter.generation != identity['generation']
                or self.mechanic.token != self.token
                or command['mechanic_token'] != self.token
                or command['instance'] != str(self.encounter.instance)
                or command['boss_actor'] != str(self.encounter.npc['actor'])
                or command['boss_id'] != 2):
            raise ValueError('共享投食需要同场存活成员及原郝厨子目标')
        return source

    def enqueue(self, member, command):
        key = (member.lease.token, command['command_id'])
        with self.registry.lock:
            member._own()
            if key in self.requests:
                if self.requests[key]['identity']['command'] != command:
                    raise ValueError('投食command_id已被复用')
                return
            identity = dict(command=copy.deepcopy(command), generation=self.encounter.generation,
                            source=member.lease.token, token=self.token)
            request = dict(identity=identity, seal=signature(identity), source=member.lease.token,
                event='hcz-shared:' + self.token + ':' + member.lease.token + ':' + command['command_id'],
                status='queued', target=None, personal=None, result_delivered=False,
                write_finished=threading.Event())
            self.validate(request)
            self.requests[key] = request
            completed = [key for key, row in self.requests.items() if row['result_delivered']]
            for old in completed[:max(0, len(self.requests) - 256)]:
                del self.requests[old]

    def prepare(self, request):
        source = self.validate(request)
        mechanic = self.mechanic
        if not mechanic.active() or mechanic.pending is not None or mechanic.commands:
            raise ValueError('郝厨子原投食状态尚未结清')
        command = request['identity']['command']
        source_saved = copy.deepcopy(source.snapshot['haochuzi'])
        state = copy.deepcopy(mechanic.saved)
        if state is None:
            raise ValueError('郝厨子尚未索食')
        if command['command_id'] in state['receipts']:
            raise ValueError('投食command_id已用于已提交请求')
        state['carried'] = self.carried(source_saved)
        personal, event = mechanic.command_state(command, state=state,
                                                  position=source.snapshot['position'])
        target = copy.deepcopy(personal)
        if source is not self.owner and target['requested'] is not None:
            target['carried'] = mechanic.saved['carried']
        target['serial'] += 1
        target['receipts'] = (target['receipts'] + [command['command_id']])[-256:]
        personal['serial'] = target['serial']
        personal['receipts'] = (([] if source_saved is None else source_saved['receipts'])
                                + [command['command_id']])[-256:]
        before = mechanic.r.store.state
        draft = copy.deepcopy(before)
        draft.travel['instance']['haochuzi'] = target
        draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [request['event']])[-256:]
        request.update(status='target_prepared', source_saved=source_saved,
            after_personal=personal, event_kind=event,
            target=dict(before=before, draft=draft, signature=signature(draft)))

    def commit(self, member, request, field):
        proposal = request[field]
        runtime = member.runtime
        member._own(live=False)
        if (self.encounter.combat_active is not self.reservation
                or runtime.context is None or runtime.context['id'] != self.encounter.instance
                or runtime.scene != member.scene):
            raise ValueError('共享投食原场次或预约已改变')
        if runtime.store.state is not proposal['before'] or signature(proposal['draft']) != proposal['signature']:
            raise ValueError('共享投食原Store提案已改变')
        try:
            runtime._commit(proposal['draft'])
        except Exception:
            if runtime.store.state is not proposal['before']:
                request['status'] = 'fault'
            raise

    def commit_target(self, request):
        with self.registry.lock:
            if request['status'] != 'target_prepared' or not self.may_commit(request):
                return
            request['status'] = 'target_committing'
            request['write_finished'].clear()
            self.reservation['status'] = 'target_committing'
        try:
            self.commit(self.owner, request, 'target')
        except Exception:
            with self.registry.lock:
                if request['status'] != 'fault':
                    request['status'] = 'target_prepared'
                    self.reservation['status'] = 'mechanic'
                if request.get('retire_reason'):
                    self.retire_request(request, request['retire_reason'])
                request['write_finished'].set()
            raise
        with self.registry.lock:
            try:
                request['status'] = 'personal_committed' if request['source'] == self.owner.lease.token else 'target_committed'
                self.reservation['status'] = 'target_committed'
                self.publish()
                self.owner.publish()
                if request.get('retire_reason'):
                    self.retire_request(request, request['retire_reason'])
            except Exception:
                request['status'] = 'fault'
                raise
            finally:
                request['write_finished'].set()
        self.owner.runtime.emit('haochuzi_shared_target_committed', receipt=request['event'],
                                command_id=request['identity']['command']['command_id'],
                                event_kind=request['event_kind'])

    def commit_personal(self, member, request):
        runtime = member.runtime
        with self.registry.lock:
            if request['status'] != 'target_committed' or not self.may_commit(request):
                return
            if request['personal'] is None:
                before = runtime.store.state
                if runtime.context.get('haochuzi') != request['source_saved']:
                    raise ValueError('共享投食本人携带状态已改变')
                draft = copy.deepcopy(before)
                draft.travel['instance']['haochuzi'] = copy.deepcopy(request['after_personal'])
                draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [request['event']])[-256:]
                stage_boundary(runtime, draft)
                request['personal'] = dict(before=before, draft=draft, signature=signature(draft))
            request['status'] = 'personal_committing'
            request['write_finished'].clear()
        try:
            self.commit(member, request, 'personal')
        except Exception:
            with self.registry.lock:
                if request['status'] != 'fault':
                    request['status'] = 'target_committed'
                if request.get('retire_reason'):
                    self.retire_request(request, request['retire_reason'])
                request['write_finished'].set()
            raise
        with self.registry.lock:
            try:
                request['status'] = 'personal_committed'
                member.publish()
            except Exception:
                request['status'] = 'fault'
                raise
            finally:
                request['write_finished'].set()
        runtime.emit('haochuzi_shared_personal_committed', receipt=request['event'],
                     command_id=request['identity']['command']['command_id'])

    def poll(self, member):
        from native_longshou_party_combat import bind
        packets = []
        with self.registry.lock:
            if member.is_owner and self.active_request is None and not member.closed and not self.exiting:
                for request in self.requests.values():
                    if request['status'] != 'queued':
                        continue
                    try:
                        self.validate(request)
                    except ValueError as error:
                        request.update(status='rejected', reason=str(error))
                        continue
                    if self.mechanic.pending is not None or self.mechanic.commands:
                        break
                    if bind(member).acquire_mechanic(request['event'], request['source']):
                        self.reservation = self.encounter.combat_active
                        self.active_request = request
                    break
            request = self.active_request
        if request is not None:
            if member.is_owner and request['status'] == 'queued':
                try:
                    with self.registry.lock:
                        if self.may_commit(request):
                            self.prepare(request)
                except ValueError as error:
                    request.update(status='rejected', reason=str(error))
            try:
                if member.is_owner and request['status'] == 'target_prepared':
                    self.commit_target(request)
                if member.lease.token == request['source'] and request['status'] == 'target_committed':
                    self.commit_personal(member, request)
            except OSError as error:
                if request['status'] == 'fault':
                    raise
                member.runtime.emit('haochuzi_shared_write_retry', receipt=request['event'],
                                    status=request['status'], error=str(error))
            if request['status'] == 'fault':
                raise RuntimeError('共享投食Store成功后失败，禁止重放')
        with self.registry.lock:
            if member.is_owner and request is not None and request['status'] in (
                    'personal_committed', 'rejected', 'retired_target_committed'):
                if self.encounter.combat_active is self.reservation:
                    bind(member).finish_mechanic(request['event'])
                elif request['status'] != 'rejected' or self.encounter.combat_active is not None:
                    raise ValueError('共享投食完成时原预约已改变')
                if request['status'] == 'personal_committed':
                    request['status'] = 'executed'
                self.encounter.combat_history[(request['source'], request['event'])] = request['status']
                self.active_request = None
                self.reservation = None
            for row in self.requests.values():
                if (row['source'] != member.lease.token or row['result_delivered']
                        or row['status'] not in ('executed', 'rejected', 'retired_target_committed')):
                    continue
                command = row['identity']['command']
                portal = member.runtime.c.portal
                with portal.lock:
                    status = 'rejected' if row['status'] == 'retired_target_committed' else row['status']
                    portal.seen[command['command_id']] = status
                    portal.last_result = dict(command_id=command['command_id'], status=status,
                        message=row.get('reason', '投食已在本人及首领Store提交。'))
                row['result_delivered'] = True
                if row['status'] == 'executed' and not member.closed and member.runtime.context is not None:
                    packets.extend(member.runtime._notice(self.snapshot(member)['text']))
        return packets

    def retire(self, member, reason):
        for request in self.requests.values():
            if member is not None and request['source'] != member.lease.token:
                continue
            self.retire_request(request, reason)

    def retire_request(self, request, reason):
        if request['status'] in ('target_committing', 'personal_committing'):
            request['retire_reason'] = reason
        elif request['status'] in ('queued', 'target_prepared'):
            request.update(status='rejected', reason=reason)
        elif request['status'] == 'target_committed':
            request.update(status='retired_target_committed', reason=reason)

    def snapshot(self, member):
        with self.registry.lock:
            result = copy.deepcopy(self.public)
            saved = copy.deepcopy(self.saved)
            local = member.runtime.context.get('haochuzi') if member.runtime.context else None
            carried = self.carried(local)
            now = round((self.wall_origin + action_now(member.runtime)) * 1000)
            available = (self.eligible(member) and self.eligible(self.owner) and not self.encounter.closed
                and self.encounter.npc is not None and self.encounter.npc['hp'][0] > 0
                and saved is not None and saved['requested'] is not None and now < saved['due_wall_ms']
                and self.active_request is None)
            position = None if member.snapshot is None else member.snapshot['position']
            def near(target, radius):
                return bool(position is not None and position[3] == target[3]
                    and abs(position[2] - target[2]) <= self.rules['vertical_tolerance']
                    and math.dist(position[:2], target[:2]) <= radius)
            tables = {row['food']: row['position'] for row in result['tables']}
            for operation in result['operations']:
                name = operation['id']
                if name.startswith('haochuzi:take:'):
                    food = name.removeprefix('haochuzi:take:')
                    operation['enabled'] = available and carried is None and near(tables[food], self.rules['pickup_radius'])
                else:
                    operation['enabled'] = available and carried is not None and near(
                        self.encounter.npc['physical'], self.rules['feed_radius'])
            names = {row['id']: row['label'] for row in resources()['foods']}
            requested = None if saved is None else saved['requested']
            result['text'] = ('等待索食。' if requested is None else '郝厨子想吃' + names[requested] + '。')
            result['text'] += ' 本人携带' + ('无' if carried is None else names[carried])
            result['text'] += '，饥饿' + str(0 if saved is None else saved['hunger']) + '层。'
            result['text'] += ' 食物、桌位、周期和距离沿原LOCAL规则，经本页取食/投喂。'
            result.update(carried=carried, requested=requested,
                          hunger=0 if saved is None else saved['hunger'],
                          original_f_verified=False, original_visual_verified=False)
            return result

