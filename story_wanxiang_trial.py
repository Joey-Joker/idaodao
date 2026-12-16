"""第61回《真假难辨》：东君台会合、询问秘笈与参玄议事。"""
from copy import deepcopy
import json
from pathlib import Path

from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import SceneTracks, WaveDialogue
from story_tianlei_dream import within


MAP, QUEST, EVENT = 521726, 17203, 18754
APPROACH, GREETING, QUESTION, COUNCIL, DONE = range(5)
CONTINUE = 1014042804
DATA = json.loads((Path(__file__).parent / 'static/wanxiang_61/trial_scene.json').read_text('utf8'))
STAGE = DATA['stage']
ROUTES = {4: 90007, 5: 90006, 6: 90004, 7: 90005}
GREETING_LINES = ((8, 693779, 4), (6, 789322, 0))
COUNCIL_LINES = (
    (0, 799244, 6), (8, 799343, 0), (0, 799257, 0),
    (0, 799254, 4), (3, 799345, 0), (0, 799323, 0),
    (0, 799261, 7), (14, 799347, 0), (0, 799327, 0),
    (0, 799265, 6), (4, 799349, 0), (5, 799272, 0),
    (0, 799330, 0), (0, 799279, 5), (7, 799351, 0),
    (0, 799286, 4), (9, 799353, 0), (0, 799333, 0),
    (0, 799290, 4), (10, 799355, 0), (0, 799337, 0),
    (5, 799314, 0), (0, 799317, 0),
)


class WanxiangTrial(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (), stage=STAGE)
        self.approach = None
        self.approach_started = None
        if self.step >= GREETING:
            world = dungeon.c.npcs
            for slot, route in ROUTES.items():
                end = self.stage['tracks'][str(route)][-1]
                point = world.points[str(slot)]
                point.update(x=end[0], y=end[1], layer=end[3],
                             position=dict(zip(('x', 'y', 'z'), end[:3])))
                if str(slot) in world.height_details:
                    height = world.height_details[str(slot)]
                    wire_z = round(end[2] / height['z_factor'])
                    height.update(physical_z=end[2], wire_z=wire_z)
                    world.heights[str(slot)] = wire_z

    @property
    def step(self):
        return self.d.store.state.story_opening['wanxiang']['bits']

    def advance(self):
        state = deepcopy(self.d.store.state)
        state.story_opening['wanxiang']['bits'] += 1
        if state.story_opening['wanxiang']['bits'] == DONE:
            state.travel['instance']['phase'] = 'complete'
        self.d.store._commit(state)
        self.next_line = 0
        self.d.c.npcs.talking = None

    def panel_packets(self):
        counts = [0] * 32
        counts[0] = int(self.step >= GREETING)
        counts[1] = int(self.step >= QUESTION)
        counts[2] = int(self.step == DONE)
        section = 1 if self.step == APPROACH else 2 if self.step == GREETING else 3
        previous, self.panel = self.panel, section
        return self._panel_packets(section, previous, counts)

    def hint(self):
        text = ('前往东君台，与众人会合。' if self.step == APPROACH
                else '听裴瑜询问来意。' if self.step == GREETING
                else '与裴瑜交谈，询问真假秘笈。' if self.step == QUESTION
                else '听众人议定参玄之事。')
        return [build_system_chat('【真假难辨】' + text,
                                  server_time=int(self.d.store.wall_clock()))]

    def start(self):
        if self.step == DONE:
            return []
        return [*self.panel_packets(), self.cue(797905), self.cue(797688),
                self.cue(797697), *self.hint()]

    def choose(self, req):
        d, world = self.d, self.d.c.npcs
        actor, function = req['npc'], req['function_id']
        point = world.interaction_point(actor)
        if (function != CONTINUE or self.step != QUESTION or self.next_line
                or not d.active() or d.store.state.story_opening['wanxiang']['quest'] != QUEST
                or req['params'] or d.store.state.travel['pending']
                or d.store.state.powers[0][0] <= 0 or world.talking != actor
                or not point or (point['instance_id'], point['template_id']) != (4, 10140428)):
            return [build_npc_function_response(actor, function, error=-1)]
        self.advance()
        return [build_npc_function_response(actor, function, error=0),
                build_npc_leave_talk(actor), *self.panel_packets(), *self.hint()]

    def poll(self):
        d, step = self.d, self.step
        if (not d.active() or d.store.state.travel['pending']
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST):
            return []
        if step == DONE:
            return d.c.instances._leave(f'wanxiang-trial:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            self.advance()
            return [*self.panel_packets(), *(self.hint() if self.step != DONE else [])]
        if step == APPROACH:
            if self.approach is None:
                sample = d._sample()
                if not sample or not within(self.stage['areas']['300004'], sample[0]):
                    return []
                world = d.c.npcs
                if not {world.points[str(slot)]['actor'] for slot in ROUTES} <= world.visible:
                    return []
                self.approach = SceneTracks(d, {str(slot): self.stage['tracks'][str(route)]
                                               for slot, route in ROUTES.items()})
                self.approach_started = d.clock()
            elapsed = d.clock() - self.approach_started
            packets = self.approach.poll(elapsed)
            if elapsed >= max(times[-1] for times in self.approach.times.values()):
                self.advance()
                packets.extend(self.panel_packets())
                packets.extend(self.hint())
            return packets
        if step == GREETING:
            return self.begin_lines(GREETING_LINES, {})
        if step == COUNCIL:
            return self.begin_lines(COUNCIL_LINES, {})
        return []

    def leave(self):
        return [self.cue(799317), self.cue(652744)]
