"""雪衣楼《离弦之音》，原事件 18943 与剧情值 605 的交接。"""
from native_system_chat import build_system_chat
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view, within


(PREVIEW, MEET, BOX, CORE, LETTER, BROKEN, THREAD, REPAIR, SONG,
 PROPHECY, ELIXIR, DONE) = range(12)
GATES = {PREVIEW:'300004',MEET:'300005',SONG:'300009',PROPHECY:'300006',ELIXIR:'300008'}
NAMES = {PREVIEW:'沿雪衣楼内的走道往前',MEET:'上前拜见薛楼主',BOX:'打开木盒',
         LETTER:'查阅玄甲的书信',THREAD:'向薛桃询问制琴的丝线',REPAIR:'用丝线修复琴弦',
         SONG:'回到乐师身边听琴',PROPHECY:'听薛楼主说最后一颗琉璃芯的下落'}
LINES = {
    PREVIEW:((.5,770652,0),(9,792768,0),(.5,770660,0)),
    MEET:((0,792365,0),(.5,792410,0),(1,770682,0),(2,694727,9),(5,770686,0),
          (7,770689,9),(5,770693,0),(.5,791337,0),(5,770704,9),(3,770709,0),
          (5,770712,9),(1,769433,0),(7,792727,0),(.5,792723,0),
          (.5,792424,0),(6,770746,18),(2,770751,0),(.5,770671,0)),
    CORE:((0,763365,0),(1,792428,0),(1,792610,0),(0,792606,0),
          (7,788864,18),(11,788861,0),(2,789530,18),(.5,789524,0)),
    BROKEN:((1,781909,0),(0,792431,0),(4,788880,18),(2,788885,0),(3,788888,0),
            (2,792895,0),(.5,792939,0),(.5,792946,0),(2,792856,0),(.5,792949,0),
            (4,792864,10),(3,792869,0),(6,792873,10),(4,792878,0),
            (5,792882,15),(0,792887,0),(.5,792613,0),(5,792772,0),(.5,694692,0)),
    SONG:((1,792618,0),(1,792447,0),(5,789085,0),(.5,792560,0),
          (1,792803,0),(0,788504,0),(.5,792454,0),(2,789089,0),(4,789092,18),
          (10,789101,15),(3,789106,0),(13,789109,18),(0,792461,0),
          (8,789114,15),(6,789119,15),(.5,792573,0)),
    PROPHECY:((0,792666,0),(4,792672,0),(0,792669,0),(5,789285,15),(7,789290,15),
              (4,789295,0),(0,792472,0),(23,789298,0),(10,789308,15),(4,789313,0),
              (0,792476,0),(10,789597,15),(3,789602,0),(5,789317,15),(12,789592,15),
              (.5,792498,0),(4,792489,0),(13,792484,15),(3,792480,0),(0,792504,0),
              (13,789334,15),(2,789339,0),(9,789342,15),(9,789350,15),(1,771047,0)),
    ELIXIR:((.5,789609,0),(3,694360,23),(3,694363,31),(3,694371,31),
            (4,789443,0),(9,789446,23),(6,789451,0),(10,789454,23),(3,769386,0)),
}
MOVES = {
    MEET:{770712:{9:90015,10:90007,13:90008}},
    SONG:{789119:{13:90009,18:90010}},
    PROPHECY:{792666:{15:90011}},
}


def checkpoint(stage,step):
    if step in (BOX,LETTER,REPAIR):
        obj = stage['objects'][(BOX,LETTER,REPAIR).index(step)]
        return dict(x=obj['position'][0],y=obj['position'][1],layer=obj['layer'])
    if step==THREAD:
        return stage['thread']
    if step in (CORE,BROKEN):
        return stage['areas']['300005']
    return stage['areas'][GATES[step]]


class LixianStory(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.objects = dict(zip((BOX,LETTER,REPAIR),
                                (StoryObject(**row) for row in self.stage['objects']),strict=True))
        points = dungeon.c.npcs.points
        for slot,steps in {
            8:(PREVIEW,), 9:(MEET,), 10:(MEET,BROKEN), 11:(SONG,),
            12:(PREVIEW,), 13:(MEET,SONG), 15:range(BOX,ELIXIR), 16:(CORE,LETTER,BROKEN),
            17:(CORE,LETTER,BROKEN), 18:range(MEET,PROPHECY), 19:range(MEET,PROPHECY),
            20:(BOX,), 21:(THREAD,), 22:(PROPHECY,), 23:(ELIXIR,),
            27:(BROKEN,THREAD,REPAIR), 29:(SONG,), 31:(ELIXIR,),
        }.items():
            points[str(slot)]['story_steps'] = steps

    def hint(self):
        title = NAMES.get(self.step)
        if title is None:
            return []
        p = checkpoint(self.stage,self.step)
        text = f"【离弦之音】{title}（{round(p['x']/100)}，{round(p['y']/100)}）。"
        return [build_system_chat(text,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        packets = self._panel_packets(None,None,[0]*32)
        if self.step==PREVIEW:
            packets.extend((self.cue(792735),self.cue(792740),self.cue(792744),self.cue(792754)))
        elif self.step>=ELIXIR:
            packets.extend((self.cue(792740),self.cue(792744)))
        return [*packets,*self.hint()]

    def collection_finished(self,step):
        return self.hint()

    def at_elixir(self):
        p = self.d.context['location']
        land = self.stage['areas']['300008']
        return (p['x'],p['y'],p['layer']) == (land['x'],land['y'],land['layer'])

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'lixian:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return self.cancel()
        if step==ELIXIR and not self.at_elixir():
            return change_view(d,self.stage['areas']['300008'],self.cue(792509),(self.cue(652744),))
        if self.next_line:
            deadline = self.next_line
            due = self.play_due()
            if due is not None:
                return due
            self.next_line = deadline
            self.advance()
            self.next_line = 0
            return self.hint()
        if step in self.objects:
            return self.collect()
        if step==THREAD:
            world = d.c.npcs
            point = world.interaction_point(world.talking) if world.talking else None
            if point and point['instance_id']==21:
                self.advance()
                return self.hint()
            return []
        if step in GATES:
            sample = d._sample()
            if sample is None or not within(self.stage['areas'][GATES[step]],sample[0]):
                return []
        return self.begin_lines(LINES[step],MOVES.get(step,{}))

    def leave(self):
        return [*CollectingDialogue.leave(self),self.cue(792979),self.cue(652744)]
