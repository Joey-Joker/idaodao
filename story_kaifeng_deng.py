"""开封《事在人为》的脚力比试与切磋，原事件16406。"""
from identity_fishing_regions import contains_row
from native_air_fact import project
from story_chaolu_peak import flight
from story_dialogue import SceneTracks, WaveDialogue


RACE, CONTEST, FIGHT, FAREWELL, DONE = range(5)
RUNNER = '399'
SPARRING = '1689'
INTRO = ((2, 112, 0), (5, 948, 399), (3, 137, 0), (3, 145, 0),
         (3, 153, 0), (2, 159, 0), (1, 943, 0), (.5, 77, 0))
CHALLENGE = ((3, 1159, 0), (4, 1165, 1689), (3, 1171, 0),
             (3, 888, 1689), (3, 900, 0), (.5, 934, 0))


class DengContest(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (FIGHT,))
        self.route = self.stage['tracks']['90011']
        self.runner = SceneTracks(dungeon, {RUNNER: self.route})
        self.deadline = self.runner.times[RUNNER][-1]
        self.race_started = None
        self.player_arrived = False
        self.lost_until = None
        points = dungeon.c.npcs.points
        points[RUNNER]['story_steps'] = (RACE,)
        points[SPARRING]['story_steps'] = (CONTEST, FAREWELL)
        x, y, z, layer, *_ = self.stage['tracks']['90015'][0]
        points[SPARRING].update(x=x, y=y, layer=layer, position=dict(x=x, y=y, z=z))

    def start(self):
        counts = [0] * 32
        counts[12] = int(self.step >= CONTEST)
        counts[7] = self.defeat_mask(FIGHT).bit_count()
        return self.sync_wave_panel(1 if self.step == RACE else 2, counts)

    def race(self):
        d = self.d
        elapsed = d.clock() - self.race_started
        old = self.runner.legs.get(RUNNER)
        packets = self.runner.poll(elapsed)
        current = self.runner.legs.get(RUNNER)
        if current and current[1] and current != old and current[0] < len(self.route) - 1:
            a, b = self.route[current[0]:current[0]+2]
            if b[6]:
                world = d.c.npcs
                packets.append(flight(world.points[RUNNER]['actor'], (a[:4], b[:4]), world.height_details[RUNNER]['z_factor']))
        if elapsed < self.deadline and not self.player_arrived:
            mid = d.context['map_id']
            sample = d.entry_sample(d.scene, d.mall.actor, mid)
            goal = self.stage['finish']
            if sample and sample['position'][3] == goal['layer']:
                xyz = sample['physical_position']
                if abs(xyz[2]-goal['z']) <= goal['height'] and contains_row(goal, xyz):
                    scope = d.mall.actor, mid, d.scene, d.instance
                    self.player_arrived = project({'scope':scope}, sample).get('original_native_is_air') is False
        if elapsed < self.deadline:
            return packets
        if self.player_arrived:
            self.advance()
            return [*packets, *self.start()]
        self.lost_until = d.clock()+7
        return [*packets, self.cue(806)]

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'deng-contest:{d.instance}'.encode())
        if self.lost_until is not None:
            return d.c.instances._leave(f'deng-race-retry:{d.instance}'.encode()) if d.clock() >= self.lost_until else []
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
            if self.step == RACE:
                self.race_started = d.clock()
            else:
                self.advance()
            self.next_line = 0
            return [*packets, *self.start()]
        if self.step == RACE:
            if self.race_started is None:
                return [*packets, *self.begin_lines(INTRO, {})]
            return [*packets, *self.race()]
        if self.step == CONTEST:
            return [*packets, *self.begin_lines(CHALLENGE, {})]
        return [*packets, *self.begin_lines(((6, 908, 1689), (.5, 780, 0)), {908: {1689: 90015}})]

    def leave(self):
        return [self.cue(93), self.cue(780), self.d._camp(())]
