"""万人屠第五阶段的四组重锤与冲锋循环。"""
import copy

from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_target_registry import inside_radius
from native_dungeon_wanrentu_combo import CYCLE_FATAL, CYCLE_QUAKE, CYCLE_RUSH, WanSequence
from native_dungeon_wanrentu_rings import WanRings


ATTACKS = (CYCLE_QUAKE, CYCLE_FATAL, CYCLE_RUSH) * 4
CHALLENGE = 202591
CUE, CUE_CD_MS = 20262621, 10000
MITIGATION, ROOT = 59598, 1002


def validate_saved(state):
    if (state.keys() != {'stage', 'until', 'child', 'cue_at'}
            or any(type(state[key]) is not int for key in ('until', 'child', 'cue_at'))
            or not 0 <= state['child'] < len(ATTACKS) or min(state['until'], state['cue_at']) < 0):
        raise ValueError('万人屠第五阶段存档不符')


class WanCycle(WanSequence):
    sequence = ATTACKS

    def __init__(self, reprise):
        super().__init__(reprise)
        self.rings = WanRings(self)
        self.mitigation_shown = False

    def challenge_cue(self, position, wall):
        from native_dungeon_wanrentu import KEY, REACH
        if (self.m.map_id != CHALLENGE or wall < self.reprise.saved['cue_at']
                or not inside_radius(self.boss['physical'], position, REACH, height_cm=REACH)):
            return []
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance'][KEY]['reprise']['cue_at'] = wall + CUE_CD_MS
        packets = self.reprise.commit(draft, 'cycle-cue')
        return [] if packets is None else packets + [self.m.cast(CUE, self.boss['actor'], target=self.m.actor)]

    def poll(self, position, now):
        packets = self.rings.poll(position, now)
        wall = self.m.wall_ms()
        left = self.reprise.weak_until() - wall
        was_weak = self.reprise.weak_shown
        packets.extend(self.reprise.sync_weak(left))
        actor = self.boss['actor']
        if left <= 0:
            if not self.mitigation_shown:
                packets.append(build_buff_add(actor, MITIGATION, actor, MITIGATION, 0, run_forever=True))
            if not self.mitigation_shown or was_weak:
                packets.append(build_buff_add(actor, ROOT, actor, ROOT, 0, run_forever=True))
            self.mitigation_shown = True
        packets.extend(self.challenge_cue(position, wall))
        if left > 0:
            return packets
        if self.skill is None:
            return packets + self.begin(self.current_skill(), position, now)
        if now >= self.due:
            packets.extend(self.settle(position, now))
        return packets

    def cleanup(self):
        packets = super().cleanup() + self.rings.sync(0, clear=True)
        if self.mitigation_shown:
            actor = self.boss['actor']
            packets.append(build_buff_remove(actor, MITIGATION, MITIGATION))
            if not self.reprise.weak_shown:
                packets.append(build_buff_remove(actor, ROOT, ROOT))
            self.mitigation_shown = False
        return packets
