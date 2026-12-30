"""真武开元道场，原事件 16300。进洞、破三阵、观剑各自保存进度。"""
from math import hypot

from native_system_chat import build_system_chat
from story_dialogue import SceneDialogue
from story_collection import CollectingDialogue, StoryObject


class ZhenwuDojo(SceneDialogue):
    combat_steps = (*range(1, 6), *range(7, 14), *range(15, 24))
    # 13700 的原人物点。各阵保留任务面板指引的弟子与道长。
    formations = (
        (105,20118001,247679,301879,0),(87,20118001,247426,301582,0),
        (88,20118001,248374,301833,0),(91,20118001,247715,302503,0),(98,20118003,247991,301676,0),
        (102,20118002,248687,301540,0),(99,20118002,248801,302083,0),(100,20118002,247468,302788,0),
        (101,20118002,248014,303026,0),(107,20118002,247226,302180,0),(108,20118002,248665,302699,0),
        (113,20118003,247542,300911,0),(106,20118001,249182,301682,0),(92,20118001,246974,301662,0),
        (93,20118001,249244,302664,0),(94,20118001,248403,302474,0),(95,20118001,246805,302689,0),
        (96,20118001,248509,303242,0),(103,20118001,248369,301343,0),(104,20118001,247602,303205,0),
        (97,20118003,248540,300913,0),
    )
    speeches = {
        0: ((0,2055,0),(5.8,2374,110),(3.4,2386,112),(0,2400,0),(0,8582,0),(5,2259,0),
            (10.2,2265,112),(5,2275,0),(10.7,2281,112),(4,2287,0),(5.2,2293,112),
            (3.4,2301,110),(0,9136,0),(0,2420,0)),
        6: ((0.7,285,112),(3,291,0)),
        14: ((0.7,285,112),),
        24: ((0,1906,0),(4.3,350,111),(4.5,360,112),(6.2,368,111),(0,376,0),(4,8991,0),(7.6,8993,109),
             (2.1,393,110),(6.2,401,112),(8.4,406,109),(8.4,412,111),(7.2,427,109),
             (6,1818,109),(3.2,433,111),(4.9,439,109),(0.4,445,110),(0,9096,0)),
        25: ((5,9110,0),(1,9116,0),(0,9120,0)),
    }
    areas = {0:(247623,303557),25:(247968,300406)}  # AreaCfg 300426、300427，半径均为600。
    hints = {0:'前往珠帘洞内（2476，3036），查看凌玄与道人的争执。',
             1:'破四方孤煞阵，击败四名白云剑童和一名白云道长。',
             6:'君佩云下令变阵。',7:'破七星剑阵，击败六名白云道士和一名白云道长。',
             14:'留意君佩云变阵。',15:'破九转回生阵，击败八名白云剑童和一名白云道长。',
             24:'回到凌玄身边（2480，3035），听笑道人处置拜山之事。',
             25:'前往（2480，3004），端详洞内巨剑。'}

    def __init__(self, dungeon, scene):
        super().__init__(dungeon, scene)
        from story_dungeon import battle_rows
        dungeon.rows = battle_rows(self.formations)
        from story_school_step_wave import SchoolStepWave
        self.wave = SchoolStepWave(dungeon, ((1,0,5),(7,5,12),(15,12,21)), {0:9140,5:8987,12:8829})
        self.announced = None

    def directions(self):
        if self.step == self.spec.done:
            return []
        stage = max(s for s in self.hints if s <= self.step)
        if stage == self.announced:
            return []
        self.announced = stage
        return [build_system_chat('【开元真意】'+self.hints[stage],server_time=int(self.d.store.wall_clock()))]

    def poll(self, combat):
        return self.wave.cleanup()+self._poll(combat)

    def _poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == self.spec.done:
            return d.c.instances._leave(b'zhenwu-dojo:'+str(d.instance).encode())
        if step in self.combat_steps:
            return [*self.directions(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            self.advance()
            self.next_line = 0
            return self.directions()
        packets = self.directions()
        world = d.c.npcs
        if step in self.areas:
            sample = world._refresh_native_position()
            if not sample or world.position[3] != 0:
                return packets
            x,y = sample['physical_position'][:2]
            cx,cy = self.areas[step]
            if (x-cx)**2+(y-cy)**2 > 600**2:
                return packets
        lines = self.speeches[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values()) <= world.visible:
            return packets
        return [*packets,*self.dialogue([(delay,[self.cue(cue,actors.get(slot,0))]) for delay,cue,slot in lines])]

    def leave(self):
        return [self.cue(2420),self.cue(9136),self.cue(9120)]


def start_cloud_flight(inst, req):
    import copy
    from npc_protocol import build_npc_function_response,build_npc_leave_talk
    from story_places import ZHENWU_CLOUDS
    state = inst.mall.store.state
    ctx = inst.context
    npc,fn = req['npc'],req['function_id']
    p = inst.npcs.interaction_point(npc)
    if (not inst.gameplay or not ctx or (ctx['map_id'],ctx['plane_id'],ctx['phase'])!=(13701,ZHENWU_CLOUDS.plane,'active')
            or state.travel['pending'] or state.story_opening.get('quest')!=30609 or state.story_opening['bits']
            or state.powers[0][0]<=0 or req['params'] or inst.npcs.talking!=npc or not p
            or (p['instance_id'],p['template_id'])!=(433,10118065)):
        return [build_npc_function_response(npc,fn,error=-1)]
    proposed = copy.deepcopy(state)
    proposed.story_opening['bits'] = 1
    inst.mall.store._commit(proposed)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc)]


