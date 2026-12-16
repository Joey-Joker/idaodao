"""横霞屿的安魂曲与长明灯。"""
import entity_protocol as wire
from story_collection import CollectingDialogue, StoryObject


class HengxiaFarewell(CollectingDialogue):
    panel_slots = (2,3)
    objects = {1:StoryObject(40002,10120009,'点灯',(160079,339723,9980),270,900201,3000,200)}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        self.panel_step = None
        # 木船按原机关模板出现，原表不可采集。
        self.boat = self.create_entity(StoryObject(40003,10120018,'木船',(160295,339809,9958),292,900201,3000,200))

    def start(self):
        return [*self._sync_panel(step=min(self.step,2)),self.cue(649226),self.cue(649231),wire.build_enter(self.boat)]

    def listening(self):
        sample = self.d._sample()
        if not sample:
            return False
        x,y,z,layer = sample[0]
        return layer==0 and abs(z-10068)<=200 and (x-160169)**2+(y-340463)**2<=800**2

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==self.spec.done:
            return d.c.instances._leave(f'yihua-hengxia:{d.instance}'.encode())
        alive = d.store.state.powers[0][0]>0
        if self.step==1:
            return self.collect() if alive or self.entity else []
        near = alive and self.listening()
        if self.step==0 and not near:
            if not self.next_line:
                return []
            self.lines = []
            self.next_line = 0
            return [self.cue(649464)]
        if not alive:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            self.next_line = 0
            return self._sync_panel(step=min(self.step,2))
        world = d.c.npcs
        actor = world.points['11']['actor']
        if actor not in world.visible:
            return []
        # 原安魂曲字幕12秒，自白2秒，ChatTable 35065及35066的原气泡时长。
        if self.step==0:
            sequence = ((0,(651431,651538,649396)),(0,(649242,651454)),
                        (12,(649407,649336,651534)),(0,(649464,)))
        else:
            sequence = ((0,(649471,649434)),(2,(649439,)),(6.112,(649443,)),
                        (12.19,(649446,)),(5,(651424,)),(0,(649457,)))
        return self.dialogue([(duration,[self.cue(cue,actor) for cue in cues]) for duration,cues in sequence])

    def collection_finished(self,step):
        return self._sync_panel()

    def leave(self):
        return [*super().leave(),wire.build_leave(self.boat.actor),self.cue(648909)]
