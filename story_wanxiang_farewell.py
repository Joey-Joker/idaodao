"""东越《姐妹情深》，原事件16009。"""
from math import hypot
from uuid import uuid4

from story_dialogue import SceneDialogue


MOVIE, FAREWELL, DONE = range(3)
GRAVE = (317194, 107464, 0)
MOVIE_SECONDS = 120
FAREWELL_CUES = (
    (12,277587,55254), (1.8,275872,0), (1.8,277590,0),
    (8.8,5430,0), (5.3,5437,55254), (5.6,5440,0),
    (4.3,277557,55254), (.7,277559,55255), (3.5,275718,55255),
    (2.2,277564,55254), (6,277566,55255), (2.7,277568,55255),
    (7,275735,55255), (4.7,277571,55255), (8.5,275728,0),
    (6.6,277573,55255), (0,275864,55255), (1,277575,55254),
    (1.4,277578,55255), (2,277580,55254), (3.3,277583,55255),
    (4,275934,0),
)


class WanxiangFarewell(SceneDialogue):
    def start(self):
        counts = [0]*32
        counts[9] = int(self.step == DONE)
        packets = self._panel_packets(1,None,counts)
        if self.step == MOVIE:
            packets.extend(self.dialogue([
                (1.8,[self.cue(i) for i in (275878,275883,275887,275890)]),
                (MOVIE_SECONDS,[self.cue(275901)]),
            ]))
        return packets

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'wanxiang-farewell:{d.instance}'.encode())
        if self.lines or self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            self.advance()
            self.next_line = 0
            if self.step == DONE:
                counts = [0]*32
                counts[9] = 1
                return self._panel_packets(1,1,counts)
        x,y,layer = GRAVE
        target = d.context['location']
        if (target['x'],target['y'],target['layer']) != GRAVE:
            target = dict(target,x=x,y=y,z=0,layer=layer)
            return d.c.travel.change_instance(
                target,dict(d.context,location=target),uuid4().hex+uuid4().hex,
                [self.cue(275906),self.cue(5362)],replace_instance=True)
        sample = d._sample()
        if not sample:
            return []
        px,py,_,actual_layer = sample[0]
        if actual_layer != layer or hypot(px-x,py-y) >= 300:
            return []
        world = d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for slot in (55254,55255)}
        if not set(actors.values()) <= world.visible:
            return []
        return self.dialogue([
            (0,[self.cue(i) for i in (275878,275906,5432)]),
            *((delay,[self.cue(cue,actors.get(slot,0))]) for delay,cue,slot in FAREWELL_CUES),
        ])

    def leave(self):
        if self.step == DONE:
            return [self.cue(275926)]
        if self.step == MOVIE:
            return [self.cue(275906),self.cue(5362)]
        return [self.cue(5362)]
