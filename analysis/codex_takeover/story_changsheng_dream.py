"""长生幻境三段试炼的场景、月璇选择与剧情检查点。"""
from copy import deepcopy

from native_system_chat import build_system_chat
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view, within


MAP = 13979
STAGES = (18145,18146,18147)
PARENTS = (3471,3472,3473)
PATH = tuple(qid for pair in zip(STAGES,PARENTS,strict=True) for qid in pair)

# 第二段的战斗进度使用原14个敌人分别占位。
FOG, WOLVES = 1,2
AFTER_WOLVES = WOLVES + (1 << 14) - 1
TO_SOUP, SOUP_BEGIN, SOUP_ONE, SOUP_ONE_LINES, SOUP_TWO, SOUP_TWO_LINES, SOUP_THREE, SOUP_THREE_LINES, MENG, TO_VALLEY, VALLEY, SECOND_DONE = range(AFTER_WOLVES+1,AFTER_WOLVES+13)
FIRST_DONE, THIRD_DONE = 13,5
DONE = dict(zip(STAGES,(FIRST_DONE,SECOND_DONE,THIRD_DONE),strict=True))
ENTRY = {18145:'landing',18146:'court',18147:'valley'}
WEATHER = {'landing':799750,'house':798241,'court':797763,'wolves':800518,
           'soup':795430,'valley':795612,'final':797539}

SCENES = {
    18145:{
        1:('300004',((0,798255,0),(7,798252,0),(3,798260,0),(0,798265,0))),
        3:(None,((0,797867,0),(10,796823,0),(0,797880,0))),
        5:(None,((0,797975,0),(10,797584,0),(0,797979,0))),
        7:(None,((0,797989,0),)),
        9:(None,((0,797993,0),(7,796904,0))),
        10:('300006',((0,797888,0),(7,797011,0),(4,797014,0),(0,797893,0),(0,800797,0))),
        12:('300022',(
            (0,800327,0),(0,800345,0),(3,800352,13),(0,800359,0),(4,800363,12),
            (9,800373,13),(9,800378,12),(.5,800383,13),(.5,800388,12),(0,800392,0),
            (9,800396,13),(9,800401,12),(1,800405,13),(6,800409,13),(6,800415,12),
            (6,800424,13),(1,800429,12),(1,800433,13),(0,800438,0),
            (11,800445,13),(17,800455,13),(.5,800462,12),(5,800466,12),(.5,800471,13),
            (0,800475,0),(12,800496,0),(14,800530,0),(7,800534,0),(0,800797,0),
        )),
    },
    18146:{
        FOG:('300060',((4,799670,0),(2,799839,0),(0,799843,0))),
        AFTER_WOLVES:(None,((10,799440,0),(3,799444,0),(8,797073,0),(0,799450,0))),
        SOUP_BEGIN:(None,((1,795552,0),(3,799036,0),(0,770894,0))),
        SOUP_ONE_LINES:(None,((5,796303,0),(13,761546,0))),
        SOUP_TWO_LINES:(None,((5,796318,0),(14,796352,0))),
        SOUP_THREE_LINES:(None,((6,796340,0),(17,796358,0))),
        MENG:('300019',(
            (0,799942,0),(2,796380,0),(0,797927,0),(18,796388,29),(.5,798863,29),
            (4,796393,0),(16,797831,29),(10,800762,29),(.5,798910,29),(6,797836,0),
            (6,797840,29),(.5,798869,29),(5,797845,0),(0,797937,0),
            (.5,798961,52),(8,798968,52),(5,797859,0),(0,797932,0),
        )),
        VALLEY:('300058',(
            (9,795624,0),(8,796436,0),(0,799887,0),(2,799708,0),(3,799712,0),
            (10,799717,0),(8,799722,0),(0,799891,0),(10,796481,0),(0,799450,0),
        )),
    },
    18147:{
        1:('300030',(
            (0,798972,0),(1,796489,32),(4,796496,0),(5,796500,32),(.5,798043,32),
            (7,796505,0),(0,798078,0),(15,796509,32),(.5,798046,32),(2,796514,0),
            (0,798886,0),(16,796518,32),(0,798890,0),(5,796532,32),(.5,798052,32),
            (0,798082,0),(12,796538,0),(12,796542,0),(0,798299,0),
        )),
        3:('300005',(
            (0,797947,0),(0,799016,0),(5,796553,0),(5,796557,34),(2,799004,0),
            (0,799025,0),(0,797958,0),(12,796570,39),(0,799029,0),(7,796575,0),
            (0,799938,0),(8,796579,0),(11,798942,0),(0,797963,0),(3,796583,39),
            (2,799934,0),(0,797968,0),(0,798102,0),
        )),
    },
}
OBJECTS = {
    18145:{2:'40004',4:'40015',6:'40005',8:'40006'},
    18146:{SOUP_ONE:'40009',SOUP_TWO:'40010',SOUP_THREE:'40011'},
    18147:{},
}
# 每处月璇对应原地图物点。错误选择按原提示进入只有一处月璇的区域。
GATES = {
    18145:{0:(300017,0,'house',799773),11:(300008,300007,'court',800481)},
    18146:{0:(300010,300009,'wolves',798652),TO_SOUP:(300012,300011,'soup',798194),
           TO_VALLEY:(300014,300013,'valley',800579)},
    18147:{0:(300016,300015,'landing',798203),2:(300017,0,'final',798221)},
}
CHECKPOINTS = {
    18145:((1,'house'),(12,'court')),
    18146:((FOG,'wolves'),(SOUP_BEGIN,'soup'),(VALLEY,'valley')),
    18147:((1,'landing'),(3,'final')),
}
GATE_HELP = {
    18145:{0:'走进前方的月璇。',11:'选择向内旋转的月璇。'},
    18146:{0:'从向内旋转的月璇离开。',
           TO_SOUP:'在两处月璇中寻找向内旋转的一处。',TO_VALLEY:'离开孟夫人所在区域。'},
    18147:{0:'从月璇离开山谷。',2:'沿月璇寻找杨绵绵。'},
}
MOVIES = ((796267,796281,796295),(796271,796285,796299),(796275,796289,799918))


