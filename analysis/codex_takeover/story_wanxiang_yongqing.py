"""第62回《山门永清》：原11名辽军实战、孔清瑟原菜单与持久检查点。"""
from copy import deepcopy
import json
from math import radians
from pathlib import Path

from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue


MAP, QUEST, EVENT = 521729, 17207, 18757
CONTINUE = 1014045402
DATA = json.loads((Path(__file__).parent/'static/wanxiang_62/yongqing_scene.json').read_text('utf8'))
STAGE = DATA['stage']
BATTLE, QUESTION, DONE = 0, (1 << len(DATA['combat']))-1, STAGE['scene_done']
ALL_DEFEATED = QUESTION


class WanxiangYongqing(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (), stage=STAGE)
        rows = []
        for source in DATA['combat']:
            attrs = DATA['npcs'][str(source['template'])]['attributes']
            rows.append(dict(boss_id=source['slot'], template_id=source['template'],
                             name=attrs['szName'], level=int(attrs['nLevel']),
                             max_hp=int(attrs['nMAX_HP']), skills=[],
                             position={k:source[k] for k in ('x','y','layer')},
                             heading=radians(source['direction']),
                             original_definition=dict(attributes=attrs)))
        self.waves[BATTLE] = rows
        for slot in (4, 5, 6, 7):
            dungeon.c.npcs.points[str(slot)]['wanxiang_steps'] = range(QUESTION)
        dungeon.c.npcs.points['19']['wanxiang_steps'] = (QUESTION,)

    @property
    def step(self):
        return self.d.store.state.story_opening['wanxiang']['bits']

    def defeated(self, row, slot):
        raise ValueError('山门永清只能由实际致命技能伤害事务推进')

    def prepare_death(self, proposed, node):
        d = self.d
        current, target = d.context, proposed.travel['instance']
        row = proposed.story_opening['wanxiang']
        actor = node['actor']
        enemy = next(((i, source) for i, source in enumerate(DATA['combat'])
                      if source['slot'] == node['row']['boss_id']), None)
        if enemy is None:
            raise ValueError('山门永清击败目标不是原11名辽军')
        index, source = enemy
        mark = 1 << index
        if (not d.active() or d.store.state.travel['pending']
                or (current['map_id'], current['plane_id']) != (MAP, MAP)
                or (target['map_id'], target['plane_id']) != (MAP, MAP)
                or target['id'] != current['id'] or target['phase'] != 'active'
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST or row['quest'] != QUEST
                or self.step >= QUESTION or row['bits'] >= QUESTION
                or row['bits'] & self.step != self.step or row['bits'] & mark
                or d.dungeon_units.get(actor) is not node
                or node['row']['template_id'] != source['template']
                or current['hp'][str(actor)][0] <= 0 or node['hp'][0] <= 0
                or target['hp'][str(actor)] != [0, node['hp'][1]]
                or actor in current['dead'] or actor not in target['dead']):
            raise ValueError('山门永清击败提案缺少当前辽军的致命技能伤害事务')
        # 范围技能的一次事务可以依次登记多个死亡，不要求提案等于旧掩码。
        row['bits'] |= mark

    def panel_packets(self):
        step = self.step
        section = 1 if step < QUESTION else 2
        current = section, step
        if self.panel == current:
            return []
        previous, self.panel = self.panel, current
        counts = [0]*32
        counts[0] = step.bit_count() if step < QUESTION else len(DATA['combat'])
        counts[2] = int(step == DONE)
        remaining = [row for i, row in enumerate(self.waves[BATTLE]) if not step & (1 << i)]
        return [*self._panel_packets(section, previous[0] if previous else None, counts),
                self.d._camp(remaining if step < QUESTION else ())]

    def start(self):
        if self.step == DONE:
            return []
        hint = '击退来犯的辽军，守护永清池。' if self.step < QUESTION else '询问孔清瑟情势如何。'
        return [*self.panel_packets(), self.cue(789235), self.cue(789240), self.cue(797697),
                build_system_chat('【山门永清】'+hint, server_time=int(self.d.store.wall_clock()))]

    def choose(self, req):
        d, world = self.d, self.d.c.npcs
        actor, function = req['npc'], req['function_id']
        point = world.interaction_point(actor)
        if (function != CONTINUE or self.step != QUESTION or not d.active()
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST
                or d.store.state.travel['pending'] or d.store.state.powers[0][0] <= 0
                or req['params'] or world.talking != actor or not point
                or (point['instance_id'], point['template_id']) != (19, 10140454)):
            return [build_npc_function_response(actor, function, error=-1)]
        state = deepcopy(d.store.state)
        state.story_opening['wanxiang']['bits'] = DONE
        state.travel['instance']['phase'] = 'complete'
        d.store._commit(state)
        world.talking = None
        return [build_npc_function_response(actor, function, error=0),
                build_npc_leave_talk(actor), *self.panel_packets()]

    def poll(self):
        d, step = self.d, self.step
        if (not d.active() or d.store.state.travel['pending']
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST):
            return []
        if step == DONE:
            return d.c.instances._leave(f'wanxiang-yongqing:{d.instance}'.encode())
        sample = d._sample()
        if sample and d.checkpoint is None:
            d.checkpoint = tuple(round(value) for value in sample[0])
        if d.store.state.powers[0][0] <= 0:
            from native_dungeon_runtime import DungeonRuntime
            return DungeonRuntime.poll_replies(d)
        return [*self.panel_packets(), *self.combat_packets(BATTLE if step < QUESTION else None)]

    def leave(self):
        return [self.cue(799443), self.cue(789308)]
