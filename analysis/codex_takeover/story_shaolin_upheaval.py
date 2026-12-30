"""少林《佛门事变》的寺门、回忆和证词。"""
from uuid import uuid4

from identity_fishing_regions import contains_row
from native_travel_catalog import tables, transfer_location
from story_dialogue import SceneDialogue, SceneTracks


APPROACH, RETURN, MEMORY, CHAMBER, TESTIMONY, DONE = range(6)
PHASE_MAPS = (13820, 13820, 13838, 13838, 13837)

# 白话停留采用原气泡或旁白时长。无时长的镜头按离线排程播放。
LINES = {
    APPROACH: (
        (0, 670660, 0), (2.5, 670654, 0), (0, 670657, 0),
        (5, 652221, 3), (8, 652224, 4), (9, 652227, 2), (7, 652230, 6),
        (4, 652243, 0), (14, 652246, 2), (7, 652251, 0), (8, 652254, 2),
        (2, 652257, 0), (5, 652260, 2), (6, 652263, 0), (2, 652267, 0),
    ),
    RETURN: (
        (0, 670680, 0), (7, 652282, 11), (9, 652287, 78), (7, 652292, 79),
        (9, 652297, 27), (9, 652302, 33), (17, 652308, 2), (0, 670694, 0),
        (2, 652314, 0), (7, 652317, 80), (6, 652325, 4), (6, 652330, 80),
        (3, 652333, 3), (11, 652336, 2), (4, 652339, 3), (2, 652342, 4),
        (12, 652347, 80), (1, 670673, 0),
    ),
    MEMORY: (
        (2.5, 658561, 0), (1.5, 658545, 0), (4, 671232, 0), (5, 671235, 0),
        (6, 671238, 0), (0, 658548, 0), (0, 671163, 0), (7, 670869, 0),
        (0, 670887, 0), (1, 671224, 0), (1, 671229, 0),
    ),
    CHAMBER: (
        (1, 670975, 0), (5, 670981, 18), (6, 671203, 19), (5, 670987, 18),
        (7, 670990, 19), (5, 670993, 18), (10, 670996, 19), (17, 670999, 18),
        (2, 671002, 0), (3, 671010, 0), (0, 671016, 13),
        (6, 671020, 19), (4, 671023, 13), (9, 671026, 19),
        (11, 671029, 13), (12, 671032, 19), (7, 671035, 13),
        (1, 671062, 0), (.5, 671109, 0),
    ),
    TESTIMONY: (
        (12, 652297, 80), (10, 670652, 80), (3, 670658, 3),
        (9, 670661, 11), (7, 670669, 78), (10, 670674, 13),
        (15, 670679, 2), (10, 670684, 2), (6, 670687, 4),
        (17, 670690, 3), (6, 670693, 2), (21, 670696, 3),
        (4, 670701, 0), (9, 670704, 0), (5, 657426, 0),
    ),
}
MOTION_CUES = {
    APPROACH: {652227: '2', 652230: '6'},
    RETURN: {652282: '11', 652287: '78', 652292: '79', 652297: '27',
             652302: '33', 652317: '80', 652325: '4'},
    MEMORY: {671232: '2', 671235: '5', 670869: '20'},
    CHAMBER: {670999: '18', 671002: '13'},
    TESTIMONY: {652297: '80', 670661: '11', 670669: '78', 670674: '13',
                670679: '2', 670690: '3'},
}


class ShaolinUpheaval(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_opening import SHARED_STAGES

        self.stage = SHARED_STAGES['25402']
        self.scene = dungeon.context['map_id']
        self.tracks = self.stage['tracks'][str(self.scene)]
        self.motion = {}
        self.panel_step = None
        world = dungeon.c.npcs
        for step, mid in enumerate(PHASE_MAPS):
            if self.scene == mid:
                for slot in self._speakers(step):
                    world.points[slot]['story_priority'] = True
        if self.scene == 13838:
            for slot in ('9', '10'):
                # 回忆同一布点另有18、19两名原演出演员，使用实际开口的两人。
                world.points[slot]['story_steps'] = ()

    def _speakers(self, step):
        return {str(slot) for _, _, slot in LINES[step] if slot} | set(MOTION_CUES[step].values())

    def _panel(self):
        step = self.step
        if step == self.panel_step:
            return []
        counts = [0] * 32
        if self.scene == 13820:
            for slot in (2, 3):
                counts[slot-1] = int(step >= RETURN)
            for slot in (4, 5):
                counts[slot-1] = int(step >= MEMORY)
        else:
            counts[1] = int(step >= (DONE if self.scene == 13837 else TESTIMONY))
        packets = self._panel_packets(1, None if self.panel_step is None else 1, counts)
        self.panel_step = step
        return packets

    def start(self):
        packets = self._panel()
        if self.scene == 13820:
            packets += [self.cue(c) for c in (670700, 651430, 651435)]
            if self.step == RETURN:
                packets.append(self.cue(670684))
        elif self.scene == 13838:
            packets += [self.cue(c) for c in (671172, 649128, 649320)]
        else:
            packets += [self.cue(c) for c in (670719, 651430, 651435)]
        return packets

    def _relocate(self, step):
        from story_places import SCHOOL_SCENES

        d = self.d
        instances = d.c.instances
        spec = SCHOOL_SCENES[PHASE_MAPS[step]]
        target = transfer_location(tables()[1][spec.entrance])
        if step == CHAMBER:
            target.update(self.stage['memory_room'])
        token, context = instances._reservation(spec.plane, target, uuid4().bytes)
        context['origin'] = dict(d.context['origin'])
        cleanup = [*self.leave(), *instances._leave_designer()]
        return d.c.travel.change_instance(target, context, token, cleanup, replace_instance=True)

    def play_due(self):
        if self.lines and self.d.clock() >= self.next_line:
            lines = LINES[self.step]
            _, cue, _ = lines[len(lines)-len(self.lines)]
            slot = MOTION_CUES[self.step].get(cue)
            if slot:
                self.motion[slot] = SceneTracks(self.d, {slot: self.tracks[slot]}), self.d.clock()
        return super().play_due()

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == DONE:
            return d.c.instances._leave(f'shaolin-upheaval:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if (self.scene != PHASE_MAPS[step]
                or step == CHAMBER and d.context['location']['x'] != self.stage['memory_room']['x']):
            return self._relocate(step)
        if self.next_line:
            packets = self.play_due()
            if packets is None:
                self.advance()
                self.next_line = 0
                self.motion.clear()
                packets = self._panel()
                if step == APPROACH:
                    packets.append(self.cue(670684))
                return packets
            for track, started in self.motion.values():
                packets.extend(track.poll(d.clock() - started))
            return packets
        world = d.c.npcs
        if step in (APPROACH, RETURN):
            area = self.stage['scene_regions']['300004' if step == APPROACH else '300005']
            sample = world._refresh_native_position()
            if (not sample or sample['position'][3] != area['layer']
                    or not contains_row(area, sample['physical_position'])):
                return []
        actors = {slot: world.points[slot]['actor'] for slot in self._speakers(step)}
        if not set(actors.values()) <= world.visible:
            return []
        return self.dialogue([(delay, [self.cue(cue, actors[str(slot)] if slot else 0)])
                              for delay, cue, slot in LINES[step]])

    def leave(self):
        if self.scene == 13820:
            return [self.cue(670657), self.cue(648909)]
        if self.scene == 13838:
            return [self.cue(658548), self.cue(648909)]
        return [self.cue(648909)]
