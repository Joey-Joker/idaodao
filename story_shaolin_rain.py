"""少林《碑林清雨》，原事件18521。"""
from identity_fishing_regions import contains_row
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks


APPROACH, COMFORT, BOWL, WAIT, RAINWATER, ASK, CLEAR, DONE = range(8)
PANEL_SLOTS = (3, 4, 5, 6, 8, 9)

SHAOLIN_GREETING = ((2, 652084, '2'), (13, 652095, None), (2, 652124, '2'), (5, 652111, None))
VISITOR_GREETING = ((3, 652120, '2'), (7, 652099, None), (10, 652126, '2'), (6, 652115, None))
COMFORT_LINES = (
    (4, 652129, '3'), (9, 652132, '2'), (11, 652135, '3'), (2, 657462, '2'),
    (10, 652138, '3'), (3, 652141, '2'), (7, 652144, '3'), (8, 652147, '3'),
    (6, 652150, '2'), (7, 652155, None), (10, 652158, '2'), (7, 652161, '3'),
    (2, 652164, '2'), (8, 652167, '3'),
)
SHAOLIN_WAIT = ((7, 652194, None), (8, 652188, '2'), (2, 652198, None), (10, 652202, '2'))
VISITOR_WAIT = ((7, 652206, None), (15, 652214, '2'), (9, 652218, None))


class ShaolinRain(CollectingDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_opening import SHARED_STAGES

        self.stage = SHARED_STAGES[str(spec.quest)]
        self.objects = {BOWL: StoryObject(**self.stage['bowl'])}
        self.shao = dungeon.c.role['career'] == 6
        self.panel = None
        self.walk = self.walk_at = None
        self.motion = {}
        self.line_index = 0
        world = dungeon.c.npcs
        world.points['3']['story_before_progress'] = BOWL
        if self.step >= COMFORT:
            for slot, track in (('2', '90007' if self.step >= ASK else '90003'), ('3', '90002')):
                x, y, _, layer, *_ = self.stage['tracks'][track][-1]
                world.points[slot].update(x=x, y=y, layer=layer)

    def sync_panel(self):
        step = self.step
        if step == self.panel:
            return []
        last = self.panel
        self.panel = step
        counts = [0] * 32
        for target, slot in enumerate(PANEL_SLOTS, 1):
            counts[slot-1] = int(step >= target)
        return self._panel_packets(min(step+1, 6), min(last+1, 6) if last is not None else None, counts)

    def start(self):
        packets = [*self.sync_panel(), self.cue(657480), self.cue(651430), self.cue(651435)]
        return [*packets, self.cue(657438)] if self.step >= RAINWATER else packets

    def in_region(self, name):
        sample = self.d.c.npcs._refresh_native_position()
        area = self.stage[name]
        return (sample and sample['position'][3] == area['layer']
                and contains_row(area, sample['physical_position']))

    def route(self, *bindings):
        return SceneTracks(self.d, {slot: self.stage['tracks'][track] for slot, track in bindings})

    def collection_finished(self, step):
        return self.sync_panel()

    def play_due(self):
        if self.lines and self.d.clock() >= self.next_line:
            new_walk = self.motion.get(self.line_index)
            if new_walk is not None:
                self.walk, self.walk_at = new_walk, self.d.clock()
            self.line_index += 1
        return super().play_due()

    def speak(self, lines, world):
        self.line_index = 0
        return self.dialogue([(delay, [self.cue(cue, world.points[slot]['actor'] if slot else 0)] if cue else [])
                              for delay, cue, slot in lines])

    def poll(self):
        d, step = self.d, self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'shaolin-rain:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return self.cancel()
        if step == BOWL:
            return self.collect()
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                if self.walk:
                    packets.extend(self.walk.poll(d.clock()-self.walk_at))
                return packets
            self.advance()
            self.next_line = 0
            self.walk = self.walk_at = None
            self.motion.clear()
            return self.sync_panel()

        world = d.c.npcs
        zh, qin = (world.points[slot]['actor'] for slot in ('2', '3'))
        if step == APPROACH:
            if self.walk is None:
                if not self.in_region('approach') or not {zh, qin} <= world.visible:
                    return []
                self.walk, self.walk_at = self.route(('2', '90003'), ('3', '90002')), d.clock()
            elapsed = d.clock()-self.walk_at
            packets = self.walk.poll(elapsed)
            if elapsed < max(times[-1] for times in self.walk.times.values()):
                return packets
            self.advance()
            self.walk = self.walk_at = None
            return [*packets, *self.sync_panel()]
        if step == COMFORT and {zh, qin} <= world.visible:
            greeting = SHAOLIN_GREETING if self.shao else VISITOR_GREETING
            approach = self.route(('3', '90005'))
            depart = self.route(('3', '90006'))
            self.motion = {len(greeting): approach, len(greeting)+len(COMFORT_LINES): depart}
            return self.speak((*greeting, (approach.times['3'][-1], 0, None), *COMFORT_LINES[:-1],
                               (max(8, depart.times['3'][-1]), 652167, '3')), world)
        if step == WAIT and zh in world.visible:
            branch = SHAOLIN_WAIT if self.shao else VISITOR_WAIT
            return self.speak(((3, 652170, None), *branch, (3, 657438, None),
                               (2, 652221, '2'), (2, 652224, None)), world)
        if step == RAINWATER and zh in world.visible and self.in_region('rainwater'):
            track = self.route(('2', '90007'))
            self.motion = {0: track}
            return self.speak(((max(2, track.times['2'][-1]), 652235, None),), world)
        if step == ASK and world.talking == zh and world.interaction_point(zh):
            return self.speak(((9, 652238, '2'), (4, 652242, None)), world)
        if step == CLEAR:
            return self.speak(((5, 657447, None),), world)
        return []

    def leave(self):
        return [*super().leave(), self.cue(648909)]
