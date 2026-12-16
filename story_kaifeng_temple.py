"""开封《镇国古寺》，原相国寺事件16407。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


APPROACH, QUESTION, FIGHT = range(3)
DISMISS = FIGHT + (1 << 18) - 1
DONE = DISMISS + 1

AUDIENCE = ((8,382,0),(3.6,402,418),(8,408,0),(11.9,414,418),(8,420,0),
            (7.2,426,418),(8,436,0),(2.5,444,418),(6,450,0),(.5,466,0))


class XiangguoTemple(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (FIGHT,))
        points = dungeon.c.npcs.points
        for slot in ('405','413'):
            points[slot]['story_before_progress'] = FIGHT

    def start(self):
        counts = [0] * 32
        counts[9] = int(self.step >= QUESTION)
        counts[0] = self.defeat_mask(FIGHT).bit_count()
        section = 1 if self.step == APPROACH else 2 if self.step == QUESTION else 3
        return self.sync_wave_panel(section,counts)

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'xiangguo-temple:{d.instance}'.encode())
        packets = [*self.start(), *combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        phase = self.active_wave(self.step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return packets
        if self.next_line:
            deadline = self.next_line
            due = self.play_due()
            if due is not None:
                return [*packets, *due]
            self.next_line = deadline
            self.advance()
            self.next_line = 0
            return [*packets, *self.start()]
        if self.step == APPROACH:
            region = self.stage['meeting']
            sample = d._sample()
            if sample and sample[0][3] == region['layer'] and contains_row(region,sample[0][:3]):
                self.advance()
                return [*packets, *self.start()]
            return packets
        if self.step == QUESTION:
            world = d.c.npcs
            abbot = world.points['418']['actor']
            if world.talking != abbot or not world.interaction_point(abbot):
                return packets
            return [*packets, *self.begin_lines(AUDIENCE, {436: {405:90011,413:90012}})]
        return [*packets, *self.begin_lines(((4,239,418),), {})]

    def leave(self):
        return [self.cue(93), self.d._camp(())]
