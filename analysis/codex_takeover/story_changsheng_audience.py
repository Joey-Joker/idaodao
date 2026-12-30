"""《求见宗主》的职业对白、九诀阵法及最后一颗琉璃芯。"""
from copy import deepcopy
from math import dist

from native_system_chat import build_system_chat
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import within


MEET, AUDIENCE, TRIAL = range(3)
PLATES = (8,9,10,11,12,13,14,15,17)
PLATE_RADIUS = 160
CORE = TRIAL + len(PLATES)
FAREWELL, DONE = range(CORE+1,CORE+3)
GATES = {MEET:'300008',AUDIENCE:'300005'}
HOME = {
    MEET:((.5,792498,0),(3,792363,0),(14,790883,5),(1,790889,0),
          (6,790894,5),(0,792501,0),(0,792520,0)),
    AUDIENCE:((1,791269,0),(0,791374,0),(1,791272,6),(4,791276,6),(.5,791483,0),
              (8,791280,0),(5,791283,6),(9,791287,0),(0,791393,0),
              (11,791290,6),(5,791294,0),(8,791297,0),(1,791300,6),
              (3,791304,0),(0,791404,0),(14,791307,6),(10,791311,6),(9,792346,6),
              (9,791315,0),(0,791415,0),(16,791318,6),(10,791322,0),
              (9,791325,6),(9,791329,0),(12,791332,6),(.5,791337,0),(5,792331,0)),
}
VISITOR = {
    MEET:((.5,792498,0),(3,792358,0),(5,790854,5),(3,790860,0),
          (15,790865,5),(1,790871,0),(6,790876,5),(0,792501,0),(0,792520,0)),
    AUDIENCE:((5,790112,0),(0,791193,0),(4,790116,6),(2,790128,0),
              (4,790122,6),(.5,791199,0),(8,790228,0),(5,790198,6),
              (9,790232,0),(0,784914,0),(11,790204,6),(5,790236,0),
              (7,790240,0),(1,790210,6),(4,790244,0),(0,792549,0),
              (16,790216,6),(10,790248,0),(12,790222,6),(3,790252,0),
              (0,791214,0),(14,790256,6),(10,790266,6),(9,792352,6),
              (6,790262,0),(9,790272,0),(0,791220,0),(16,790276,6),
              (10,790282,0),(9,790286,6),(9,790292,0),(12,790296,6),
              (.5,791438,0),(5,792335,0)),
}
MOVES = {792501:{5:90011,21:90009,22:90010},
         792520:{5:90012,21:90014,22:90013}}
CLOSING = ((.5,792302,0),(5,696799,6),(10,791127,6),(5,696814,0),
           (.5,792314,0),(3,692039,0))


def checkpoint(stage,step):
    if step < TRIAL:
        return stage['areas'][GATES[step]]
    if step < CORE:
        return stage['areas']['300005']
    obj = stage['core']
    return dict(x=obj['position'][0],y=obj['position'][1],layer=obj['layer'])


class ChangshengAudience(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.objects = {CORE:StoryObject(**self.stage['core'])}
        self.personal = HOME if dungeon.c.role['career']==12 else VISITOR
        self.occupied_plate = None
        points = dungeon.c.npcs.points
        for slot,steps in {4:(MEET,),5:(MEET,),6:(AUDIENCE,FAREWELL),7:(CORE,),
                           19:range(TRIAL,CORE+1),20:range(AUDIENCE,FAREWELL+1),
                           21:(MEET,),22:(MEET,)}.items():
            points[str(slot)]['story_steps'] = steps
        for slot in PLATES:
            points[str(slot)]['story_steps'] = range(TRIAL,FAREWELL+1)
        self.plates = [(slot,tuple(points[str(slot)]['position'][axis] for axis in ('x','y','z')),
                        points[str(slot)]['layer']) for slot in PLATES]

    def hint(self):
        step = self.step
        if step in GATES:
            name = '到主殿外找李璎' if step==MEET else '前往主殿拜见宗主'
            target = checkpoint(self.stage,step)
            text = f"{name}（{round(target['x']/100)}，{round(target['y']/100)}）。"
        elif TRIAL <= step < CORE:
            text = f'按长生九诀的顺序踩阵，已点亮 {step-TRIAL}/{len(PLATES)}。可向朱雀请教。'
        elif step==CORE:
            text = '阵法已解，拾取中央的琉璃芯。'
        else:
            return []
        return [build_system_chat('【求见宗主】'+text,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        return [*self._panel_packets(None,None,[0]*32),self.cue(789235),self.cue(789240),
                self.cue(792621),*self.hint()]

    def step_on_plate(self):
        d = self.d
        sample = d._sample()
        if sample is None:
            return []
        xyz = sample[0][:3]
        layer = sample[0][3]
        plate = next((slot for slot,center,plane_layer in self.plates
                      if layer==plane_layer and dist(xyz,center)<=PLATE_RADIUS),None)
        if plate==self.occupied_plate:
            return []
        if plate is None:
            self.occupied_plate = None
            return []
        if plate==PLATES[self.step-TRIAL]:
            self.advance()
            packets = [self.cue(779967)] if self.step==CORE else []
        else:
            if self.step!=TRIAL:
                proposed = deepcopy(d.store.state)
                proposed.story_opening['bits'] = TRIAL
                d.store._commit(proposed)
            packets = [self.cue(779431),self.cue(792339)]
        self.occupied_plate = plate
        return [*packets,*self.hint()]

    def collection_finished(self,step):
        return self.begin_lines(CLOSING,{})

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'changsheng-audience:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return self.cancel()
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self.hint()
        if TRIAL<=step<CORE:
            return self.step_on_plate()
        if step==CORE:
            return self.collect()
        if step==FAREWELL:
            return self.begin_lines(CLOSING,{})
        sample = d._sample()
        if sample is None or not within(self.stage['areas'][GATES[step]],sample[0]):
            return []
        return self.begin_lines(self.personal[step],MOVES if step==MEET else {})

    def leave(self):
        return [*CollectingDialogue.leave(self),self.cue(652744)]

