"""万人屠酒雾退场后的燃情重奏与毁天灭地开场。"""
import copy
import math
import uuid

from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_target_registry import inside_radius
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_packets import build_npc_stop
from native_dungeon_units import position as unit_position
from native_dungeon_wanrentu_combo import COMBO_SKILLS, WanCombo
from native_dungeon_wanrentu_cycle import WanCycle, validate_saved as validate_cycle
from native_dungeon_wanrentu_mist import NEXT_THRESHOLD as EARLY_EXIT


RECOVERY, CUE = 20262545, 20262594
HANDOFF, RECENTER, FLIGHT, QUAKE = 20262679, 20262570, 20262612, 20262618
WEAK, ROOT = 59573, 1002
THRESHOLD = 60
CENTER = (69730, 106330)
TIMED_STAGES = {'recover', 'weak', 'cue', 'handoff'}


def validate_saved(state):
    if type(state) is dict and state.get('stage') == 'cycle':
        validate_cycle(state)
        return
    if type(state) is dict and state.get('stage') == 'combo':
        if (state.keys() != {'stage', 'until', 'child', 'bursts'}
                or any(type(state[key]) is not int for key in ('until', 'child', 'bursts'))
                or state['until'] < 0 or not 0 <= state['child'] < len(COMBO_SKILLS)
                or not 0 <= state['bursts'] <= 2):
            raise ValueError('万人屠毁天灭地存档不符')
        return
    if (type(state) is not dict or state.keys() != {'stage', 'until'}
            or state['stage'] not in (*TIMED_STAGES, 'fourth', 'done', 'final')
            or type(state['until']) is not int or state['until'] < 0
            or bool(state['until']) != (state['stage'] in TIMED_STAGES)):
        raise ValueError('万人屠燃情重奏存档不符')


