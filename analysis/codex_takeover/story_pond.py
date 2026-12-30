"""少林事件18509。两处机关沿用原 EntityTable 的模板、距离、技能与采集时间。"""
from native_system_chat import build_system_chat
from story_collection import CollectingDialogue, StoryObject
from story_places import POND


HINTS = ('询问池边的鉴心。','从鉴心身边的锦鲤桶捞起锦鲤。','到池边放生锦鲤。','回去听鉴心师兄教诲。')


class FishPond(CollectingDialogue):
    panel_slots = (2, 3, 4, 5)
    objects = {
        1: StoryObject(40008,12000001,'锦鲤桶',(105651,144265,51999),180,900202,3000,200),
        2: StoryObject(40006,12000007,'放生锦鲤',(104747,144270,51999),270,900201,1000,200),
    }

    def __init__(self, dungeon):
        super().__init__(dungeon,POND)
        self.final_talk = False
        self.panel_step = None

    def start(self):
        return [*self._sync_panel(), self.cue(649128), self.hint()]

    def hint(self):
        return build_system_chat('【放生池边】'+HINTS[self.step],server_time=int(self.d.store.wall_clock()))

    def poll(self):
        d = self.d
        world = d.c.npcs
        step = self.step
        if d.store.state.travel['pending']:
            return []
        due = self.play_due()
        if due is not None:
            return due
        packets = []
        if self.final_talk:
            self.advance()
            self.final_talk = False
            step = self.step
            packets.extend(self._sync_panel())
        if step == POND.done:
            return [*packets, *d.c.instances._leave(b'pond-return:'+str(d.instance).encode())]
        if d.store.state.powers[0][0] <= 0:
            return self.cancel()
        if step in (0,3):
            point = world.interaction_point(world.talking) if world.talking else None
            if not point or (point['template_id'],point['instance_id']) != (20130033,6):
                return []
            actor = point['actor']
            if step == 0:
                self.advance()
                # 两句玩家语音取自 Common Lua，师兄的气泡时长取自原 Chat 表。
                return [*self._sync_panel(), *self.dialogue(((4,[self.cue(649137),self.cue(649174)]),
                    (10.776,[self.cue(649175,actor)]),(2,[self.cue(649176)]),
                    (6.148,[self.cue(657364,actor)]),(0,[self.cue(657316),self.hint()])))]
            self.final_talk = True
            return self.dialogue(((6.418,[self.cue(657414),self.cue(657367,actor),self.cue(657378,actor)]),
                                  (5,[self.cue(657426)])))
        return self.collect()

    def collection_finished(self,step):
        packets = self._sync_panel()
        if step == 1:
            return [*packets, self.hint()]
        return [*packets, *self.dialogue(((10,[self.cue(657462),self.cue(651507),self.cue(651465)]),
                                         (0,[self.cue(657458),self.hint()])))]

    def leave(self):
        return [*super().leave(),self.cue(657458),self.cue(648909)]
