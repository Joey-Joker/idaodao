from identity_fishing_regions import contains_row
from native_system_chat import build_system_chat
from story_collection import CollectingDialogue, StoryObject
from story_places import WANXIANG, CHANGSHENG


# Common_14019259.lua 的两段对话。每行给出气泡或自述的秒数及同一镜头的回调。
WANXIANG_LINES = (
    ((3,(693763,788745)),(3,(693767,)),(15,(693931,)),(21,(694081,784847,789326)),
     (6,(789302,)),(16,(793003,693779)),(14,(789135,789318)),(3,(789322,)),
     (12,(793006,693783)),(3,(789333,)),(9,(793009,789336)),(4,(789341,)),(6,(789349,793029))),
    ((3,(693824,789205)),(3,(789409,)),(3,(789147,)),(18,(693832,)),(5,(693844,)),
     (6,(693836,)),(4,(693911,)),(22,(789413,789417,789429)),(6,(693914,)),(5,(693852,)),
     (10,(789374,793012)),(8,(789395,)),(5,(789386,)),(9,(793015,789391)),(3,(784898,789399))),
)


# Common_165627334.lua 与 Chat 表的原台词顺序和时长。
CHANGSHENG_LINES = (
    ((3,(788745,693763)),(3,(693767,)),(15,(693931,)),(16,(694081,694615,784847)),
     (15.5,(693779,789135)),(2,(693787,)),(13,(693783,)),(2,(693795,)),(5,(693799,)),
     (14,(693802,)),(4,(693806,)),(12,(789155,693809)),(5,(693813,))),
    ((1,(693824,789205)),(3,(789147,)),(9,(693832,)),(5,(693844,)),(9,(693836,)),
     (4,(693911,)),(10,(789177,789182)),(9,(789191,)),(10,(693914,)),(8,(784910,693852)),
     (3,(784898,693921))),
    ((3,(784914,693890)),(12,(693900,)),(13,(693904,)),(2,(693908,789311))),
)


class HallReport(CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        self.speaking = False
        self.panel_step = None
        if spec == WANXIANG:
            self.panel_slots = (2, 3)
            self.stages = (
                ('向孔清瑟禀报九华见闻。', dict(shape='AREA_SHAPE_CIRCLE', x=151327, y=271961, radius=500),
                 '5', WANXIANG_LINES[0]),
                ('前往东君台拜见总护法裴瑜。', dict(shape='AREA_SHAPE_CIRCLE', x=150526, y=304740, radius=300),
                 '6', WANXIANG_LINES[1]),
            )
            self.objects = {}
        else:
            assert spec == CHANGSHENG
            self.panel_slots = (4, 5, 6, 7, 8)
            self.stages = (
                ('向李璎姑姑禀报山下见闻。', dict(shape='AREA_SHAPE_CIRCLE', x=143081, y=261418, radius=300),
                 '5', CHANGSHENG_LINES[0]),
                ('进入主殿，拜见宗主。', dict(shape='AREA_SHAPE_CIRCLE', x=136591, y=268097, radius=300),
                 '6', ()),
                ('听宗主讲述白玉京之事。',None,'6',CHANGSHENG_LINES[1]),
                ('上前观察桌上的琉璃芯。',None,None,()),
                ('听宗主交代琉璃芯的来历。',None,'6',CHANGSHENG_LINES[2]),
            )
            self.objects = {3: StoryObject(40004,12000099,'观察桌面',(135750,268626,82751),270,900202,2000,700)}

    def start(self):
        return [*self._sync_panel(), self.cue(789235), self.cue(789240), self.hint()]

    def hint(self):
        target = self.stages[self.step][0]
        return build_system_chat('【殿前复命】'+target,server_time=int(self.d.store.wall_clock()))

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        due = self.play_due()
        if due is not None:
            return due
        packets = []
        if self.speaking:
            self.advance()
            self.speaking = False
            packets.extend(self._sync_panel())
            if self.step < self.spec.done:
                return [*packets, self.hint()]
        if self.step == self.spec.done:
            return [*packets, *d.c.instances._leave(b'hall-report:'+str(d.instance).encode())]
        if self.step in self.objects:
            return self.collect()
        _,area,instance,lines = self.stages[self.step]
        world = d.c.npcs
        sample = world._refresh_native_position()
        point = world.points[instance]
        actor = point['actor']
        # 长生入口和李璎在第1层，主殿宗主在第0层。区域圆沿用原半径。
        if (not sample or sample['position'][3] != point['layer'] or actor not in world.visible
                or d.store.state.powers[0][0] <= 0):
            return []
        if area and not contains_row(area, sample['physical_position']):
            return []
        if not lines:
            self.advance()
            return [*self._sync_panel(), self.hint()]
        self.speaking = True
        return self.dialogue([(duration,[self.cue(cue,actor) for cue in cues]) for duration,cues in lines])

    def collection_finished(self,step):
        return [*self._sync_panel(), self.hint()]

    def leave(self):
        return [*super().leave(),self.cue(789283)]
