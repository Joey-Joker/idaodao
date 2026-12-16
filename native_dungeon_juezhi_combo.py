"""绝智P3组合。原零伤/60%/5秒字段与LOCAL排程在独立资料中逐项列明。"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import copy
import json
import math

from native_dungeon_damage import DamageRejected
from native_dungeon_hazard import HazardHit


@lru_cache(maxsize=1)
def rules():
    return json.loads((Path(__file__).parent / 'static/dungeons/juezhi_combo.json').read_bytes())


def current(runtime):
    from native_dungeon_juezhi import JuezhiPuppets
    m = runtime.document_mechanics
    return m.combo if type(m) is JuezhiPuppets else None


@dataclass(frozen=True)
class ComboHit(HazardHit):
    kind: str = 'kun'
    at: float = 0.
    round: int = 0
    token: str = ''
    connected: bool = True
    origin: tuple = ()
    direction: float = 0.

    @property
    def receipt(self):
        return f'juezhi-combo:{self.token}:{self.round}:{self.serial}:{self.kind}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token != self.token or m.state['round'] != self.round
                or m.combo.serial != self.serial or m.expired()
                or self.source is None or self.source['hp'][0] <= 0
                or self.source['actor'] != self.source_actor):
            raise ValueError('绝智组合来袭来源或轮次已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan['hits'][0]['hit'] = self.connected
        plan['notes'] = ['LOCAL组合调度及防御适用；235037原cost生命上限0.6仅执行一次。']
        plan['juezhi_combo'] = dict(kind=self.kind, at=self.at, round=self.round,
            source=self.source_actor, original_skill=rules()['stages'][self.kind]['original_skill'],
            carrier_skill=self.skill_id, source_assignment='LOCAL')
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('绝智组合缺少本人成功Store')


@dataclass(frozen=True)
class Control:
    combo: object
    hit: ComboHit
    until: float

    def feedback(self, packets):
        return packets


class Combo:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r
        self.serial = 0
        self.started = None
        self.next_at = None
        self.kind = 'kun'
        self.cycle_at = None
        self.aim = None
        self.control = None
        self.pending = None
        self.command = None
        self.seen = {}
        self.history = []
        from native_dungeon_juezhi_dash import TianlongDash
        self.dash = TianlongDash(self)
        self.read = self.read_signature = None
        from native_dungeon_juezhi_arrows import Arrows
        self.arrows = Arrows(self)

    def snapshot(self):
        return dict(serial=self.serial, started=self.started, next_at=self.next_at,
            stage=self.kind, cycle_at=self.cycle_at, aim=copy.deepcopy(self.aim),
            control=copy.deepcopy(self.control), pending=self.pending is not None,
            local_rules=True, original_f_verified=False, arrows=self.arrows.snapshot())

    def after_combat(self, transition, now):
        if 1 in self.m.state['down']:
            self.r.c.scene_cleanup.extend(self.dash.cleanup())
        if self.m.state['closed']:
            self.cancel('all_puppets_down')
        elif transition.payload['control'] == 'timeout':
            self.cancel('window_reset')
            self.started = now
            self.next_at = now + rules()['local']['period_seconds']
        elif 4 in self.m.state['joined'] and self.started is None:
            self.started = now
            self.next_at = now + rules()['local']['period_seconds']

        if not self.m.state['closed']:
            self.arrows.after_combat(transition)

    def cancel(self, reason):
        self.r.c.scene_cleanup.extend(self.dash.cleanup())
        self.arrows.cancel(reason)
        if self.command is not None:
            self.complete_command(self.command, 'rejected', reason)
        self.command = self.pending = self.control = self.aim = None
        self.read = self.read_signature = None
        self.started = self.next_at = self.cycle_at = None
        self.kind = 'kun'
        self.serial += 1

    def bound(self):
        control = self.control
        if control is None or not self.m.active() or self.r.clock() >= control['until']:
            return False
        source = self.m.targets().get(control['source'])
        return source is not None and source['hp'][0] > 0 and control['round'] == self.m.state['round']

    def reject_cast(self, skill):
        if self.pending is not None:
            return '绝智组合正在等待本人Store重试'
        if not self.bound():
            return None
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        if skill in ESCAPES or input_owned(self.r.c.active[0].entry_skills, skill):
            return None
        return '组合束缚：等待恢复或使用解控'

    def accepted(self, key, cast):
        if not cast['charged'] or not cast['accepted'] or self.seen.get(key) is cast:
            return []
        self.seen[key] = cast
        while len(self.seen) > 256:
            del self.seen[next(iter(self.seen))]
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        if (self.bound() and cast['created'] >= self.control['at']
                and (key[0] in ESCAPES or input_owned(self.r.c.active[0].entry_skills, key[0]))):
            prior = self.control
            self.control = None
            self.r.emit('juezhi_combo_paid_escape', instance=self.r.instance, skill=key[0],
                flow=key[1], control=prior, policy='LOCAL-paid-existing-escape')
            return self.r._notice('已解除组合束缚。')
        return []

    def prepare_control(self, hit, plan, incoming):
        if hit.kind == 'impact' or not hit.connected or plan['killed']:
            return None
        from native_career_incoming import Controller
        entry = self.r.c.active[0].entry_skills
        state = entry.state
        for stage in incoming.stages:
            modifiers = getattr(stage.transition, 'modifiers', {})
            if modifiers.get('immune_control') or modifiers.get('immune_all'):
                return None
            if type(stage.controller) is Controller:
                state = stage.transition.effects.state
                if any(a['kind'] in ('cancel_incoming_control', 'prevent_control')
                       for a in stage.transition.batch.actions):
                    return None
        for lease in state.get('status', {}).get('career_effect_leases', {}).values():
            if (lease['target'] == entry.actor and tuple(lease['scope']) == self.m.bound_scope
                    and hit.at < lease['until'] and lease.get('modifiers', {}).get('immune_control')):
                return None
        return Control(self, hit, hit.at + rules()['stages'][hit.kind]['duration_seconds'])

    def install_control(self, control):
        hit = control.hit
        if control.combo is not self or hit.receipt not in self.r.context['casts']:
            raise ValueError('绝智组合控制缺少原Store凭据')
        self.control = dict(source=hit.source_actor, at=hit.at, until=control.until,
            round=hit.round, stage=hit.kind, receipt=hit.receipt)
        if self.bound():
            self.r.c.active[0].entry_skills.cancel('juezhi_combo_bind')
        return self.r._notice(rules()['stages'][hit.kind]['name'] + '：可使用解控。')

    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('juezhi_combo_pending')

    def seal(self, draft, finish, *, kind, hit=None, plan=None, incoming=None, control=None):
        if self.pending is not None:
            raise ValueError('绝智组合已有封存提案')
        self.pending = dict(before=self.r.store.state, draft=draft,
            content=copy.deepcopy(vars(draft)), finish=finish, kind=kind,
            hit=hit, plan=copy.deepcopy(plan), incoming=incoming, control=control,
            serial=self.serial, round=self.m.state['round'], token=self.m.token,
            rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()

    def seal_hit(self, hit, draft, plan, incoming, control, finish):
        return self.seal(draft, finish, kind=hit.kind, hit=hit, plan=plan,
                         incoming=incoming, control=control)

    def retry(self):
        pending = self.pending
        if (pending['before'] is not self.r.store.state or pending['serial'] != self.serial
                or pending['round'] != self.m.state['round'] or pending['token'] != self.m.token
                or vars(pending['draft']) != pending['content']):
            raise ValueError('绝智组合封存Store或代次已变化')
        if pending['hit'] is not None:
            pending['hit'].validate()
        rng, flow = self.r.rng.getstate(), self.r.flow
        self.r.rng.setstate(pending['rng'])
        self.r.flow = pending['flow']
        try:
            packets = pending['finish']()
        except Exception:
            if self.r.store.state is pending['before']:
                self.r.rng.setstate(rng)
                self.r.flow = flow
            raise
        if self.r.store.state is not pending['draft']:
            raise ValueError('绝智组合提交未安装原draft')
        # 死亡的原清理已撤销后续阶段，仍保留这一次伤害观测。
        if type(pending['hit']) is ComboHit:
            hit, plan = pending['hit'], pending['plan']
            record = dict(kind=hit.kind, at=hit.at, committed_at=self.r.clock(),
                source=hit.source_actor, position=hit.position, receipt=hit.receipt,
                damage=plan['damage'], incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'],
                connected=hit.connected, controlled=pending['control'] is not None,
                control_until=None if pending['control'] is None else pending['control'].until,
                serial=hit.serial, round=hit.round)
            self.history.append(record)
            self.r.emit('juezhi_combo_committed', instance=self.r.instance, hit_kind=record['kind'], **{k:v for k,v in record.items() if k!='kind'})
            if self.pending is pending:
                if plan['killed']:
                    self.cancel('player_death')
                else:
                    if hit.kind == 'tianlong_cast':
                        self.aim = dict(source=hit.source_actor, origin=hit.origin, direction=hit.direction)
                        self.dash.begin(hit)
                    visual = rules()['stages'][hit.kind]['original_skill']
                    if visual is not None and hit.kind != 'impact':
                        from skill_protocol import build_cast_visual_probe
                        packets.append(build_cast_visual_probe(visual, hit.source_actor, pending['flow'],
                            routine=0x21 if hit.kind == 'tianlong_cast' else 0x101,
                            caster_direction=hit.direction))
                    self.advance(hit.kind, hit.at)
        if self.pending is pending:
            self.serial += 1
            self.pending = None
        return packets

    def advance(self, kind, at):
        spec = rules()['stages'][kind]
        self.kind = spec['next']
        if kind == 'kun':
            self.cycle_at = at
        if kind == 'impact':
            self.r.c.scene_cleanup.extend(self.dash.cleanup())
            self.next_at = max(at, self.cycle_at + rules()['local']['period_seconds'])
            self.control = self.aim = None
        else:
            self.next_at = at + spec['duration_seconds']

    def marker_commit(self, kind, install):
        draft = copy.deepcopy(self.r.store.state)
        marker = f'juezhi-combo:{self.m.token}:{self.m.state["round"]}:{self.serial}:{kind}'
        ctx = draft.travel['instance']
        ctx['casts'] = (ctx['casts'] + [marker])[-256:]

        def finish():
            self.r._commit(draft)
            return install()

        return self.seal(draft, finish, kind=kind)

    def complete_command(self, command, status, message):
        portal = self.r.c.portal
        with portal.lock:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=message)

    def operations(self):
        return [dict(id='juezhi_combo_release', label='解除组合束缚',
                     enabled=self.bound() and self.pending is None and self.command is None)]

    def enqueue(self, command):
        if (command['mechanic_token'] != self.m.token or command['mechanic_round'] != self.m.state['round']
                or command['operation'] != 'juezhi_combo_release' or not self.bound()
                or self.pending is not None or self.command is not None):
            raise ValueError('绝智组合解除指令已失效')
        self.command = copy.deepcopy(command)

    def poll(self):
        if self.command is not None:
            command = self.command
            if not self.bound():
                self.complete_command(command, 'rejected', '束缚已经结束')
                self.command = None
                return []

            def release():
                self.control = None
                self.command = None
                self.complete_command(command, 'executed', '组合束缚已解除')
                return self.r._notice('已解除组合束缚。')

            return self.marker_commit('portal_release', release)
        if self.kind == 'impact' and self.dash.job is not None:
            motion = self.dash.poll()
            if motion is not None:
                return motion
        if self.dash.job is None or not self.dash.job['arrived']:
            arrow_packets = self.arrows.poll()
            if arrow_packets is not None:
                return arrow_packets
        if self.next_at is None or self.r.clock() < self.next_at:
            return None
        sample = self.r._sample()
        if sample is None:
            return []
        at = self.r.clock()
        kind = self.kind
        spec = rules()['stages'][kind]
        source = next((n for n in self.m.targets().values()
                       if n['row']['boss_id'] == spec['source_boss_id']), None)
        if source is None or source['hp'][0] <= 0:
            def skipped():
                self.history.append(dict(kind=kind, at=at, skipped='source_down', serial=self.serial))
                self.advance(kind, at)
                return []
            return self.marker_commit('skip_' + kind, skipped)
        position = sample[0]
        origin = source['physical']
        connected = origin[3] == position[3] and math.dist(origin[:3], position[:3]) <= spec['range']
        if kind == 'impact':
            aim = self.aim
            if aim is None or aim['source'] != source['actor']:
                raise ValueError('天龙扑月缺少原读条方向')
            connected = self.dash.contains(position)
        damage = self.r.store.state.powers[0][1] * 3 // 5 if kind == 'impact' and connected else 0
        hit = ComboHit(self.m, self.serial, (source['actor'],), position, damage,
            skill_id=spec['carrier_skill'], source_actor=source['actor'], kind=kind,
            at=at, round=self.m.state['round'], token=self.m.token, connected=connected,
            origin=origin, direction=math.atan2(position[1]-origin[1], position[0]-origin[0]))
        from native_juezhi_event_read import capture
        capture(self, hit)
        return self.r._attack(position, environment=hit)