class ZhenwuClouds(SceneDialogue):
    disciples = (228,230,231,232,440,441)

    def start(self):
        return [self.cue(1560),self.cue(1257 if self.step<2 else 3059)]

    def poll(self):
        import uuid
        from story_places import CLOUD_LANDING
        d = self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:
            return []
        if self.step==self.spec.done:
            return d.c.instances._leave(b'zhenwu-clouds:'+str(d.instance).encode())
        if self.step==0:
            return []
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            self.advance()
            self.next_line = 0
            if self.step!=2:return []
        if self.step==2:
            p=d.context['location']
            # Travel.poll_replies 允许在原目标10000范围内保存落地采样。
            if ((p['map_id'],p['layer'])!=(CLOUD_LANDING['map_id'],CLOUD_LANDING['layer'])
                    or hypot(p['x']-CLOUD_LANDING['x'],p['y']-CLOUD_LANDING['y'])>=10000):
                return d.c.travel.change_instance(dict(CLOUD_LANDING),dict(d.context,location=dict(CLOUD_LANDING)),
                                                  uuid.uuid4().hex+uuid.uuid4().hex,replace_instance=True)
        if self.step==1:
            gender = d.c.profile['_role_gender']
            prepare = (3807,3801,4014)[gender]
            flight = (3746,3754,4010)[gender]
            # 原字幕400至405，末句起于56.5秒，持续3秒。
            return self.dialogue(((1,[self.cue(prepare),self.cue(3974)]),
                                  (59.5,[self.cue(flight)]),(0,[self.cue(3991),self.cue(3244)])))
        world = d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for slot in (*self.disciples,442)}
        if not set(actors.values())<=world.visible:
            return []
        bow = [self.cue(cue,actors[slot]) for cue,slot in zip((3260,3264,3268,3272,3276,3280),self.disciples)]
        bow_again = [self.cue(cue,actors[slot]) for cue,slot in zip((3326,3330,3334,3338,3342,3346),self.disciples)]
        yan = actors[442]
        return self.dialogue(((0,[self.cue(3059),*bow]),(3.653,[self.cue(3288,actors[228])]),
                              (3.69,[self.cue(3294,actors[230])]),(7.482,[self.cue(3300,actors[231])]),
                              (5,[self.cue(3306)]),(12,[self.cue(3312)]),(7.712,[self.cue(3318,yan)]),
                              (3,[*bow_again,self.cue(3352)]),(6.053,[self.cue(3358,yan)]),
                              (3.738,[self.cue(3364,yan)]),(3,[self.cue(3370)])))

    def leave(self):
        return [self.cue(3991),self.cue(3244),self.cue(3382)]


