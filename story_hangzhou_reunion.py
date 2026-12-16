"""《故友重逢》乐天楼的原对白、择鱼和席间演出。"""
from copy import deepcopy

import entity_protocol as wire
from native_system_chat import build_system_chat
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import within


MEET, CHOOSE, RETRY, CHOSEN, TABLE, DONE = range(6)
FISH_LINES = ((794570,690569),(794574,794458),(794578,794493))
MEETING = (
    (.5,798328,0),(3,694727,8),(3,784896,9),(0,798318,0),(10,798322,8),
    (4,784904,9),(5,784907,8),(.5,784898,0),(0,770886,0),(2,784950,0),
    (4,692267,9),(9,784926,8),(1,692264,0),(4,692270,8),(1,692273,0),
    (2,692276,9),(3,692279,0),(.5,770894,0),(6,784932,9),(3,784937,8),
    (2,784942,0),(8,784954,8),(0,798274,0),
)
FRESH = ((4,794574,8),(5,794458,0),(0,794594,0),(7,794590,0),
         (0,798389,8),(4,794586,8),(0,798338,8),(0,798652,0))
DINNER = ((0,798686,0),(.5,798406,0),(4,798678,0),(.5,798415,0),(3,798410,0))


def checkpoint(stage,step):
    if step==MEET:
        return stage['areas']['300004']
    if step==TABLE:
        return stage['areas']['300005']
    obj = stage['baskets'][0][1]
    return dict(x=obj['position'][0],y=obj['position'][1],layer=obj['layer'])


class HangzhouReunion(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.baskets = {}
        for slot in ('8','9'):
            dungeon.c.npcs.points[slot]['story_steps'] = range(TABLE)
        for slot in ('5','6','13'):
            dungeon.c.npcs.points[slot]['story_steps'] = (TABLE,)

    @property
    def collection_object(self):
        return self.baskets[self.entity.actor][0]

    def hint(self):
        step = self.step
        if step in (MEET,TABLE):
            label = '到楼下找沐摇光和苏小白' if step==MEET else '到前面等伙计上鱼羹'
            p = checkpoint(self.stage,step)
            label += f"（{round(p['x']/100)}，{round(p['y']/100)}）。"
        elif step in (CHOOSE,RETRY):
            label = '在三个鱼篓中选出最鲜的一条鱼。'
        else:
            return []
        return [build_system_chat('【故友重逢】'+label,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        return [*self._panel_packets(None,None,[0]*32),self.cue(793985),self.cue(793990),
                self.cue(794551),*self.hint()]

    def activate(self,selected):
        rid = next((rid for rid in selected if rid in self.baskets),None)
        if rid is None:
            return None
        if self.finish_at is not None and self.entity.actor!=rid:
            return [wire.build_activate_notify(rid,self.d.mall.actor,-1)]
        self.entity = self.baskets[rid][1]
        return super().activate(selected)

    def collect(self):
        d = self.d
        if not self.baskets:
            for i,row in enumerate(self.stage['baskets'][self.step-CHOOSE]):
                obj = StoryObject(**row)
                ent = self.create_entity(obj)
                self.baskets[ent.actor] = obj,ent,i
            return [wire.build_enter(ent) for _,ent,_ in self.baskets.values()]
        if self.finish_at is None:
            return []
        if not self.near() or d.store.state.powers[0][0]<=0:
            return self.cancel()
        if d.clock()<self.finish_at:
            return []
        rid = self.entity.actor
        choice = self.baskets[rid][2]
        step = CHOSEN if choice==1 else RETRY
        if self.step!=step:
            proposed = deepcopy(d.store.state)
            proposed.story_opening['bits'] = step
            d.store._commit(proposed)
        packets = [wire.build_collect_phase(self.collection_object.skill,d.mall.actor,rid,0x400),
                   wire.build_activate_notify(rid,d.mall.actor,0)]
        packets.extend(wire.build_leave(rid) for rid in self.baskets)
        self.baskets.clear()
        self.finish_at = self.entity = None
        if choice==1:
            return [*packets,*self.begin_lines(FRESH,{})]
        prompt,observe = FISH_LINES[choice]
        wrong = 794514 if choice==0 else 794519
        return [*packets,*self.begin_lines(((4,prompt,8),(5,observe,0),(3,wrong,0)),{})]

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'hangzhou-reunion:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return self.cancel()
        if self.next_line:
            deadline = self.next_line
            due = self.play_due()
            if due is not None:
                return due
            if step!=RETRY:
                self.next_line = deadline
                self.advance()
            self.next_line = 0
            return self.hint()
        if step in (CHOOSE,RETRY):
            return self.collect()
        if step==CHOSEN:
            return self.begin_lines(FRESH,{})
        sample = d._sample()
        if sample is None or not within(checkpoint(self.stage,step),sample[0]):
            return []
        return self.begin_lines(MEETING if step==MEET else DINNER,{})

    def leave(self):
        return [*self.cancel(),*(wire.build_leave(rid) for rid in self.baskets),self.cue(699289)]
