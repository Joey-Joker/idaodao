"""毁天灭地的酒坛、风起云涌、重锤及冲锋连段。"""
import copy
import uuid

from native_all_dungeon_attacks import _geometry, inside_npc_shape, windup
from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_target_registry import inside_radius
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_wanrentu_charge import BarrelCharge
from native_dungeon_wanrentu_mist import CHILDREN, ROOT, WAVES, JarWaves


COMBO, END = 20262571, 20262803
GUSTS = (20262572, 20262574, 20262576, 20262579)
FATALS = (20262577, 20262811)
CHARGES = (20262800, 20262573)
COMBO_SKILLS = (GUSTS[0], FATALS[0], GUSTS[1], CHARGES[0], GUSTS[2], FATALS[1], GUSTS[3], CHARGES[1], END)
CYCLE_QUAKE, CYCLE_FATAL, CYCLE_RUSH = 20262619, 20262535, 20262520
FOG, MITIGATION = 59572, 59588
FOG_MS = 8000


class WanSequence:
    def __init__(self, reprise):
        self.reprise = reprise
        self.m, self.r, self.boss = reprise.m, reprise.r, reprise.boss
        self.visuals = CastVisuals()
        self.skill = self.mark = self.due = self.receipt = self.charge = None
        self.direction = 0.

    def begin(self, skill, position, now):
        from native_dungeon_wanrentu import FATAL_WARNING, QUAKE, RUSH, WARNINGS

        if skill == CYCLE_QUAKE:
            duration, self.mark, message = WARNINGS[QUAKE]
        elif skill in (*FATALS, CYCLE_FATAL):
            duration, self.mark, message = FATAL_WARNING
        elif skill in (*CHARGES, CYCLE_RUSH):
            duration, self.mark, message = WARNINGS[RUSH]
            self.charge = BarrelCharge(self.m)
        else:
            duration, self.mark, message = windup(skill), None, '风起云涌，走出攻击范围。'
        self.skill = skill
        self.due = now + duration / 1000
        self.receipt = f'wanrentu:{self.r.instance}:{skill}:{uuid.uuid4().hex}'
        self.direction, packets = self.m.telegraph(self.visuals, skill, position, now, duration, self.mark, message)
        return packets

    def finish(self, routine):
        packets = self.visuals.end(self.skill, routine)
        if self.mark is not None:
            packets.append(build_buff_remove(self.m.actor, self.mark, self.mark))
        if self.charge is not None:
            packets.extend(self.charge.clear())
            self.charge = None
        self.skill = self.mark = self.due = self.receipt = None
        return packets

    def advance(self, draft, barrel=None):
        from native_dungeon_wanrentu import KEY, WEAK_MS
        progress = draft.travel['instance'][KEY]
        state = progress['reprise']
        state['child'] = (state['child'] + 1) % len(self.sequence)
        state['until'] = 0
        if barrel is not None:
            self.m.stage_broken(progress, barrel)
            state['until'] = self.m.wall_ms() + WEAK_MS

    def current_skill(self):
        return self.sequence[self.reprise.saved['child']]

    def settle(self, position, now):
        from native_dungeon_wanrentu import HammerHit, REACH
        r, m = self.r, self.m
        skill = self.skill
        stage = self.reprise.saved['stage']
        packets, barrel = [], None
        if self.charge is not None:
            packets, outcome = self.charge.poll(position, now)
            if outcome is None:
                return packets
            hits, barrel = outcome
        elif skill == CYCLE_QUAKE:
            hits = m.quake_lands(position)
        elif skill in GUSTS:
            hits = inside_npc_shape(_geometry(skill), self.boss['physical'], position, self.direction)
        else:
            empty = m.mounted is not None and m.mounted.kind == 0 and m.in_barrel(m.mounted, position)
            hits = not empty and inside_radius(self.boss['physical'], position, REACH, height_cm=REACH)

        if hits:
            before = r.store.state
            hit = HammerHit(m, skill, self.receipt, m.step, sequence=self)
            m.issued = hit
            try:
                packets.extend(r._attack(position, environment=hit))
            except OSError as error:
                if r.store.state is not before:
                    raise
                r.emit('wanrentu_reprise_store_deferred', instance=r.instance, stage=f'{stage}-hit', reason=str(error))
                return packets
            finally:
                m.issued = None
            if hit.receipt not in r.context['casts'] or not m.active():
                return packets
        else:
            draft = copy.deepcopy(r.store.state)
            self.advance(draft, barrel)
            committed = self.reprise.commit(draft, f'{stage}-miss')
            if committed is None:
                return packets
            packets.extend(committed)
            packets.append(m.cast(skill, self.boss['actor'], target=barrel.actor if barrel is not None else None))
            if barrel is not None:
                packets.extend(m.break_barrel(barrel))
                packets.extend(self.reprise.sync_weak(self.reprise.weak_until() - m.wall_ms()))
                packets.extend(r._notice('火药桶炸裂，万人屠陷入虚弱。'))
        return packets + self.finish(0x400)

    def cleanup(self):
        return self.finish(0x200) + self.visuals.clear()


