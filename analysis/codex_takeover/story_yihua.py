"""移花之礼。苏小白的引路、亭间梳洗与赠香。"""
from native_system_chat import build_system_chat
from story_collection import CollectingDialogue,StoryObject
from story_dialogue import SceneDialogue,SceneWalk


DEER_STAGES=(35064,35098,35099)


def remedy_option(state):
    row=state.story_opening
    if row.get('quest') not in DEER_STAGES or row['bits'] or any(i.template_id==10120002 for i in state.items):
        return None
    return 1012006800+DEER_STAGES.index(row['quest'])


def refill_remedy(inst,req):
    import copy
    from native_purchase_store import Offer,PurchaseError
    from npc_protocol import build_npc_function_response,build_npc_leave_talk
    mall=inst.mall
    state=mall.store.state
    npc,fn=req['npc'],req['function_id']
    reject=build_npc_function_response(npc,fn,error=-1)
    p=inst.npcs.interaction_point(npc)
    if (not inst.gameplay or req['params'] or inst.context or state.travel['pending'] or state.powers[0][0]<=0
            or inst.npcs.map_id!=10031 or inst.npcs.talking!=npc or not p
            or (p['template_id'],p['instance_id'])!=(10120068,79) or remedy_option(state)!=fn):
        return [reject]
    # 俞泠的原事件组425、426、427，依当前桥段补三、二、一颗。
    count=3-DEER_STAGES.index(state.story_opening['quest'])
    updated=copy.deepcopy(state)
    offer=Offer('story.remedy',10120002,count,'points',0,0)
    try:
        mall.store._offer(offer)
        mall.store._deliver(updated,offer,1)
    except PurchaseError as error:
        return [reject,build_system_chat(str(error),server_time=int(mall.store.wall_clock()))]
    mall.store._commit(updated)
    mall._restore()
    inst.npcs.talking=None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc),*mall.snapshot_packets()]


def feed_deer(session,inner):
    import copy
    from dataclasses import replace
    from native_items import decode_use,build_result,build_used
    import quest_protocol as quest
    from story_opening import SCHOOL_TARGETS
    if len(inner)<29 or inner[28] not in (3,7,8):return None
    req=decode_use(inner)
    mall=session.active[2]
    item=mall.items.bag.items.get((req['container'],req['position']))
    state=mall.store.state
    stage=state.story_opening['quest']
    template,map_id=(10518006,10007) if stage==31244 else (10120002,10031)
    if item is None or item.template_id!=template:return None
    reject=build_result(req['action'],-1,item.template_id,req['callback'])
    if (not session.scene_ready or int.from_bytes(inner[16:24],'big')!=mall.actor
            or req['action']!=3 or req['container']!=2 or req['batch'] not in (0,1) or req['slots'] or req['reward']
            or state.story_opening['bits'] or state.travel['pending'] or state.travel['instance']
            or session.npcs.map_id!=map_id or state.powers[0][0]<=0):return [reject]
    target=SCHOOL_TARGETS[stage][0]['use_on']
    point=session.npcs.points[str(target['instance'])]
    actor=point['actor']
    selection=(req['target_type'],int.from_bytes(req['target'],'big'))
    if selection not in ((0,0),(1,actor)) or not session.npcs.interaction_point(actor):return [reject]
    updated=copy.deepcopy(state)
    updated.items.remove(item)
    if item.count>1:updated.items.append(replace(item,count=item.count-1))
    updated.story_opening['bits']=1
    packets=mall.snapshot_packets(updated)
    mall.store._commit(updated)
    mall._restore()
    return [*packets,build_used(item.template_id,1,item.flags&1),build_result(3,0,item.template_id,req['callback']),
              build_system_chat('乐乐吃下了仙鹤草。' if stage==31244 else '仙鹿躁动的情绪被安抚下来，渐渐入眠',server_time=int(mall.store.wall_clock())),
            quest.build_events([(1,(stage,0,1,None))])]


