"""雷藏P3叠印调度，逐式复用Seals载体与原职业防护。"""
from collections import deque
import copy
import math

from native_career_action_read import now as action_now
from native_leizang_seals import FORMS, SCHOOLS, SealHit, damage_for, store_signature
import native_leizang_stacks_state as state_owner


class Stacks:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r
        self.pending = None
        self.proposal = None
        self.commands = deque()
        self.shared_command = None
        self.read = None
        self.read_signature = None
        self.read_clock = None

    @property
    def boss(self):
        member = self.r.shared_npc
        return self.m.boss if member is None or member.is_owner else member.encounter.npc

    @property
    def token(self):
        return self.m.token + ':p3'

    @property
    def saved(self):
        return (self.r.context.get('leizang') or {}).get('stacks')

    @property
    def choice(self):
        return (self.r.context.get('leizang') or {}).get('stack_choice')

    def authority(self):
        member = self.r.shared_npc
        if member is None:
            return self
        team = member.encounter.leizang
        return None if team is None else team.owner.runtime.document_mechanics.stacks

    def active(self):
        member = self.r.shared_npc
        if member is None:
            return self.m.active() and state_owner.in_phase(self.m.mid, self.boss['hp'])
        return (not self.m.closed and not self.m.failed and not member.closed
                and not member.encounter.closed and member.ready and self.r.active()
                and self.r.document_mechanics is self.m
                and member.encounter.leizang is not None
                and member.encounter.npc_identity == id(member.encounter.leizang.owner.runtime.boss)
                and (self.r.mall.actor, self.m.mid, self.r.scene, self.r.instance) == self.m.scope
                and state_owner.in_phase(self.m.mid, self.boss['hp']))

    def stage_boundary(self, draft):
        context = draft.travel.get('instance')
        if context is None or context['id'] != self.r.instance:
            return
        member = self.r.shared_npc
        hp = (context['hp'].get(str(self.boss['actor']), self.boss['hp'])
              if member is None or member.is_owner else self.boss['hp'])
        local = context.get('leizang')
        if (context['phase'] != 'active' or not state_owner.in_phase(self.m.mid, hp)
                or member is None and draft.powers[0][0] <= 0):
            if local is not None:
                local.pop('stacks', None)
                local.pop('stack_choice', None)
            return
        if local is None:
            if member is None:
                local = self.m._initial_state(action_now(self.r))
            else:
                from native_leizang_shared import local_state
                team = member.encounter.leizang
                token = self.m.token if team is None else team.token
                local = local_state(self.r, token, action_now(self.r))
            context['leizang'] = local
        local.update(targets=[], next_hit_ms=0, phase_done=True)
        if (member is None or member.is_owner) and 'stacks' not in local:
            local['stacks'] = state_owner.initial(self.m.mid, action_now(self.r))
        if draft.powers[0][0] <= 0:
            local.pop('stack_choice', None)

    def prepare_save(self, state, event, *, notify=False):
        draft = copy.deepcopy(self.r.store.state)
        self.stage_boundary(draft)
        draft.travel['instance']['leizang']['stacks'] = copy.deepcopy(state)
        movement = None
        warning = state['warning']
        previous = self.saved
        if (warning is not None and len(warning['forms']) == 3
                and (previous is None or previous['warning'] is None)):
            movement = self.prepare_center(warning)
        proposal = dict(before=self.r.store.state, draft=draft, movement=movement,
                        event=event, committed=False, notify=notify)
        proposal['signature'] = store_signature((draft, movement, notify))
        return proposal

    def commit_save(self, proposal):
        if proposal['committed']:
            raise RuntimeError('叠印原Store已经提交后安装失败，保留凭据')
        if (self.r.store.state is not proposal['before']
                or store_signature((proposal['draft'], proposal['movement'], proposal['notify'])) != proposal['signature']):
            raise ValueError('叠印原Store或提交草稿已变化')
        movement = proposal['movement']
        if movement is not None and self.boss != movement['before']:
            raise ValueError('叠印中场返回原NPC状态已变化')
        try:
            self.r._commit(proposal['draft'])
        except Exception:
            if self.r.store.state is not proposal['before']:
                proposal['committed'] = True
            raise
        proposal['committed'] = True
        packets = []
        if movement is not None:
            self.boss.update(movement['patch'])
            self.r._cancel_walk_query()
            packets.extend(movement['packets'])
        self.r.emit('leizang_stack_committed', receipt=proposal['event'],
                    state=copy.deepcopy(self.saved))
        return packets

    def save(self, state, event, *, notify=False):
        member = self.r.shared_npc
        if self.proposal is None:
            if member is not None:
                from native_longshou_party_combat import bind
                if not bind(member).acquire_mechanic(event, member.lease.token):
                    return []
            self.proposal = self.prepare_save(state, event, notify=notify)
        proposal = self.proposal
        packets = self.commit_save(proposal)
        if member is not None:
            from native_longshou_party_combat import bind
            bind(member).finish_mechanic(proposal['event'])
        self.proposal = None
        if proposal['notify']:
            notices = self.r._notice(self.snapshot()['text'])
            if member is not None:
                with member.manager.registry.lock:
                    for target in member.encounter.members.values():
                        if target is not member and target.ready and not target.closed:
                            target._queue(notices)
            packets.extend(notices)
        return packets

    def prepare_center(self, warning):
        from native_dungeon_packets import build_npc_move, build_npc_walk_speed
        from native_dungeon_units import position
        now = warning['at_ms'] / 1000
        physical, wire = position(self.boss, now)
        end, end_wire = self.boss['spawn_physical'], self.boss['spawn_wire']
        if physical[3] != end[3]:
            raise ValueError('三层结印回中场需要原首领同层路径')
        patch = dict(physical=tuple(physical), wire=tuple(wire), step=None)
        packets = []
        if tuple(wire) != tuple(end_wire):
            seconds = (warning['impact_ms'] - warning['at_ms']) / 1000
            distance = math.hypot(end[0] - physical[0], end[1] - physical[1])
            speed = max(1, math.ceil(distance / seconds))
            direction = math.atan2(end[1] - physical[1], end[0] - physical[0])
            packets = [build_npc_walk_speed(self.boss['actor'], speed),
                       build_npc_move(self.boss['actor'], wire, end_wire, direction, speed=speed)]
            patch.update(walk_speed=speed, owned_facing_radians=direction, owned_facing_verified=True,
                         owned_facing_origin='LOCAL P3 return through original NPC ground Move',
                         step=dict(start=tuple(physical), end=tuple(end), wire_start=tuple(wire),
                                   wire_end=tuple(end_wire), begin=now,
                                   end_at=warning['impact_ms'] / 1000, leizang_stack=warning['round']))
        else:
            patch.update(physical=tuple(end), wire=tuple(end_wire))
        return dict(before=copy.deepcopy(self.boss), patch=patch, packets=packets, round=warning['round'])

    def maintain_center(self):
        from native_dungeon_packets import build_npc_stop
        from native_dungeon_units import position
        step = self.boss['step']
        if step is None or 'leizang_stack' not in step:
            return []
        now = action_now(self.r)
        self.boss['physical'], self.boss['wire'] = position(self.boss, now)
        if now < step['end_at']:
            return []
        self.boss['step'] = None
        return [build_npc_stop(self.boss['actor'], self.boss['wire'], self.boss['owned_facing_radians'])]

    def holds_npc(self):
        state = self.saved
        return bool(self.active() and (self.proposal is not None
                    or state is not None and (state['warning'] is not None or state['release'] is not None)))

    def cleanup(self):
        self.pending = None
        self.proposal = None
        self.read = None
        self.read_signature = None
        self.read_clock = None
        while self.commands:
            request = self.commands.popleft()
            if self.r.shared_npc is None:
                self.portal_result(request, 'rejected', '已离开本轮叠印')
            else:
                target = self.r.shared_npc.encounter.members.get(request['lease'])
                if target is not None and not target.closed:
                    target.runtime.document_mechanics.stacks.portal_result(request, 'rejected', '已离开本轮叠印')
        if self.r.shared_npc is not None and not self.r.shared_npc.is_owner:
            return []
        step = self.boss['step']
        if step is not None and 'leizang_stack' in step:
            from native_dungeon_units import position
            from native_dungeon_packets import build_npc_stop
            self.boss['physical'], self.boss['wire'] = position(self.boss, action_now(self.r))
            self.boss['step'] = None
            return [build_npc_stop(self.boss['actor'], self.boss['wire'], self.boss['owned_facing_radians'])]
        return []

    def selection(self, state):
        choice = self.choice
        return choice['school'] if choice is not None and choice['token'] == self.authority().token and choice['round'] == state['round'] else None

    def choose(self, command, state):
        authority = self.authority()
        warning = None if state is None else state['warning']
        if (not self.active() or self.r.store.state.powers[0][0] <= 0 or warning is None
                or state['release'] is not None or round(action_now(self.r) * 1000) >= warning['impact_ms']
                or command['mechanic_token'] != authority.token or command['mechanic_round'] != state['round']):
            raise ValueError('叠印卷轴不属于本轮原预警')
        school = command['operation'].removeprefix('stack_form:')
        if command['operation'] != 'stack_form:' + school or school not in SCHOOLS:
            raise ValueError('无效叠印卷轴')
        if self.selection(state) is not None:
            raise ValueError('本轮叠印已经使用卷轴')
        draft = copy.deepcopy(self.r.store.state)
        self.stage_boundary(draft)
        draft.travel['instance']['leizang']['stack_choice'] = dict(token=authority.token,
                                                                 round=state['round'], school=school)
        return dict(before=self.r.store.state, draft=draft, movement=None,
                    event=command['command_id'], signature=store_signature((draft, None, False)),
                    committed=False, notify=False)

    def portal_result(self, request, status, message):
        portal = self.r.c.portal
        cid = request['command']['command_id']
        with portal.lock:
            portal.seen[cid] = status
            portal.last_result = dict(command_id=cid, status=status, message=message)

    def enqueue(self, command):
        if self.r.shared_npc is not None:
            from native_leizang_stacks_shared import enqueue
            return enqueue(self.r.shared_npc, command)
        self.commands.append(dict(command=copy.deepcopy(command), proposal=None))

    def validate_hit(self, hit):
        if hit.shared_source is not None:
            from native_leizang_stacks_shared import validate_hit
            return validate_hit(hit)
        saved = self.saved
        if (self.m.stacks is not self or not self.active() or self.pending is not hit
                or saved is None or saved['release'] is None
                or hit.before != state_owner.fingerprint(saved)):
            raise ValueError('叠印个人原提案身份已变化')
        row = saved['release']['hits'][saved['index']]
        if (hit.serial != row['serial'] or hit.actors != (self.r.mall.actor,)
                or hit.position != tuple(row['position']) or hit.damage != row['damage']
                or hit.form != row['form'] or hit.selection != row['selection']
                or hit.at != saved['release']['at_ms'] / 1000 or hit.skill_id != self.m.spec['feedback_skill']
                or hit.source_actor != self.boss['actor'] or hit.ordinary_skill or hit.interval != 1.):
            raise ValueError('叠印个人逐式内容被改写')

    def stage_hit(self, hit, draft, control):
        if hit.shared_source is not None:
            # 共享游标由唯一NPC owner在收到本受方原回执后推进。
            return
        draft.travel['instance']['leizang']['stacks'] = state_owner.consume(self.saved)

    def hit_committed(self, hit):
        self.pending = None
        self.r.emit('leizang_stack_hit', receipt=hit.receipt, form=hit.form,
                    serial=hit.serial, logical_at=hit.at, hp=list(self.r.store.state.powers[0]))

    def poll(self):
        if self.r.shared_npc is not None:
            from native_leizang_stacks_shared import poll
            return poll(self.r.shared_npc)
        if not self.active():
            return self.cleanup()
        if self.proposal is not None:
            return self.save(None, self.proposal['event'])
        packets = self.maintain_center()
        if packets:
            return packets
        if self.commands:
            request = self.commands[0]
            if request['proposal'] is None:
                try:
                    request['proposal'] = self.choose(request['command'], self.saved)
                except ValueError as error:
                    self.portal_result(request, 'rejected', str(error))
                    self.commands.popleft()
                    return []
            packets = self.commit_save(request['proposal'])
            self.portal_result(request, 'executed', '卷轴已使用，本轮对应抗性已生效')
            self.commands.popleft()
            return packets
        if not self.boss['aggro']:
            return []
        now = action_now(self.r)
        state = self.saved
        if state is None:
            return self.save(state_owner.initial(self.m.mid, now), 'lz-stack-start:' + self.token)
        if state['release'] is not None:
            release = state['release']
            if state['index'] == len(release['hits']):
                return self.save(state_owner.complete(state), f'lz-stack-complete:{self.token}:{state["round"]}')
            row = release['hits'][state['index']]
            if self.pending is None:
                self.pending = SealHit(self, row['serial'], (self.r.mall.actor,), tuple(row['position']), row['damage'],
                    skill_id=self.m.spec['feedback_skill'], source_actor=self.boss['actor'],
                    at=release['at_ms'] / 1000, form=row['form'], selection=row['selection'],
                    before=state_owner.fingerprint(state))
            return self.r._attack(self.pending.position, environment=self.pending)
        warning = state['warning']
        if warning is not None:
            if round(now * 1000) < warning['impact_ms']:
                return []
            sample = self.r._sample()
            if sample is None or sample[0][3] != self.boss['physical'][3]:
                return []
            target = dict(lease='solo', actor=self.r.mall.actor, scene=self.r.scene,
                          position=list(sample[0]), maximum=self.r.store.state.powers[0][1], selection=self.selection(state))
            sealed = state_owner.seal(state, now, [target], damage_for, self.boss['spawn_physical'])
            return self.save(sealed, f'lz-stack-release:{self.token}:{state["round"]}')
        if self.boss.get('battle_sequence') is not None:
            return []
        advanced = state_owner.advance(state, now, self.token, FORMS)
        if advanced is None:
            return []
        updated, kind = advanced
        return self.save(updated, f'lz-stack-{kind}:{self.token}:{updated["round"]}:{len(updated["layers"])}', notify=True)

    def snapshot(self):
        authority = self.authority()
        state = None if authority is None else authority.saved
        now = round(action_now(self.r) * 1000)
        selected = None if state is None else self.selection(state)
        warning = None if state is None else state['warning']
        enabled = bool(self.active() and warning is not None and state['release'] is None
                       and now < warning['impact_ms'] and selected is None and self.r.store.state.powers[0][0] > 0)
        forms = [] if state is None else state['layers']
        text = 'P3叠印 ' + str(len(forms)) + '/3。' + '；'.join(FORMS[name][1] for name in forms)
        if warning is not None:
            text += ' 本次同时释放 ' + '、'.join(FORMS[name][1] for name in warning['forms']) + '。'
            text += f'释放剩余{max(0, warning["impact_ms"] - now) / 1000:.1f}秒。'
        elif state is not None:
            text += f'下次释放最早还有{max(0, state["next_release_ms"] - now) / 1000:.1f}秒。'
        text += ' 卷轴为场次内操作，使用后获得本轮对应抗性。'
        if selected is not None:
            text += ' 已使用卷轴·' + SCHOOLS[selected] + '，本轮对应伤害降低80%（LOCAL）。'
        return dict(kind='leizang', title='雾隐雷藏·叠加结印', token=self.token if authority is None else authority.token,
                    round=0 if state is None else state['round'], targets=[], text=text,
                    operations=[dict(id='stack_form:' + name, label='卷轴·' + label, enabled=enabled)
                                for name, label in SCHOOLS.items()], entities=[],
                    multiplayer_ready=self.r.shared_npc is not None, original_f_verified=False)
