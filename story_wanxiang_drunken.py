"""万象《醉翁之意》：实战击败姜醉侯后，按原菜单逐人询问。"""
from copy import deepcopy
import json
from math import radians
from pathlib import Path

from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue


DATA = json.loads((Path(__file__).parent / 'static/wanxiang_61/drunken_scene.json').read_text('utf8'))
STAGE = DATA['stage']
MAP, QUEST, EVENT = 521725, 17202, 18753
INTRO, DUEL, SOBER, CONFRONT, YUN, JIANG, DEPART, QU, EPILOGUE, DONE = range(10)
ANSWERS = {1014041203: (YUN, 17, 10140412),
           1014041301: (JIANG, 11, 10140413),
           1014041403: (QU, 12, 10140414)}
INTRO_LINES = ((0,797697,0), (0,797907,0), (7,798907,9), (4,798061,0),
               (0,799241,0), (15,798911,9), (0,796331,0))
CONFRONT_LINES = (
    (0,797992,0), (0,798938,0), (3,797999,10), (12,798946,9),
    (14,798949,10), (0,799250,0), (5,798952,0), (0,799257,0),
    (16,798956,9), (0,799254,0), (3,798959,8), (0,799261,0),
    (7,798962,8), (0,798970,0),
)


class WanxiangDrunken(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (), stage=STAGE)
        source = DATA['combat']
        attrs = DATA['npcs'][str(source['template'])]['attributes']
        enemy = dict(boss_id=source['slot'], template_id=source['template'],
                     name=attrs['szName'], level=int(attrs['nLevel']),
                     max_hp=int(attrs['nMAX_HP']), skills=[],
                     position={key: source[key] for key in ('x', 'y', 'layer')},
                     heading=radians(source['direction']),
                     original_definition=dict(attributes=attrs))
        self.waves = {DUEL: [enemy]}
        steps = {4:range(QU), 5:range(QU), 7:(INTRO, DUEL), 8:(CONFRONT,),
                 9:(INTRO, SOBER, CONFRONT), 10:(SOBER, CONFRONT, YUN, JIANG, DEPART),
                 11:(YUN, JIANG, DEPART), 12:(QU, EPILOGUE),
                 13:range(QU), 14:range(QU), 15:range(QU), 16:range(QU), 17:(YUN, JIANG)}
        for slot, allowed in steps.items():
            dungeon.c.npcs.points[str(slot)]['wanxiang_steps'] = allowed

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

    def defeated(self, row, slot):
        raise ValueError('醉翁之意只能由实际致命技能伤害的HP提案推进')

    def prepare_death(self, proposed, node):
        """由共享伤害事务调用；HP、技能收据和剧情进度须在同次提交。"""
        d = self.d
        current, target = d.context, proposed.travel['instance']
        actor = node['actor']
        row = proposed.story_opening['wanxiang']
        if (not d.active() or d.store.state.travel['pending']
                or (current['map_id'], current['plane_id']) != (MAP, MAP)
                or target['id'] != current['id'] or target['phase'] != 'active'
                or row['quest'] != QUEST or row['bits'] != DUEL or self.step != DUEL
                or d.dungeon_units.get(actor) is not node
                or (node['row']['boss_id'], node['row']['template_id']) != (6, 10140410)
                or current['hp'][str(actor)][0] <= 0 or node['hp'][0] <= 0
                or target['hp'][str(actor)] != [0, node['hp'][1]]
                or not current['casts']):
            raise ValueError('醉翁之意击败提案缺少当前姜醉侯的致命技能伤害')
        row['bits'] = SOBER

    def panel_packets(self):
        step = self.step
        counts = [0] * 32
        for slot, boundary in enumerate((SOBER, JIANG, DEPART, DONE)):
            counts[slot] = int(step >= boundary)
        section = 1 if step < YUN else 2 if step == YUN else 3 if step == JIANG else 4
        previous, self.panel = self.panel, section
        return [*self._panel_packets(section, previous, counts),
                self.d._camp(self.waves[DUEL] if step == DUEL else ())]

    def hint(self):
        text = ('让醉酒闹事的道人冷静下来。' if self.step < YUN else
                '询问云中君缘由。' if self.step == YUN else
                '询问姜醉侯昨晚之事。' if self.step == JIANG else
                '询问曲无忆接下来的打算。')
        return [build_system_chat('【醉翁之意】' + text,
                                  server_time=int(self.d.store.wall_clock()))]

    def start(self):
        if self.step == DONE:
            return []
        return [*self.panel_packets(), self.cue(789235), self.cue(789240), *self.hint()]

    def choose(self, req):
        d = self.d
        actor, function = req['npc'], req['function_id']
        expected = ANSWERS.get(function)
        world = d.c.npcs
        point = world.interaction_point(actor)
        if (expected is None or self.step != expected[0] or self.next_line
                or not d.active() or d.store.state.travel['pending']
                or d.store.state.powers[0][0] <= 0 or req['params']
                or world.talking != actor or not point
                or (point['instance_id'], point['template_id']) != expected[1:]):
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
            return d.c.instances._leave(f'wanxiang-drunken:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            self.advance()
            return self.panel_packets()
        if step == DUEL:
            return [*self.combat_packets(DUEL), *self.counterattack(293823)]
        if step == SOBER:
            return [*self.combat_packets(None),
                    *self.begin_lines(((0,797983,0),), {})]
        if step == INTRO:
            return self.begin_lines(INTRO_LINES, {})
        if step == CONFRONT:
            return self.begin_lines(CONFRONT_LINES, {798959: {8:90004}})
        if step == DEPART:
            return self.begin_lines(((0,796331,0),), {796331:{11:90006, 10:90005}})
        if step == EPILOGUE:
            return self.begin_lines(((7,799213,0), (5,799224,12)), {})
        return []

    def leave(self):
        return [self.cue(796331), self.cue(789308)]