class YihuaRites(CollectingDialogue):
    # 正衣与接受香囊共用第4槽，切换到接受香囊时该目标仍未完成。
    panel_slots = (2, 3, 4, 4)

    # 苏小白的原始路线90002、90004。两处机关位于亭间石桌。
    route=((266199,227397,22169),(265660,226928,22169),(265717,226968,22169))
    farewell_route=(route[-1],(265713,226922,22169),(265711,226838,22169))
    objects={
        1:StoryObject(40002,10120001,'净手',(266083,225486,22448),270,900201,3000,200),
        2:StoryObject(40003,10120002,'正衣',(266022,225512,22448),48,900201,3000,200),
    }

    def __init__(self,dungeon,scene):
        super().__init__(dungeon,scene)
        self.walk=SceneWalk(dungeon,2,self.farewell_route if self.step>=3 else self.route,70)
        self.following=False
        self.speaking=False
        self.panel_step = None
        if self.step:
            guide=dungeon.c.npcs.points['2']
            guide['x'],guide['y']=self.route[-1][:2]

    def hint(self):
        text=('跟随苏小白到亭前（2657，2270）。','到石桌旁（2661，2255），用水盆净手。',
              '使用石桌上的铜镜整理衣冠。','与苏小白交谈，收下醉心花香囊。')[self.step]
        return build_system_chat('【移花之礼】'+text,server_time=int(self.d.store.wall_clock()))

    def start(self):
        return [*self._sync_panel(), self.cue(649128), self.cue(649137), self.hint()]

    def collection_finished(self,step):
        if step==2:
            self.walk=SceneWalk(self.d,2,self.farewell_route,70)
        return [*self._sync_panel(), self.hint()]

    def poll(self):
        d=self.d
        if d.store.state.travel['pending']:return []
        if self.step==self.spec.done:return d.c.instances._leave(b'yihua-rites:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return self.cancel()
        if self.next_line:
            due=self.play_due()
            if due is not None:return due
            if self.speaking:
                self.advance()
                self.speaking=False
                self.next_line=0
                packets = self._sync_panel()
                if self.step < self.spec.done:
                    packets.append(self.hint())
                return packets
            self.next_line=0
        if self.step in self.objects:return self.collect()
        world=d.c.npcs
        guide = world.points['2']
        actor = guide['actor']
        if actor not in world.visible:return []
        gender=d.c.profile['_role_gender']
        if self.step==0:
            sample=world._refresh_native_position()
            if not sample:return []
            x,y=sample['physical_position'][:2]
            same_layer = sample['position'][3] == guide['layer']
            if not self.following:
                if not same_layer or (x-self.route[0][0])**2+(y-self.route[0][1])**2>500**2:return []
                self.following=True
                return self.dialogue(((7,[self.cue(649143)]),))
            moving=self.walk.poll()
            if moving or not self.walk.arrived:return moving
            if not same_layer or (x-self.route[-1][0])**2+(y-self.route[-1][1])**2>300**2:return []
            lines=((2,[self.cue(649146),self.cue(649151)]),(5,[self.cue(649154)]),(5,[self.cue(649158)]),
                   (4,[self.cue((649162,649166,649170)[gender])]),(2,[self.cue(649174)]),(0,[self.cue(649176)]))
        else:
            moving=self.walk.poll()
            if moving or not self.walk.arrived:return moving
            if world.talking!=actor or not world.interaction_point(actor):return []
            lines=((1,[self.cue(649242),self.cue(649063)]),(2,[self.cue(649068)]),(5,[self.cue(649331),self.cue(649071)]),
                   (10,[self.cue(649076)]),(1,[self.cue(649080)]),(6,[self.cue(649083)]),
                   (3,[self.cue((649088,649091,649094)[gender])]),(3,[self.cue(649097,actor)]),
                   (2,[self.cue(649101)]),(0,[self.cue(649104)]))
        self.speaking=True
        return self.dialogue(lines)

    def leave(self):
        return [*super().leave(),self.cue(649104),self.cue(648909)]


class YihuaPainting(SceneDialogue):
    panel_slots = (2, 3)

    def __init__(self, dungeon, scene):
        super().__init__(dungeon, scene)
        self.panel_step = None

    def hint(self):
        text=('去画案旁（2589，2395）与风伯交谈。','在风伯身旁打坐调息。')[self.step]
        return build_system_chat('【画意逍遥】'+text,server_time=int(self.d.store.wall_clock()))

    def start(self):
        return [*self._sync_panel(), self.cue(649226), self.cue(649231), self.hint()]

    def poll(self):
        d=self.d
        if d.store.state.travel['pending']:return []
        if self.step==self.spec.done:return d.c.instances._leave(b'yihua-painting:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return []
        world=d.c.npcs
        actor=world.points['2']['actor']
        if self.step==1:
            story=d.c.calendar.force_quick.story
            if (not world.interaction_point(actor)
                    or not story.meditated(d.store.state.story_opening,{'target':0},instance=d.instance)):
                if self.next_line:
                    self.next_line=0
                    self.lines.clear()
                    return [self.hint()]
                return []
        if self.next_line:
            due=self.play_due()
            if due is not None:return due
            self.advance()
            self.next_line=0
            packets = self._sync_panel()
            if self.step == 1:
                packets.append(self.hint())
            return packets
        if self.step==0:
            if world.talking!=actor or not world.interaction_point(actor):return []
            address=(649262,649266,649270)[d.c.profile['_role_gender']]
            lines=((7,(649234,649239)),(1,(649242,649247)),(1,(649250,)),(4,(649254,address)),(2,(649274,)),
                   (8,(649277,)),(3,(649281,)),(2,(649284,)),(3,(649288,)),(6,(649291,)),(1,(649295,)),
                   (12,(649298,)),(15,(649302,)),(4.5,(649306,)),(11,(649309,)))
        else:
            lines=((8,(649313,)),(10,(649316,)))
        return self.dialogue([(seconds,[self.cue(cue) for cue in cues]) for seconds,cues in lines])

    def leave(self):
        return [self.cue(648909)]


class YihuaPoem(SceneDialogue):
    panel_slots=(2,)
    # 两个雨妾模型分别用于花下吟咏与走近交谈。
    routes=(((233101,214605,31240),(233865,214587,31202)),
            ((234242,213797,31258),(234239,213450,31258)))

    def __init__(self,dungeon,scene):
        super().__init__(dungeon,scene)
        self.walk=None
        self.panel_step=None

    def start(self):
        return [*self._sync_panel(step=min(self.step,1)),self.cue(649226),self.cue(649231)]

    def poll(self):
        d=self.d
        if d.store.state.travel['pending']:return []
        if self.step==self.spec.done:return d.c.instances._leave(b'yihua-poem:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return []
        slot=self.step+2
        world=d.c.npcs
        actor=world.points[str(slot)]['actor']
        if actor not in world.visible:return []
        if self.walk is None:
            self.walk=SceneWalk(d,slot,self.routes[self.step],(70,50)[self.step])
        packets=self.walk.poll()
        if self.next_line:
            due=self.play_due()
            if due is not None:return [*packets,*due]
            if self.walk.arrived:
                self.advance()
                packets.extend(self._sync_panel(step=1))
                self.next_line=0
                self.walk=None
            return packets
        if self.step==0:
            # Chat 35092 的气泡仅0.001秒，吟诗语音44192长18.562秒。
            lines=((4,[self.cue(649234)]),
                   (18.562,[self.cue(649390),self.cue(649356),self.cue(649398,actor),self.cue(649257)]))
        else:
            lines=((5,[self.cue(649347),self.cue(649336),self.cue(649386,actor)]),
                   (10,[self.cue(649242),self.cue(649393)]),
                   (3.368,[self.cue(649262),self.cue(649406,actor)]),(3,[self.cue(649411)]),
                   (5.081,[self.cue(649414,actor)]),(2,[self.cue(649417)]),
                   (7.198,[self.cue(649420,actor)]),(1,[self.cue(649423)]))
        return [*packets,*self.dialogue(lines)]

    def leave(self):
        return [self.cue(649262),self.cue(648909)]


class YihuaFlowerSea(SceneDialogue):
    panel_slots=(2,)

    def __init__(self,dungeon,scene):
        super().__init__(dungeon,scene)
        self.panel_step=None

    def start(self):
        packets=[*self._sync_panel(),self.cue(649226),self.cue(649231)]
        if self.spec.event==18353:
            packets.append(build_system_chat('【远人思归】前往花圃（1020，2915），与洛思归交谈。',
                                             server_time=int(self.d.store.wall_clock())))
        return packets

    def poll(self):
        d=self.d
        if d.store.state.travel['pending']:return []
        if self.step==self.spec.done:return d.c.instances._leave(b'yihua-flowers:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return []
        if self.next_line:
            due=self.play_due()
            if due is not None:return due
            self.advance()
            return self._sync_panel()
        world=d.c.npcs
        first,second=(world.points[k]['actor'] for k in ('2','3'))
        if not {first,second}<=world.visible:return []
        gender=d.c.profile['_role_gender']
        if self.spec.event==18353:
            if world.talking!=second or not world.interaction_point(second):return []
            lines=((0,649390,first),(0,649394,0),(0,649502,0),(4.264,649401,first),(11.205,649411,first),
                   (4,(649162,649166,649170)[gender],0),((5.746,4.946,4.946)[gender],(649522,649527,649532)[gender],first),
                   ((4,4,3)[gender],(649538,649541,649544)[gender],0),(0,649571,0),(4,649563,0),
                   (8,649575,0),(5.621,649578,second),(3,649583,0),(9.344,649586,second),(8,649590,0),
                   (12.954,649593,second),(3,649598,0),(3.593,649601,first),(0,649548,0))
        else:
            lines=((0,649502,0),(0,649696,first),(7,649523,0),(20,649562,0),(7,649569,0),
                   (0,649548,0),(4,649847,0),(0,649850,0),(12.557,649853,first),(5,649857,0),
                   (8.65,649860,first),(8,649865,0),(2.189,649868,first),(1,649872,0),
                   (10.441,649875,first),(2,649880,0),(15.354,649883,first),
                   ((2,2,5)[gender],(649889,649892,649895)[gender],0))
        return self.dialogue([(delay,[self.cue(cue,actor)]) for delay,cue,actor in lines])

    def leave(self):
        return [self.cue(649548),self.cue(648909)]


# 13556 的 AreaCfg 188665188，300002–300006 依次对应宫、商、角、徵、羽。
MUSIC_PLATES = tuple(dict(shape='AREA_SHAPE_CIRCLE', x=x, y=y, radius=100)
                     for x,y in ((156659,222885),(156398,223248),(156022,223100),
                                 (156019,222686),(156371,222526)))
MUSIC_FEEDBACK = (651072,651085,651097,651109,651465)
# 服务端原时间窗及次数缺失。离线以原11秒吹奏为窗口，每次入场有三次机会。
MUSIC_WINDOW = 11
MUSIC_ATTEMPTS = 3


class YihuaMusicTrial(SceneDialogue):
    panel_slots = (15,)

    def __init__(self,dungeon,scene):
        super().__init__(dungeon,scene)
        self.panel_step = None
        self.phase = 'ending' if self.step else 'intro'
        self.attempt = 0
        self.note = 0
        self.last_plate = None

    def start(self):
        return [*self._sync_panel(step=min(self.step,1)),self.cue(651232),self.cue(651236)]

    def plate(self):
        from identity_fishing_regions import contains_row

        sample = self.d.c.npcs._refresh_native_position()
        if sample is None:
            return self.last_plate
        if sample['position'][3]!=0:
            return None
        return next((i for i,area in enumerate(MUSIC_PLATES)
                     if contains_row(area,sample['physical_position'])),None)

    def countdown(self):
        self.phase = 'countdown'
        self.attempt += 1
        codes = (651907,651910,651913) if self.attempt==1 else (651543,651546,651549)
        return self.dialogue([(1,[self.cue(code)]) for code in codes])

    def fail(self):
        if self.attempt<MUSIC_ATTEMPTS:
            return [self.cue(651568),self.cue(651535),*self.countdown()]
        self.phase = 'failed'
        gender = self.d.c.profile['_role_gender']
        denial = (651880,651883,651886)[gender]
        return self.dialogue([(10,[self.cue(651864),self.cue(651875)]),
                              ((5,5,6)[gender],[self.cue(denial)]),
                              (1,[self.cue(651889)]),(5,[self.cue(651424)])])

    def poll(self):
        d = self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:
            return []
        if self.step==self.spec.done:
            return d.c.instances._leave(f'yihua-music:{d.instance}'.encode())
        world = d.c.npcs
        guide = world.points['2']['actor']
        if self.phase=='playing':
            if d.clock()>=self.ends_at:
                return self.fail()
            plate = self.plate()
            previous = self.last_plate
            if plate is None or plate==previous:
                self.last_plate = plate
                return []
            if plate!=self.note:
                self.last_plate = plate
                return self.fail()
            cue = self.cue(MUSIC_FEEDBACK[self.note])
            if self.note==len(MUSIC_PLATES)-1:
                self.advance()
            self.last_plate = plate
            self.note += 1
            if self.note==len(MUSIC_PLATES):
                self.phase = 'ending'
                return [cue,*self._sync_panel(step=1)]
            return [cue]

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            if self.phase=='intro':
                return self.countdown()
            if self.phase=='countdown':
                self.next_line = 0
                self.phase = 'playing'
                self.note = 0
                self.last_plate = self.plate()
                self.ends_at = d.clock()+MUSIC_WINDOW
                if self.attempt==1:
                    return [self.cue(651916),self.cue(651919,guide)]
                return [self.cue(651552),self.cue(651946,guide),self.cue(651992)]
            if self.phase=='failed':
                return d.c.instances._leave(f'yihua-music-failed:{d.instance}'.encode())
            self.advance()
            self.next_line = 0
            return []

        if self.phase=='intro':
            if guide not in world.visible:
                return []
            lines = ((0,651896,0),(5,651242,0),(15,651246,0),(5,651250,0),
                     (1,651254,0),(0,651257,0),(9.497,651261,guide),
                     (1,651265,0),(7.487,651268,guide),(0,651900,0),
                     (0,651970,0),(8,651974,0))
        else:
            master = world.points['8']['actor']
            if not {guide,master}<=world.visible:
                return []
            lines = ((5,651508,0),(0,651395,0),(7.066,651393,guide),(1,651398,0),
                     (6.378,651401,guide),(0,651413,0),(5,651409,0),(3,651420,0),
                     (0,651427,0),(5,651424,0))
        return self.dialogue([(delay,[self.cue(code,actor)]) for delay,code,actor in lines])

    def leave(self):
        return [self.cue(39)]


class HuaHaiDream(SceneDialogue):
    # 电影字幕表2704至2712，最后一条在147秒开始、149秒结束。
    def start(self):
        gender = self.d.c.profile['_role_gender']
        camera = (651359,651362,651365)[gender]
        prepare = (466721,466724,466727)[gender]
        movie = (466708,466712,466716)[gender]
        return self.dialogue(((1,[self.cue(651288),self.cue(camera),self.cue(prepare),
                                  self.cue(466666),self.cue(466677)]),
                              (149,[self.cue(466691),self.cue(movie)]),
                              (.5,[self.cue(466636),self.cue(466642)])))

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==self.spec.done:
            return d.c.instances._leave(f'yihua-huahai:{d.instance}'.encode())
        due = self.play_due()
        if due is not None:
            return due
        self.advance()
        return []

    def leave(self):
        return [self.cue(39)]
