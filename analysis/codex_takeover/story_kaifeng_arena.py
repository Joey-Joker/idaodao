"""开封《真人露相》，原比武台事件16403。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


OPEN, FIRST, TIGER_CALL, TIGERS = range(4)
WU_CALL = TIGERS + (1 << 4) - 1
WU, RESULT, DONE = range(WU_CALL + 1, WU_CALL + 4)
WAVES = (FIRST, TIGERS, WU)
TRACKS = {
    OPEN: {'410': '90001'},
    TIGER_CALL: {'406': '90005', '407': '90003', '408': '90002', '409': '90004'},
    WU_CALL: {'405': '90006'},
    RESULT: {'405': '90011'},
}


class KaifengArena(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        self.stage = SHARED_STAGES[str(spec.quest)]
        self.waves = {}
        for step, formation in zip(WAVES, self.stage['battle_waves'], strict=True):
            self.waves[step] = battle_rows([source[:5] for source in formation])
            for enemy, source in zip(self.waves[step], formation, strict=True):
                enemy['heading'] = radians(source[5])
        self.wave = SceneWave(dungeon, 0)
        self.panel = None
        self.track = self.walk_at = self.walk_cue = None
        points = dungeon.c.npcs.points
        points['405']['story_steps'] = range(WU) if self.step < WU else (RESULT,)
        points['410']['story_steps'] = (OPEN,)
        for slot in ('406', '407', '408', '409'):
            points[slot]['story_steps'] = (TIGER_CALL,)
        if self.step >= RESULT:
            x, y, _, layer, *_ = self.stage['tracks']['90011'][0]
            points['405'].update(x=x, y=y, layer=layer)

    def active_wave(self, step):
        return next((start for start, rows in self.waves.items()
                     if start <= step < start + (1 << len(rows)) - 1), None)

    def start(self):
        step = self.step
        section = 1 if step < TIGER_CALL else 2 if step < WU_CALL else 3
        counts = [0] * 32
        for i, (start, rows) in enumerate(self.waves.items()):
            counts[i] = min(max(0, step-start), (1 << len(rows))-1).bit_count()
        wave = self.active_wave(step)
        state = section, counts, wave
        if state == self.panel:
            return []
        previous, self.panel = self.panel, state
        packets = self._panel_packets(section, previous[0] if previous else None, counts)
        if wave != (previous[2] if previous else None):
            packets.append(self.d._camp(self.waves[wave] if wave is not None else ()))
        return packets

    def defeated(self, row, slot):
        step = row['bits']
        phase = self.active_wave(step)
        if row['quest'] == self.spec.quest and phase is not None:
            for index, enemy in enumerate(self.waves[phase]):
                mark = 1 << index
                if enemy['boss_id'] == slot and not (step-phase) & mark:
                    row['bits'] += mark
                    return
        raise ValueError('比武台击败记录与当前对手不符')

    def play_due(self):
        if (self.lines and self.walk_at is None and self.d.clock() >= self.next_line
                and self.walk_cue in self.lines[0][1]):
            self.walk_at = self.d.clock()
        return super().play_due()

    def _begin(self, step, world):
        routes = {slot: self.stage['tracks'][fid] for slot, fid in TRACKS[step].items()}
        slots = {*routes, '405'}
        if step == OPEN:
            slots.update(('1691', '1692', '1693'))
        actors = {slot: world.points[slot]['actor'] for slot in slots}
        if not set(actors.values()) <= world.visible:
            return []
        self.track = SceneTracks(self.d, routes)
        travel = max(times[-1] for times in self.track.times.values())
        wu = actors['405']
        if step == OPEN:
            crowd = tuple(actors[s] for s in ('1691', '1692', '1693'))
            self.walk_cue = self.cue(210)
            return self.dialogue([
                (0, [self.cue(603)]), (.5, [self.cue(584)]), (3, [self.cue(596)]),
                (7.5, [self.cue(455, wu)]), (3, [self.cue(141)]), (7.8, [self.cue(146, wu)]),
                (3, [self.crowd(899, crowd)]), (3.5, [self.cue(157, wu)]),
                (3, [self.crowd(916, crowd)]), (5.9, [self.cue(191, wu)]),
                (3, [self.cue(197)]), (3.5, [self.cue(203, wu)]),
                (travel, [self.walk_cue]), (2, [self.cue(628, actors['410'])]),
            ])
        if step == TIGER_CALL:
            self.walk_cue = self.cue(340, wu)
            return self.dialogue([(max(4.2, travel), [self.walk_cue])])
        if step == WU_CALL:
            self.walk_cue = self.cue(485, wu)
            return self.dialogue([(max(4, travel), [self.walk_cue]), (3, [self.cue(491)])])
        self.walk_cue = self.cue(871, wu)
        return self.dialogue([(max(6.6, travel), [self.walk_cue]), (3, [self.cue(877)])])

    def crowd(self, number, actors):
        from intro_protocol import build_generic_event
        return build_generic_event(0, self.spec.event, number, (*actors, 0))

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == DONE:
            return d.c.instances._leave(f'kaifeng-arena:{d.instance}'.encode())
        packets = [*self.start(), *combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        for actor, node in tuple(d.dungeon_units.items()):
            if node['hp'][0] <= 0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        if self.next_line:
            lines = self.play_due()
            if self.walk_at is not None:
                packets.extend(self.track.poll(d.clock()-self.walk_at))
            if lines is not None:
                return [*packets, *lines]
            self.advance()
            self.next_line = 0
            self.track = self.walk_at = self.walk_cue = None
            return [*packets, *self.start()]
        sample = d._sample()
        if (phase := self.active_wave(step)) is not None:
            if not d.dungeon_units and sample and sample[0][3] == 0:
                remaining = [enemy for i, enemy in enumerate(self.waves[phase]) if not (step-phase)&(1 << i)]
                packets.extend(self.wave.spawn(remaining, sample[1][2]))
            return packets
        world = d.c.npcs
        if step == OPEN:
            area = self.stage['ring_entrance']
            if not sample or sample[0][3] != area['layer'] or not contains_row(area, sample[0][:3]):
                return packets
        if step == RESULT:
            announcer = world.points['405']
            announcer['story_steps'] = (RESULT,)
            x, y, _, layer, *_ = self.stage['tracks']['90011'][0]
            announcer.update(x=x, y=y, layer=layer)
        return [*packets, *self._begin(step, world)]

    def leave(self):
        return [self.cue(93), self.d._camp(())]
