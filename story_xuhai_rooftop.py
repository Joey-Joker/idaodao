"""徐海《酒逢知己》，原事件16101。"""
from hashlib import sha256
from math import radians

import entity_protocol as entity
from identity_fishing_regions import contains_row
from story_dialogue import SceneDialogue


ROOF, DRINK, DONE = range(3)


class MoonlitDrinking(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.roof = stage['roof']
        self.resuming_drink = self.step == DRINK
        self.panel_step = None
        self.props = []
        for slot,x,y,z,layer,direction in stage['props']:
            suffix = sha256(f'{dungeon.instance}:wine:{slot}'.encode()).digest()[:6]
            self.props.append(entity.InteractEntity(10106019,(3<<48)|int.from_bytes(suffix,'big'),
                slot,x,y,z,0,layer=layer,direction=radians(direction),name='花雕',
                owners=(dungeon.mall.actor,),disabled=True))

    def panels(self):
        previous = self.panel_step
        step = self.step
        if previous == step:
            return []
        self.panel_step = step
        return self._panel_packets(1 if step == ROOF else 2,
            None if previous is None else 1 if previous == ROOF else 2,
            [0,int(step >= DRINK),*([0]*30)])

    def start(self):
        return [*self.panels(),*(entity.build_enter(prop) for prop in self.props)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return [*self.panels(),*d.c.instances._leave(f'xuhai-rooftop:{d.instance}'.encode())]
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            self.next_line = 0
            return self.panels()
        sample = d._sample()
        if (not sample or sample[0][3] != self.roof['layer'] or abs(sample[0][2]-self.roof['z']) > 200
                or not contains_row(self.roof,sample[0][:3])):
            return []
        world = d.c.npcs
        yan, fu = (world.points[slot]['actor'] for slot in ('675','676'))
        if yan not in world.visible or fu not in world.visible:
            return []
        if self.step == ROOF:
            return self.dialogue([
                (1.8,[self.cue(1086),self.cue(2287),self.cue(2823,yan),self.cue(2827,fu)]),
                (4,[self.cue(2107,yan)]),(5.4,[self.cue(2636,yan)]),(0.6,[self.cue(2080,fu)]),
                (2.7,[self.cue(2086,yan)]),(1.5,[self.cue(2092,fu)]),(3.5,[self.cue(2096,yan)]),
                (0.6,[self.cue(2100,fu)]),(0.5,[self.cue(2256)]),(0,[self.cue(2333)]),
            ])
        if world.talking == fu and world.interaction_point(fu):
            setup = [self.cue(1086)] if self.resuming_drink else []
            return self.dialogue([
                (1.8,[*setup,self.cue(2132),self.cue(2287)]),(3,[self.cue(2115)]),
                (6.4,[self.cue(2124,yan),self.cue(2798,yan),self.cue(2802,fu)]),
                (1,[self.cue(2128,fu)]),(5.8,[self.cue(2148,yan)]),
                (4,[self.cue(2152),self.cue(2812,yan),self.cue(2816,fu)]),
                (0.7,[self.cue(2158,fu)]),(3,[self.cue(2577)]),
            ])
        return []

    def leave(self):
        return [self.cue(2302 if self.step == DONE else 1364),
                *(entity.build_leave(prop.actor) for prop in self.props)]
