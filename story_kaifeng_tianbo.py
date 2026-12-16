"""天波府《青龙所谋》，接续原事件16402。"""
from identity_fishing_regions import contains_row
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import SceneDialogue, ScenePath


HEAR, DISCUSS, DONE = range(3)
HISTORY_LEAF = 1011211806
INTERROGATION = (
    (5, 892, None), (1.1, 898, '319'), (3.4, 906, '336'),
    (7.8, 912, '319'), (2.1, 918, '336'), (3.4, 924, '319'),
    (.7, 930, '336'), (4.5, 936, '319'), (9.7, 942, '336'),
    (6.7, 948, '319'), (5.2, 954, '336'),
)


class TianboInquiry(SceneDialogue):
    panel_slots = (1, 2)

    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_opening import SHARED_STAGES

        self.stage = SHARED_STAGES['19814']
        self.panel_step = None
        self.escort = ScenePath(self, '336')
        world = dungeon.c.npcs
        for slot in ('319', '336'):
            world.points[slot]['story_steps'] = (HEAR,)
        world.points['1689']['story_steps'] = (DISCUSS,)
        self.started = False

    def start(self):
        return [*self._sync_panel(), self.cue(138), self.cue(132)]

    def choose(self, req):
        d = self.d
        world = d.c.npcs
        npc = req['npc']
        point = world.interaction_point(npc) if world.talking == npc else None
        if (self.step != DISCUSS or req['params'] or d.store.state.travel['pending']
                or d.store.state.powers[0][0] <= 0 or not point
                or (point['instance_id'], point['template_id']) != (1689, 10112118)):
            return [build_npc_function_response(npc, HISTORY_LEAF, error=-1)]
        self.advance()
        return [build_npc_function_response(npc, HISTORY_LEAF, error=0),
                build_npc_leave_talk(npc), *self._sync_panel()]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'tianbo-inquiry:{d.instance}'.encode())
        if self.step == DISCUSS or d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            self.advance()
            return self._sync_panel()

        world = d.c.npcs
        general = world.points['336']['actor']
        if not self.started:
            if not world.interaction_point(general):
                return []
            self.started = True
            return [self.cue(77)]
        if not self.escort.finished:
            return self.escort.poll(self.stage['escort'], advance=False)
        sample = world._refresh_native_position()
        courtyard = self.stage['courtyard']
        captive = world.points['319']['actor']
        if (not sample or sample['position'][3] != courtyard['layer']
                or not contains_row(courtyard, sample['physical_position'])
                or not {general, captive} <= world.visible):
            return []
        actors = {'336': general, '319': captive, None: 0}
        return [self.cue(886, captive), *self.dialogue([
            (delay, [self.cue(cue, actors[slot])]) for delay, cue, slot in INTERROGATION
        ])]

    def leave(self):
        return [self.cue(93), self.cue(1125)]