def checkpoint(stage,qid,step):
    zone = ENTRY[qid]
    for start,candidate in CHECKPOINTS[qid]:
        if step<start:
            break
        zone = candidate
    return stage['landings'][zone]


class ChangshengDream(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        from story_opening import SHARED_STAGES

        super().__init__(dungeon,spec,(WOLVES,) if spec.quest==18146 else ())
        self.stage = SHARED_STAGES['18145']
        self.qid = spec.quest
        self.objects = {step:StoryObject(**self.stage['objects'][slot]) for step,slot in OBJECTS[self.qid].items()}
        self.movie = None
        step_windows = {
            18145:{4:range(1,11),6:(10,11),55:(10,11),12:(12,),13:(12,),40:(12,),56:(12,),
                   44:(0,11),31:(0,11)},
            18146:{40:(0,),56:(0,),41:(TO_SOUP,),57:(TO_SOUP,),28:(FOG,AFTER_WOLVES),
                   29:(MENG,),52:(MENG,),42:(TO_VALLEY,),58:(TO_VALLEY,),30:(VALLEY,),
                   44:(0,TO_SOUP,TO_VALLEY),31:(0,TO_SOUP,TO_VALLEY)},
            18147:{43:(0,),59:(0,),32:(1,),44:(2,),31:(1,2),33:(3,),34:(3,),39:(3,),
                   35:(3,),36:(3,),37:(3,),38:(3,),53:(3,),54:(3,),50:(4,),51:(4,)},
        }[self.qid]
        for slot,point in dungeon.c.npcs.points.items():
            if point.get('story_stages')==list(STAGES):
                point['story_steps'] = step_windows.get(int(slot),())

    def advance(self):
        state = deepcopy(self.d.store.state)
        state.story_opening['bits'] += 1
        self.d.store._commit(state)
        self.next_line = 0

    def hint(self):
        step = self.step
        if self.in_wrong_room():
            label = '沿这片区域唯一的月璇返回。'
        elif step in self.objects:
            obj = self.objects[step]
            x,y,_ = obj.position
            label = f'到（{round(x/100)}，{round(y/100)}）观察{obj.name}。'
        elif self.active_wave(step) is not None:
            label = '击败幻影灰狼和首领。'
        elif self.qid==18147 and step==4:
            p = self.stage['areas']['300059']
            label = f'到（{round(p["x"]/100)}，{round(p["y"]/100)}）追上杨绵绵。'
        elif step in GATE_HELP[self.qid]:
            label = GATE_HELP[self.qid][step]
        elif step in SCENES[self.qid] and (slot:=SCENES[self.qid][step][0]):
            p = self.stage['areas'][slot]
            label = f'到（{round(p["x"]/100)}，{round(p["y"]/100)}）继续调查。'
        else:
            return []
        return [build_system_chat('【长生幻境】'+label,server_time=int(self.d.store.wall_clock()))]

    def in_wrong_room(self):
        return self.d.context['location']['x']==self.stage['landings']['wrong']['x']

    def start(self):
        p = self.d.context['location']
        base = checkpoint(self.stage,self.qid,self.step)
        weather = next((WEATHER[key] for key,pos in self.stage['landings'].items()
                        if key in WEATHER and (pos['x'],pos['y'])==(p['x'],p['y'])),
                       WEATHER[next(key for key in WEATHER if self.stage['landings'][key]==base)])
        packets = [*self._panel_packets(None,None,[0]*32),self.cue(798228),self.cue(798237),self.cue(weather)]
        if self.in_wrong_room():
            packets += [self.cue(797069),self.cue(795354)]
        return [*packets,*self.hint()]

    def collect_areas(self,area_ids):
        sample = self.d._sample()
        if sample:
            return next((a for a in area_ids if a and within(self.stage['areas'][str(a)],sample[0])),None)
        return None

    def switch(self,landing,fade):
        return change_view(self.d,landing,self.cue(fade),self.leave())

    def gates(self,gate,wrong,zone,fade):
        if self.in_wrong_room():
            if self.collect_areas((300017,)):
                return self.switch(checkpoint(self.stage,self.qid,self.step),798228)
        else:
            crossed = self.collect_areas((gate,wrong))
            if crossed==gate:
                self.advance()
                return self.switch(self.stage['landings'][zone],fade)
            if crossed==wrong and wrong:
                return self.switch(self.stage['landings']['wrong'],799773)
        return []

    def collection_finished(self,step):
        return []

    def poll(self,combat):
        d = self.d
        state = d.store.state
        qid = state.story_opening['quest']
        if state.travel['pending']:
            return []
        if qid!=self.qid:
            if qid in STAGES:
                return self.switch(checkpoint(self.stage,qid,0),798228)
            if qid==18148 and d.context['phase']=='complete':
                from story_dongyue_water_dragon import from_dream
                return from_dream(d.c.instances,self.leave())
            return []
        step = self.step
        if step==self.spec.done:
            return []
        phase = self.active_wave(step)
        packets = combat() if self.qid==18146 else []
        if state.powers[0][0]<=0:
            return [*packets,*self.cancel()]
        if phase is not None:
            if self.panel is None:
                self.panel = phase
                packets.append(d._camp(self.waves[phase]))
            return [*packets,*self.combat_packets(phase)]
        if self.panel is not None:
            self.panel = None
            packets.extend((*self.combat_packets(None),d._camp(())))
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.movie = None
            return [*packets,*self.hint()]
        if step in self.objects:
            return [*packets,*self.collect()]
        if step in GATES[qid]:
            return [*packets,*self.gates(*GATES[qid][step])]
        if qid==18147 and step==4:
            if not self.collect_areas((300059,)):
                return packets
            body = int(d.c.role['model'][:8],16)
            prepare,play,finish = MOVIES[body]
            self.movie = finish
            lines = ((0,796262,0),(1,prepare,0),(0,693298,0),
                     (self.stage['movie_seconds'],play,0),(0,finish,0),
                     (0,796310,0),(0,788721,0),(0,788726,0))
            return [*packets,*self.begin_lines(lines,{})]
        area,lines = SCENES[qid][step]
        if area and not self.collect_areas((int(area),)):
            return packets
        moves = {796388:{29:90013},797840:{29:90014},798968:{52:90015}} if step==MENG and qid==18146 else {}
        if qid==18147 and step==1:
            moves = {796509:{32:90017}}
        return [*packets,*self.begin_lines(lines,moves)]

    def leave(self):
        movie = [self.cue(self.movie),self.cue(788721),self.cue(788726)] if self.movie else []
        return [*CollectingDialogue.leave(self),*movie,self.cue(798102),self.cue(699289)]
