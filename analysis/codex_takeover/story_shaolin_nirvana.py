"""少林《涅槃自在》，原事件18522。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


APPROACH, DEBATE, FIRST = range(3)
SECOND = FIRST + (1 << 12) - 1
THIRD = SECOND + (1 << 14) - 1
GUEST = THIRD + (1 << 12) - 1
DONE = GUEST + 1

WITNESS = (
    (12.5, 670657, 2), (3.5, 670660, 11), (3, 670672, 112),
    (2, 670675, 13), (3, 670681, 112), (3, 670684, 76), (3, 670690, 112),
    (6.5, 670693, 112), (2, 670696, 2), (12.5, 670706, 112),
    (8.5, 670710, 2), (8.5, 670714, 2),
    *((2, cue, slot) for cue, slot in zip(range(670718, 670725), (11,13,14,76,77,78,79), strict=True)),
    (16.5, 670734, 112), (3, 670738, 0), (1, 671319, 0),
    (14.5, 670741, 112), (4.5, 670745, 112), (9.5, 670749, 112),
    (0, 671322, 0), (2, 670754, 3), (2, 670756, 4), (2.5, 671209, 3), (3.5, 671212, 4),
    *((0, cue, slot) for cue, slot in zip(range(671241,671249), (85,86,87,88,93,94,95,96), strict=True)),
    *((0, cue, slot) for cue, slot in zip(range(671295,671314,2), range(99,109), strict=True)),
    (11.5, 670780, 110), (2, 670783, 0), (3, 670809, 0), (3, 670810, 0),
    (3, 670811, 0), (5, 670816, 0),
)
CONFRONTATION = (
    (13.5, 670819, 3), (8.5, 670847, 2), (4.5, 670828, 80), (2.5, 670832, 4),
    (4.5, 670839, 110), (4.5, 670842, 3), (3.5, 670851, 2), (7.5, 670857, 110),
    (2, 670862, 2), (5.5, 670866, 110), (3, 670871, 0), (5.5, 670874, 2),
    (2, 670878, 0), (5, 670881, 0),
)
INTERVENTION = (
    (3, 651918, 0), (2, 671102, 109), (0, 652021, 0), (2, 671111, 2),
    (3.5, 671118, 109), (5.5, 671122, 3), (5.5, 671126, 109), (4, 671130, 0),
    (7.5, 671135, 109), (6.5, 671139, 109), (2, 671143, 0), (2, 671146, 0),
    (5.5, 671149, 4), (7.5, 671154, 109), (7.5, 671158, 109), (8.5, 671162, 3),
    (12.5, 671166, 110), (2, 671170, 4), (5.5, 671174, 110),
    (5.5, 671178, 109), (11.5, 671182, 110), (2, 671186, 109), (5, 651898, 0),
)
LINES = {APPROACH: WITNESS, DEBATE: CONFRONTATION, GUEST: INTERVENTION}
MOVES = {
    APPROACH: {670657: {2: 90005}, 670754: {3: 90009, 4: 90008}, 670780: {110: 90027}},
    DEBATE: {670819: {3: 90010}, 670832: {4: 90012}, 670857: {110: 90013}},
    GUEST: {651918: {109: 90002}, 671149: {4: 90026}, 671186: {2: 90014, 80: 90015}},
}


class Nirvana(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (FIRST, SECOND, THIRD))
        world = dungeon.c.npcs
        for sequence in LINES.values():
            for _, _, slot in sequence:
                if slot:
                    world.points[str(slot)]['story_priority'] = True
        for slot in ('11', '13', '14', '76', '77', '78', '79'):
            world.points[slot]['story_before_progress'] = FIRST
        world.points['109']['story_steps'] = (GUEST,)
        if self.step >= DEBATE:
            for slot, path in ((2,90005),(3,90009),(4,90008),(110,90027)):
                x, y, _, layer, *_ = self.stage['tracks'][str(path)][-1]
                world.points[str(slot)].update(x=x, y=y, layer=layer)
        if self.step >= FIRST:
            for slot, path in ((3,90010),(4,90012),(110,90013)):
                x, y, _, layer, *_ = self.stage['tracks'][str(path)][-1]
                world.points[str(slot)].update(x=x, y=y, layer=layer)

    def start(self):
        return [*self.panel_packets(), self.cue(671340), self.cue(651430), self.cue(651435)]

    def panel_packets(self):
        step = self.step
        section = 1 if step < DEBATE else 2 if step < FIRST else 3 if step < SECOND else 4 if step < THIRD else 5 if step < GUEST else 6
        counts = [0] * 32
        counts[1] = int(step >= DEBATE)
        counts[2] = int(step >= FIRST)
        for slot, wave in ((4,FIRST),(7,SECOND),(10,THIRD)):
            counts[slot-1] = self.defeat_mask(wave).bit_count()
        counts[11] = int(step >= DONE)
        new_section = not self.panel or self.panel[0] != section
        packets = self.sync_wave_panel(section, counts)
        if new_section and section in (4,5):
            packets.append(self.cue(671344 if section == 4 else 671346))
        return packets

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'shaolin-nirvana:{d.instance}'.encode())
        packets = [*self.panel_packets(), *combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        phase = self.active_wave(self.step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets, *due]
            self.advance()
            return [*packets, *self.panel_packets()]
        if self.step == APPROACH:
            area = self.stage['meeting']
            sample = d._sample()
            if not sample or sample[0][3] != area['layer'] or not contains_row(area, sample[0][:3]):
                return packets
        return [*packets, *self.begin_lines(LINES[self.step], MOVES[self.step])]

    def leave(self):
        return [self.cue(671322), self.cue(648909), self.d._camp(())]