class WanReprise:
    def __init__(self, owner):
        self.m, self.r, self.boss = owner, owner.r, owner.boss
        self.visuals = CastVisuals()
        self.combo = WanCombo(self)
        self.cycle = WanCycle(self)
        self.weak_shown = False
        self.query = self.center = self.quake_due = self.receipt = None

    @property
    def saved(self):
        return self.m.progress.get('reprise')

    def floor(self, life, maximum):
        if self.saved is not None and self.saved['stage'] in ('final', 'cycle'):
            return self.cycle.rings.floor(life, maximum)
        threshold = EARLY_EXIT if self.saved is None or self.saved['stage'] == 'recover' else THRESHOLD
        return min(life, maximum * threshold // 100)

    def weak_until(self):
        state = self.saved
        return state['until'] if state is not None and state['stage'] in ('weak', 'combo', 'cycle') else 0

    def late_barrels(self):
        return self.saved is not None and self.saved['stage'] in ('done', 'combo', 'final', 'cycle')

    def sequence(self):
        stage = self.saved['stage']
        if stage == 'combo':
            return self.combo
        if stage == 'cycle':
            return self.cycle

    def stage(self, draft, stage, until=0):
        from native_dungeon_wanrentu import KEY
        progress = copy.deepcopy(self.m.progress)
        progress['weak_until'] = 0
        progress['reprise'] = dict(stage=stage, until=until)
        if stage == 'combo':
            progress['reprise'].update(child=0, bursts=0)
        elif stage == 'cycle':
            progress['reprise'].update(child=0, cue_at=0)
        draft.travel['instance'][KEY] = progress

    def install(self, stage, until=0):
        r = self.r
        before = r.store.state
        draft = copy.deepcopy(before)
        self.stage(draft, stage, until)
        return self.commit(draft, stage)

    def commit(self, draft, stage):
        r = self.r
        before = r.store.state
        try:
            return r._commit(draft)
        except OSError as error:
            if r.store.state is not before:
                raise
            r.emit('wanrentu_reprise_store_deferred', instance=r.instance, stage=stage, reason=str(error))
            return None

    def sync_weak(self, left):
        shown = left > 0
        if self.weak_shown == shown:
            return []
        self.weak_shown = shown
        actor = self.boss['actor']
        if shown:
            return [build_buff_add(actor, buff, actor, buff, left) for buff in (WEAK, ROOT)]
        return [build_buff_remove(actor, buff, buff) for buff in (WEAK, ROOT)]

    def recover(self, now):
        if RECOVERY in self.visuals.opened:
            return []
        r, b = self.r, self.boss
        r._cancel_walk_query()
        at, wire = unit_position(b, now)
        packets = r._interrupt_boss_stage(b, now)
        direction = b.get('owned_facing_radians', 0.)
        b.update(physical=at, wire=wire, step=None)
        return packets + [build_npc_stop(b['actor'], wire, direction),
                          self.visuals.begin(r, RECOVERY, RECOVERY, b['actor'], routine=0x21, direction=direction)]

    def handoff(self, wall):
        state = self.saved
        routine = 0x400 if state is not None and state['stage'] == 'recover' and wall >= state['until'] else 0x200
        packets = self.install('handoff', wall + 200)
        if packets is None:
            return []
        return (packets + self.m.mist.retire() + self.visuals.end(RECOVERY, routine) + self.sync_weak(0)
                + [self.m.cast(HANDOFF, self.boss['actor'], target=self.m.actor)])

    def take_center(self, position, now):
        r, b = self.r, self.boss
        actor = b['actor']
        if self.query is None:
            _, _, z, layer = b['spawn_wire']
            points = [dict(key='center', x=CENTER[0], y=CENTER[1], layer=layer)]
            ticket = r.terrain.request(r.scene, self.m.actor, self.m.map_id, points, z)
            if ticket is not None:
                self.query = ticket, now + 3
            return []
        ticket, until = self.query
        reply = r.terrain.take(ticket)
        if reply is None:
            if now >= until:
                r.terrain.cancel_height(ticket)
                self.query = None
            return []
        self.query = None
        point, = reply['points']
        if not point['ok'] or not 0 <= point['wire_z'] < 2**24:
            return []
        self.center = point['x'], point['y'], point['physical_z'], point['layer']
        wire = point['x'], point['y'], point['wire_z'], point['layer']
        heading = math.atan2(position[1] - point['y'], position[0] - point['x'])
        b.update(physical=self.center, wire=wire, step=None, owned_facing_radians=heading,
                 owned_facing_verified=True, owned_facing_origin='万人屠四阶段落点后的实际朝向')
        return [self.m.cast(FLIGHT, actor), build_npc_stop(actor, wire, heading), *r._notice('阶段四：毁天灭地')]

    def fourth(self, position, now):
        from native_dungeon_wanrentu import HammerHit, REACH

        m, r, b = self.m, self.r, self.boss
        if self.center is None:
            return self.take_center(position, now)
        if self.quake_due is None:
            if not inside_radius(self.center, position, REACH, height_cm=REACH):
                return []
            self.quake_due = now + 2
            self.receipt = f'wanrentu:{r.instance}:{QUAKE}:{uuid.uuid4().hex}'
            heading = math.atan2(position[1] - self.center[1], position[0] - self.center[0])
            return [self.visuals.begin(r, QUAKE, QUAKE, b['actor'], routine=0x21, direction=heading),
                    *r._notice('震地重锤，起跳躲避。')]
        if now < self.quake_due:
            return []
        if m.quake_lands(position):
            hit = HammerHit(m, QUAKE, self.receipt, m.step)
            before = r.store.state
            m.issued = hit
            try:
                packets = r._attack(position, environment=hit)
            except OSError as error:
                if r.store.state is not before:
                    raise
                r.emit('wanrentu_reprise_store_deferred', instance=r.instance, stage='quake', reason=str(error))
                return []
            finally:
                m.issued = None
            if hit.receipt not in r.context['casts'] or not m.active():
                return packets
        else:
            packets = self.install('combo')
            if packets is None:
                return []
            packets.append(m.cast(QUAKE, b['actor']))
        self.quake_due = self.receipt = None
        b['next_attack'] = now + 1
        return packets + self.visuals.end(QUAKE, 0x400)

    def poll(self, position, now):
        state = self.saved
        hp, maximum = self.boss['hp']
        wall = self.m.wall_ms()
        if state is None:
            if hp * 100 <= maximum * EARLY_EXIT:
                return self.handoff(wall)
            packets = self.install('recover', wall + 10000)
            return [] if packets is None else packets + self.recover(now)

        stage, until = state['stage'], state['until']
        if stage == 'final':
            # 旧版的毁天灭地收尾可从已写盘的标记开始第五阶段。
            return self.install('cycle') or []
        if stage == 'done':
            # 旧版在第四阶段震地收招后写入 done，后续连段仍可接上。
            return self.install('combo') or []
        if stage in ('combo', 'cycle'):
            return self.sequence().poll(position, now)
        if stage == 'fourth':
            return self.fourth(position, now)
        if stage == 'handoff':
            if wall < until:
                return []
            packets = self.install('fourth')
            return [] if packets is None else packets + [self.m.cast(RECENTER, self.boss['actor'])]
        if stage == 'recover' and wall < until and hp * 100 > maximum * EARLY_EXIT:
            return self.recover(now)
        if hp * 100 <= maximum * THRESHOLD:
            return self.handoff(wall)
        if stage == 'weak':
            if wall < until:
                return self.sync_weak(until - wall)
            packets = self.install('cue', wall + 2000)
            if packets is None:
                return []
            return packets + self.sync_weak(0) + [self.m.cast(CUE, self.boss['actor'])]
        if wall < until:
            return []
        packets = self.install('weak', wall + 10000)
        if packets is None:
            return []
        if stage == 'recover':
            packets += self.visuals.end(RECOVERY, 0x400) + self.r._notice('阶段三：燃情重奏')
        else:
            packets.append(self.m.cast(RECENTER, self.boss['actor'], target=self.m.actor))
        return packets + self.sync_weak(10000)

    def cleanup(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query[0])
            self.query = None
        return self.visuals.clear() + self.combo.cleanup() + self.cycle.cleanup() + self.sync_weak(0)