class WanCombo(WanSequence):
    sequence = COMBO_SKILLS

    def __init__(self, reprise):
        super().__init__(reprise)
        self.waves = JarWaves(self.m, 'jar:fourth')
        self.fog_at = None
        self.fog_step = 0

    def commit_wave(self, bursts):
        from native_dungeon_wanrentu import KEY
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance'][KEY]['reprise']['bursts'] = bursts
        return self.reprise.commit(draft, 'jar-wave')

    def fog(self, now):
        saved = self.reprise.saved
        packets = []
        actor = self.boss['actor']
        if self.fog_at is None:
            if saved['bursts'] < len(WAVES):
                if not self.waves.ground and not self.waves.take_ground(now):
                    return packets, False
                self.fog_at = now
                packets.append(self.visuals.begin(self.r, ROOT, ROOT, actor, routine=0x21))
            else:
                self.fog_at = now - FOG_MS / 1000
                self.fog_step = len(CHILDREN)
            packets.extend(build_buff_add(actor, buff, actor, buff, 0, run_forever=True)
                           for buff in (FOG, MITIGATION))
        ms = round((now - self.fog_at) * 1000)
        while self.fog_step < len(CHILDREN) and ms >= CHILDREN[self.fog_step][0]:
            packets.append(self.m.cast(CHILDREN[self.fog_step][1], actor))
            self.fog_step += 1
        waves, committed = self.waves.poll_waves(now, ms, saved['bursts'], self.commit_wave)
        packets.extend(waves)
        if ms >= FOG_MS:
            packets.extend(self.visuals.end(ROOT, 0x400))
        return packets, committed and ms >= FOG_MS

    def poll(self, position, now):
        packets, ready = self.fog(now)
        left = self.reprise.weak_until() - self.m.wall_ms()
        packets.extend(self.reprise.sync_weak(left))
        if not ready or left > 0:
            return packets
        if self.skill is not None:
            if now >= self.due:
                packets.extend(self.settle(position, now))
            return packets
        actor = self.boss['actor']
        if COMBO not in self.visuals.opened:
            packets.append(self.visuals.begin(self.r, COMBO, COMBO, actor, routine=0x21))
        state = self.reprise.saved
        skill = self.current_skill()
        if skill != END:
            return packets + self.begin(skill, position, now)
        if state['bursts'] != len(WAVES):
            return packets
        committed = self.reprise.install('cycle')
        if committed is None:
            return packets
        return packets + committed + [self.m.cast(END, actor)] + self.visuals.end(COMBO, 0x400) + self.cleanup()

    def cleanup(self):
        packets = super().cleanup() + self.waves.retire_jars()
        if self.fog_at is not None:
            actor = self.boss['actor']
            packets.extend(build_buff_remove(actor, buff, buff) for buff in (FOG, MITIGATION))
            self.fog_at = None
        return packets
