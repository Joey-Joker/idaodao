"""天雾岛《天雾遗民》，原事件 18604。"""
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks, WaveDialogue
from story_tianlei_dream import within


MEET, FOLLOW, FISH_FIRST, FISH_SECOND, FISH_THIRD, OFFER, FIGHT, ESCAPE, REGROUP, EXIT, DONE = range(11)
GATES = {MEET:'300002',FOLLOW:'300003',OFFER:'300005',REGROUP:'300005',EXIT:'300006'}
SECTIONS = (1,2,3,4,5,6,7,8,8,9,9)
LINES = {
    MEET:((.5,696728,0),(3,696744,0),(2.594,696750,2),(.5,696758,0),(0,697534,0),
          (1.5,699595,0),(3.282,699525,2),(0,699577,0),(3.1,699522,0),(5.868,699520,2),
          (1.5,699517,0),(2.968,699515,2),(3,699512,0),(8.693,699510,2),(3.676,699508,2),
          (6.5,699505,0),(6.282,699503,2),(.5,699640,0),(4.5,699499,0),(1.5,699497,2),
          (9.2,699494,0),(2.03,699492,2),(9,699489,0),(3.069,699487,2),(8,699484,0),
          (1.5,699481,2),(7.812,699479,2),(2,699476,0),(4.194,699474,2),(3.2,699471,0),
          (5.032,699469,2),(0,699625,0)),
    FOLLOW:((3,697646,0),(2.446,697652,3),(5,697656,0),(2.3,697660,0)),
    OFFER:((3.45,697698,3),(5.429,697701,3),(4.458,697709,3),(1.5,697713,3),
           (5.6,699344,0),(7.1,699343,0),(3.5,699340,0),(3.613,697732,3),(2,697736,3),
           (3.581,699599,3),(0,699603,3),(5,699377,0),(0,699313,0)),
    ESCAPE:((.5,699301,0),(1,699326,0),(4,699330,0),(3.1,699349,0)),
    REGROUP:((2.6,699358,0),(10,699362,2),(1.5,699366,0),(11.595,699370,2),
             (7,699374,0),(4.5,699381,0),(6,699385,0),(6,699407,0),
             (7.2,699553,0),(9.781,699414,2)),
}
MOVES = {MEET:{696750:{2:90002},699577:{2:90003}},OFFER:{699377:{2:90006}}}


def checkpoint(stage,step):
    if FISH_FIRST <= step <= FISH_THIRD:
        obj = stage['objects'][step-FISH_FIRST]
        return dict(x=obj['position'][0],y=obj['position'][1],layer=obj['layer'])
    area = '300002' if step <= FOLLOW else GATES.get(step,'300005')
    return stage['areas'][area]


class TianwuResidents(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(FIGHT,))
        self.objects = dict(zip(range(FISH_FIRST,FISH_THIRD+1),
                                (StoryObject(**row) for row in self.stage['objects']),strict=True))
        self.follow = None
        points = dungeon.c.npcs.points
        points['2']['story_steps'] = range(DONE)
        points['3']['story_steps'] = range(FOLLOW,FIGHT)
        points['4']['story_steps'] = (ESCAPE,)
        track = '90003' if self.step==FOLLOW else '90004' if self.step<OFFER+1 else '90006'
        if self.step>=FOLLOW:
            x,y,z,layer,*_ = self.stage['tracks'][track][-1]
            points['2'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        counts = [int(self.step>=FOLLOW),int(self.step>=FISH_FIRST),
                  int(self.step>FISH_THIRD),int(self.step>=FIGHT),
                  int(self.step>=ESCAPE),int(self.step==DONE)]
        return self.sync_wave_panel(SECTIONS[self.step],counts+[0]*26)

    def start(self):
        return [*self.panel_packets(),self.cue(699542),self.cue(699547),self.cue(697534)]

    def cancel(self):
        packets = super().cancel()
        return [*packets,self.cue(697682)] if packets else packets

    def collection_finished(self,step):
        return [self.cue(697689),*self.panel_packets()]

    def follow_azhu(self):
        d = self.d
        if self.follow is None:
            guide = d.c.npcs.points['2']
            if guide['actor'] not in d.c.npcs.visible:
                return [],False
            tail = self.stage['tracks']['90003'][-1]
            route = [tail,*self.stage['tracks']['90004']]
            self.follow = SceneTracks(d,{'2':route}),d.clock()
        track,started = self.follow
        elapsed = d.clock()-started
        return track.poll(elapsed),elapsed>=track.times['2'][-1]

    def poll(self,combat):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'tianwu-residents:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return [*packets,*self.cancel()]
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return [*packets,*self.counterattack(233401)]
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            return [*packets,*self.panel_packets()]
        if step in self.objects:
            action = self.cancel if d.c.movement.moving and self.finish_at is not None else self.collect
            return [*packets,*action()]
        if step==FOLLOW:
            motion,arrived = self.follow_azhu()
            packets.extend(motion)
            if not arrived:
                return packets
        if step in GATES:
            sample = d._sample()
            if sample is None or not within(self.stage['areas'][GATES[step]],sample[0]):
                return packets
            if step==EXIT:
                self.advance()
                return [*packets,*self.panel_packets()]
        return [*packets,*self.begin_lines(LINES[step],MOVES.get(step,{}))]

    def leave(self):
        return [*CollectingDialogue.leave(self),self.cue(699393),self.d._camp(())]
