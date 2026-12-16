"""天泪幻境使用原场景切换和逐个花影的进度。"""
from copy import deepcopy
from math import dist
from uuid import uuid4

import entity_protocol as wire
from identity_fishing_regions import contains_row
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue


def at_dream_landing(dungeon,stage):
    current = dungeon.context['location']
    xy = current['x'],current['y']
    dream,room = stage['dream_landing'],stage['room']
    return dist(xy,(dream['x'],dream['y'])) < dist(xy,(room['x'],room['y']))


def change_view(dungeon,landing,fade,depart):
    instances = dungeon.c.instances
    target = dict(dungeon.context['location'],x=landing['x'],y=landing['y'],z=0,layer=landing['layer'])
    token,context = instances._reservation(dungeon.context['plane_id'],target,uuid4().bytes)
    context['origin'] = dict(dungeon.context['origin'])
    packets = [fade,*instances._leave_designer(),*depart]
    return dungeon.c.travel.change_instance(target,context,token,packets,replace_instance=True)


def within(area,position):
    return position[3] == area['layer'] and contains_row(area,position[:3])


class FlowerDream(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.incense = self.create_entity(StoryObject(**self.stage['incense']))
        self.flowers = [(row['area'],self.create_entity(StoryObject(**row['object']))) for row in self.stage['flowers']]

    def flower_packets(self,visible):
        packets = []
        for i,(_,flower) in enumerate(self.flowers):
            if (self.step-self.flower_start) & (1 << i):
                continue
            if visible:
                packets.extend((wire.build_enter(flower),self.cue(self.show_flower[i])))
            else:
                packets.extend((self.cue(self.hide_flower[i]),wire.build_leave(flower.actor)))
        return packets

    def gather(self):
        sample = self.d._sample()
        if sample is None:
            return []
        for i,(area,flower) in enumerate(self.flowers):
            mask = 1 << i
            if (self.step-self.flower_start) & mask or not within(area,sample[0]):
                continue
            state = deepcopy(self.d.store.state)
            state.story_opening['bits'] += mask
            self.d.store._commit(state)
            return [self.cue(self.hide_flower[i]),wire.build_leave(flower.actor),*self.panel_packets()]
        return []