class ShanhaiLibrary(CollectingDialogue):
    objects = {3:StoryObject(40042,10118003,'剑穗',(162140,317652,94377),269,900202,2000,200)}
    speeches = {
        0: ((0,1472,0),(2,59,0),(2,633,0),(5,76,0),(0,746,0),(3,80,0),(0,858,0)),
        2: ((0,1532,0),(0,1536,0),(3.9,1500,186),(2,1504,0),(3.9,1508,82),
            (2,1513,0),(7.8,1516,82),(0,1554,0),(2,1523,0)),
        4: ((5,1560,0),(4.1,225,82),(5,231,0),(5.3,237,82),(3,243,0)),
    }
    hints = ('到山海楼找张天虹（1650，3156）。','拦下偷走秘籍的蒙面人。',
             '查看张天虹的伤势。','在楼内角落（1621，3177）拾取剑穗。','将剑穗交给张天虹（1650，3156）。')

    def __init__(self,dungeon,scene):
        super().__init__(dungeon,scene)
        from story_dungeon import battle_rows
        dungeon.rows=battle_rows(((84,20118032,165626,315368,0),))
        dungeon.index=int(self.step>=2)

    def hint(self):
        return build_system_chat('【书海无涯】'+self.hints[self.step],server_time=int(self.d.store.wall_clock()))

    def start(self):
        if self.step==self.spec.done:
            return []
        return ([self.cue(1469)] if self.step==0 else [])+[self.hint()]

    def poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:
            return []
        step=self.step
        if step==self.spec.done:
            return d.c.instances._leave(b'shanhai-library:'+str(d.instance).encode())
        if step==1:
            return combat()
        if step==3:
            return self.collect()
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            packets=self.play_due()
            if packets is not None:
                return packets
            self.advance()
            self.next_line=0
            return [self.hint()] if self.step<self.spec.done else []
        world=d.c.npcs
        if step in (0,4):
            sample=world._refresh_native_position()
            if not sample or world.position[3]!=0:
                return []
            x,y=sample['physical_position'][:2]
            if (x-164972)**2+(y-315611)**2>400**2:
                return []
        lines=self.speeches[step]
        actors={slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if world.points['82']['actor'] not in world.visible or not set(actors.values())<=world.visible:
            return []
        return self.dialogue([(delay,[self.cue(cue,actors.get(slot,0))]) for delay,cue,slot in lines])

    def collection_finished(self,step):
        return [self.hint()]

    def leave(self):
        return [*super().leave(),self.cue(638)]


class ChangshengDuel(SceneDialogue):
    speeches={
        0:((0,1247,0),(2,76,0),(3.9,70,85),(3.8,102,84),(2,107,0)),
        2:((0,1014,0),(1.3,1036,83),(2.1,638,84),(0,1255,0),(3.1,192,83),(2.4,198,84)),
        3:((5,204,0),(3.7,210,84),(5,216,0),(4.8,222,84),(3.9,228,83),
           (7,234,0),(0,1068,84),(3,240,83),(0,1236,0)),
    }
    hints=('到姬灵玉身边（2497，3617）交药。','前往院中（2471，3614）与凌玄切磋。',
           '回到屋前，听燕南飞点评剑法。','与屋前的凌玄交谈，为燕南飞辩解。')

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS
        dungeon.rows=battle_rows(SCHOOLS[0]['stages']['30617']['combat_points'])
        dungeon.index=int(self.step>1)
        self.announced=None

    def start(self):
        if self.step==self.spec.done or self.step==self.announced:return []
        self.announced=self.step
        return [build_system_chat('【剑缘自心】'+self.hints[self.step],server_time=int(self.d.store.wall_clock()))]

    def poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:return []
        if self.step==self.spec.done:return d.c.instances._leave(b'changsheng-duel:'+str(d.instance).encode())
        if self.step==1:return [*self.start(),*combat()]
        if d.store.state.powers[0][0]<=0:return []
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            return self.start()
        world=d.c.npcs
        hint=self.start()
        if self.step==3:
            ling=world.points['84']['actor']
            if world.talking!=ling or not world.interaction_point(ling):return hint
        else:
            sample=world._refresh_native_position()
            if not sample or world.position[3]!=0:return hint
            x,y=sample['physical_position'][:2]
            if (x-249737)**2+(y-361493)**2>550**2:return hint
        lines=self.speeches[self.step]
        actors={slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:return hint
        return hint+self.dialogue([(delay,[self.cue(cue,actors.get(slot,0))]) for delay,cue,slot in lines])

    def leave(self):
        return [self.cue(1236)]


class LiuChase(SceneDialogue):
    # SeqPathPoint 90031 的落点、层、跳速与停留时间，90066 的地面步点。
    roof=((271134,319081,106693,2,0,2), (272533,316212,105410,0,1499,1),
          (274096,315451,105082,0,1132,.5), (275823,314635,104880,0,1203,0),
          (278869,313804,103462,0,2269,.001))
    road=((278875,313829,103463),(281320,312010,102851),(284420,309787,101877),
          (287323,306070,100686),(283389,301545,99312),(280632,298615,98797),
          (276560,293716,98477),(276169,293108,98476),(276221,293137,98473))
    hints=('留意三清殿屋顶的柳夜明。','追随柳夜明下山。','沿凌云道追到山道拐角（2770，2938）。',
           '到山道拐角（2762，2931）拦住柳夜明。','击败柳夜明（2762，2930）。','在山道拐角（2762，2931）听柳夜明的最后一句话。')

    def __init__(self,dungeon,spec):
        from story_dialogue import SceneWalk
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS
        super().__init__(dungeon,spec)
        dungeon.rows=battle_rows(SCHOOLS[0]['stages']['30624']['combat_points'])
        dungeon.index=int(self.step>4)
        self.walk=SceneWalk(dungeon,90,self.road,1400)
        self.landing=0
        self.land_at=None
        self.announced=None
        if self.step>=2:
            x,y,_=self.road[0 if self.step==2 else -1]
            dungeon.c.npcs.points['90'].update(x=x,y=y,layer=0)

    def start(self):
        if self.step==self.spec.done or self.step==self.announced:return []
        self.announced=self.step
        return [build_system_chat('【终见贼人】'+self.hints[self.step],server_time=int(self.d.store.wall_clock()))]

    def roof_path(self):
        from math import dist
        from npc_protocol import build_npc_leave
        world=self.d.c.npcs
        guide=world.points['90']
        old=self.roof[self.landing]
        if self.landing==len(self.roof)-1:
            guide['x'],guide['y']=self.road[0][:2]
            self.advance()
            return self.start()
        new=self.roof[self.landing+1]
        if self.land_at is None:
            self.land_at=self.d.clock()+old[5]+dist(old[:3],new[:3])/new[4]
        if self.d.clock()<self.land_at:return []
        # 离线在原跳点落地时重现同一实例；下山道后由原生步行控制器接管。
        guide.update(x=new[0],y=new[1],layer=new[3])
        height=world.height_details.get('90')
        if height:
            world.heights['90']=round(new[2]/height['z_factor'])
            height.update(physical_z=new[2],wire_z=world.heights['90'])
        self.landing+=1
        self.land_at=None
        if guide['actor'] in world.visible:
            world.visible.remove(guide['actor'])
            return [build_npc_leave(guide['actor'])]
        return []

    def poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:return []
        if self.step==self.spec.done:return d.c.instances._leave(b'liu-chase:'+str(d.instance).encode())
        packets=self.start()
        if self.step==4:return packets+combat()
        if d.store.state.powers[0][0]<=0:return packets
        if self.step==1:return packets+self.roof_path()
        world=d.c.npcs
        if self.step==2:
            packets+=self.walk.poll()
            if not self.walk.arrived:return packets
            sample=world._refresh_native_position()
            if sample and world.position[3]==0:
                x,y=sample['physical_position'][:2]
                if (x-277047)**2+(y-293835)**2<2300**2:
                    self.advance()
                    packets+=self.start()
            return packets
        if self.next_line:
            due=self.play_due()
            if due is not None:return packets+due
            self.advance()
            self.next_line=0
            return packets+self.start()
        liu=world.points['90']['actor']
        if liu not in world.visible:return packets
        if self.step==0:
            lines=((5,[self.cue(835),self.cue(1135,world.owner)]),(0,[self.cue(1111)]))
        elif self.step==3:
            lines=((5,[self.cue(186950),self.cue(925)]),(5,[self.cue(549)]),
                   (5.1,[self.cue(530,liu)]),(0,[self.cue(1099)]))
        else:
            lines=((3.9,[self.cue(801,liu)]),(2,[self.cue(807)]),(10,[self.cue(813)]),(0,[self.cue(1238)]))
        return packets+self.dialogue(lines)

    def leave(self):
        return [self.cue(1238)]


class SwordAssembly(SceneDialogue):
    hints=('到道场一层（2480，3046）观剑。','到道场下层与君佩云切磋。',
           '听辰少谷与真武弟子分辩剑谱之事。','到道场一层（2480，3100），与燕南飞交谈领教心剑。',
           '听张真人品评心剑，拜别燕南飞。')
    speeches={
        0:((0,2082,0),(8.5,2112,98),(5,2122,0),(3.8,2130,98),
           (2.3,2138,99),(2,2736,0),(7.2,2158,99)),
        2:((6.9,1488,98),(0,1012,0),(3.6,3029,86),(6.2,486,98),(9.1,492,86),
           (3,500,98),(7,3735,0),(7.249,3738,98),(3.2,3742,0),(7.2,514,85),
           (0,1847,98),(1.4,520,98),(9.459,3745,85),(2.95,3750,98),(10.276,3754,85),
           (1.8,533,87),(0,539,85),(1.4,543,86),(1,548,87),(5.7,554,98),
           (4,560,0),(6.1,566,87),(6,3792,87),(2.7,3761,0),(15.7,3768,87),
           (7.9,572,98),(6.7,594,110),(3,602,87),(8,1426,87),(9.6,1430,87),
           (2.9,608,110),(7.8,616,87),(9,1700,87),(2.3,622,110)),
        3:((2,733,0),(.5,738,88)),
        4:((0,1715,0),(4,1338,0),(1.1,1348,110),(7.1,1354,87),(8,1710,87),
           (7.6,1360,110),(2,1877,0),(0,1882,0),(3,1904,0)),
    }

    def __init__(self,dungeon,spec):
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS
        super().__init__(dungeon,spec)
        dungeon.rows=battle_rows(SCHOOLS[0]['stages']['30628']['combat_points'])
        dungeon.index=int(self.step>1)
        self.announced=None

    def start(self):
        if self.step==self.spec.done or self.step==self.announced:return []
        self.announced=self.step
        packets=[build_system_chat('【真武之道】'+self.hints[self.step],server_time=int(self.d.store.wall_clock()))]
        if self.step==0:packets.append(self.cue(2452))
        return packets

    def poll(self,combat):
        import math
        from skill_protocol import build_cast_visual_probe
        d=self.d
        if d.store.state.travel['pending']:return []
        if self.step==self.spec.done:return d.c.instances._leave(b'sword-assembly:'+str(d.instance).encode())
        packets=self.start()
        if self.step==1:return packets+combat()
        if d.store.state.powers[0][0]<=0:return packets
        if self.next_line:
            due=self.play_due()
            if due is not None:return packets+due
            self.advance()
            self.next_line=0
            return packets+self.start()
        world=d.c.npcs
        if self.step==0:
            sample=world._refresh_native_position()
            if not sample or world.position[3]!=1:return packets
            x,y=sample['physical_position'][:2]
            if (x-248043)**2+(y-304574)**2>=300**2:return packets
        if self.step==3:
            yan=world.points['88']
            if world.talking!=yan['actor'] or not world.interaction_point(yan['actor']):return packets
        speech=self.speeches[self.step]
        actors={slot:world.points[str(slot)]['actor'] for _,_,slot in speech if slot}
        if not set(actors.values())<=world.visible:return packets
        lines=[(delay,[self.cue(num,actors.get(slot,0))]) for delay,num,slot in speech]
        if self.step==3:
            # 原燕南飞 AI 1224 的出招，以点到为止的过招接原“我输了”对白。
            angle=math.atan2(world.position[1]-yan['y'],world.position[0]-yan['x'])
            for spell in (66020,66022):
                d.flow=(d.flow+1)&65535
                lines.append((2,[build_cast_visual_probe(spell,yan['actor'],d.flow,routine=0x101,
                                                       caster_direction=angle,target=world.owner)]))
        return packets+self.dialogue(lines)

    def leave(self):
        return [self.cue(2082),self.cue(1882)]
