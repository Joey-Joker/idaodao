"""九华血衣楼禁地与嘉荫镇辞别。"""
from math import dist

from identity_fishing_regions import contains_row
from story_dialogue import SceneDialogue, SceneTracks


RENDEZVOUS, FOLLOW, INFILTRATION_MOVIE, INFILTRATION_DONE = range(4)
MEET, DEPART, FAREWELL_DONE = range(3)
INFILTRATION_MARKER = (211230,40398,15138)  # 原面板导航400999
INFILTRATION_SECONDS = 178  # 字幕721在167秒开始，显示11秒。
FAREWELL_LINES = (
    (5,1456,0),(0.503,1052,964),(2.314,1058,965),(0.53,1064,964),
    (7,1082,0),(0.598,1070,964),(3,1462,0),(0.562,1076,964),
    (7,1468,0),(3,1319,0),(3.697,1474,965),(0.503,1325,964),(3,1339,0),
)


def reentry(stage, step):
    if stage['targets'][0]['target'] == 12116 and step == INFILTRATION_MOVIE:
        return (*INFILTRATION_MARKER[:2], 0)
    area = stage['entrance_area']
    return area['x'],area['y'],area['layer']


class BloodTowerInfiltration(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_opening import SHARED_STAGES

        routes = SHARED_STAGES[str(spec.quest)]['routes']
        self.guide = SceneTracks(dungeon, {'984':routes['90196']})
        self.guard = SceneTracks(dungeon, {'986':routes['90197']})
        self.started = None
        self.panel_step = None
        if self.step == INFILTRATION_MOVIE:
            self.guide.poll(self.guide.times['984'][-1])

    def start(self):
        step = self.step
        if self.panel_step == step:
            return []
        previous = self.panel_step
        self.panel_step = step
        section = 1 if step == RENDEZVOUS else 2
        previous_section = None if previous is None else 1 if previous == RENDEZVOUS else 2
        return self._panel_packets(section, previous_section,
            [int(step >= FOLLOW), int(step == INFILTRATION_DONE), *([0]*30)])

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == INFILTRATION_DONE:
            return [*self.start(),*d.c.instances._leave(f'blood-tower-infiltration:{d.instance}'.encode())]
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            self.next_line = 0
            return self.start()
        world = d.c.npcs
        actor = world.points['984']['actor']
        if step == RENDEZVOUS:
            if world.talking == actor and world.interaction_point(actor):
                return self.dialogue([(2,[self.cue(16167,actor)]),(3,[self.cue(15416)])])
            return []
        if step == FOLLOW:
            if self.started is None:
                self.started = d.clock()
            elapsed = d.clock() - self.started
            packets = [*self.guide.poll(elapsed),*self.guard.poll(elapsed)]
            sample = d._sample()
            if (elapsed >= self.guide.times['984'][-1] and sample and sample[0][3] == 0
                    and dist(sample[0][:3],INFILTRATION_MARKER) <= 1000):
                self.advance()
            return packets
        return self.dialogue([
            (0.2,[self.cue(16345)]),(1.8,[self.cue(16349),self.cue(16365)]),
            (INFILTRATION_SECONDS,[self.cue(16459),self.cue(16466),self.cue(16377)]),
            (0.5,[self.cue(16385)]),(3,[self.cue(16397)]),
        ])

    def leave(self):
        return [self.cue(16445)]


class JiayinFarewell(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.area = stage['scene_area']
        routes = stage['routes']
        self.departure = SceneTracks(dungeon, {'964':routes['90192'],'965':routes['90191']})
        self.started = None
        self.panel_step = None
        dungeon.c.npcs.points['1007']['story_steps'] = ()

    def start(self):
        done = self.step == FAREWELL_DONE
        if self.panel_step == done:
            return []
        previous = self.panel_step
        self.panel_step = done
        packets = self._panel_packets(1, None if previous is None else 1,[int(done), *([0]*31)])
        if previous is None and self.step == MEET:
            packets.append(self.cue(1439))
        return packets

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == FAREWELL_DONE:
            return [*self.start(),*d.c.instances._leave(f'jiayin-farewell:{d.instance}'.encode())]
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            self.next_line = 0
        if self.step == MEET:
            sample = d._sample()
            world = d.c.npcs
            actors = {slot:world.points[str(slot)]['actor'] for slot in (964,965)}
            if (sample and sample[0][3] == self.area['layer'] and abs(sample[0][2]-self.area['z']) <= 400
                    and contains_row(self.area,sample[0][:3]) and set(actors.values()) <= world.visible):
                lines = [(duration,[self.cue(code,actors.get(slot,0))]) for duration,code,slot in FAREWELL_LINES]
                return self.dialogue(lines)
            return []
        packets = []
        if self.started is None:
            self.started = d.clock()
            packets.append(self.cue(1481))
        elapsed = d.clock() - self.started
        packets.extend(self.departure.poll(elapsed))
        if elapsed >= max(5,*(times[-1] for times in self.departure.times.values())):
            self.advance()
            packets.extend(self.start())
        return packets

    def leave(self):
        return [self.cue(768)]
