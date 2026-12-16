"""开封《龙潭虎穴》，原黑街事件16404。"""
from uuid import uuid4

from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


ARRIVAL, FIRST = range(2)
SECOND = FIRST + (1 << 21) - 1
KING = SECOND + (1 << 12) - 1
REPORT, DONE = range(KING + 1, KING + 3)

OPENING = (
    (0, 0, 0), (.5, 201, 0), (6.1, 214, 1841), (4.7, 226, 1820),
    (2, 237, 0), (8.6, 246, 1820), (2, 254, 0), (6.5, 260, 1820),
    (7, 266, 0), (7.1, 272, 1820), (4, 278, 0), (7.9, 284, 1820),
    (2, 290, 0), (.5, 197, 0),
)
AUDIENCE = (
    (1, 387, 0), (4.4, 394, 1810), (4, 399, 0), (5.4, 405, 1810),
    (4, 411, 0), (.9, 417, 1810), (4, 431, 0), (9.1, 443, 1810),
    (1, 734, 0), (3.2, 457, 1821), (3.5, 483, 1810), (8, 478, 1821),
    (5.9, 493, 1810), (9.9, 501, 1821), (7.4, 507, 1810), (2.4, 557, 1821),
    (1, 562, 0), (.5, 643582, 0),
)
AFTERMATH = ((7.2, 643589, 1842), (6.8, 643604, 0), (8.8, 643596, 1842), (3, 643600, 0))


class BlackStreet(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (FIRST, SECOND))
        world = dungeon.c.npcs
        for slot in ('1841', '1820'):
            world.points[slot]['story_steps'] = (ARRIVAL,)
        for slot in ('1810', '1811', '1812', '1821', '1802', '1803', '1806',
                     '1807', '1808', '1809', '1839', '1840'):
            world.points[slot]['story_steps'] = (KING,)
        world.points['1842']['story_steps'] = (REPORT,)

    def start(self):
        step = self.step
        counts = [0] * 32
        counts[9] = int(step >= FIRST)
        totals = dict.fromkeys(range(20112062, 20112067), 0)
        for phase, rows in self.waves.items():
            mask = self.defeat_mask(phase)
            for index, enemy in enumerate(rows):
                if mask & (1 << index):
                    totals[enemy['template_id']] += 1
        counts[:5] = list(totals.values())
        section = 1 if step < FIRST else 2 if step < SECOND else 3 if step < KING else 4
        changed = self.panel is None or self.panel[0] != section
        packets = self.sync_wave_panel(section, counts)
        if step == KING and changed:
            packets.append(self.cue(643570))
        return packets

    def report(self):
        d = self.d
        landing = self.stage['report']
        if (d.context['location']['x'], d.context['location']['y']) == (landing['x'], landing['y']):
            return self.begin_lines(AFTERMATH, {})
        instances = d.c.instances
        target = dict(d.context['location'], x=landing['x'], y=landing['y'], z=0, layer=landing['layer'])
        token, context = instances._reservation(self.spec.plane, target, uuid4().bytes)
        context['origin'] = dict(d.context['origin'])
        packets = [self.cue(1271), self.cue(93), *instances._leave_designer()]
        return d.c.travel.change_instance(target, context, token, packets, replace_instance=True)

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'black-street:{d.instance}'.encode())
        packets = [*self.start(), *combat()]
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
            return [*packets, *self.start()]
        if self.step == REPORT:
            return [*packets, *self.report()]
        area = self.stage['meeting' if self.step == ARRIVAL else 'king']
        sample = d._sample()
        if not sample or sample[0][3] != area['layer'] or not contains_row(area, sample[0][:3]):
            return packets
        if self.step == ARRIVAL:
            return [*packets, *self.begin_lines(OPENING, {0: {1841: 90095}, 226: {1820: 90087}, 197: {1820: 90088}})]
        return [*packets, *self.begin_lines(AUDIENCE, {734: {1821: 90106}})]

    def leave(self):
        return [self.cue(93), self.d._camp(())]
