"""九华原目标与剧情波次调度，复用角色职业、地形、伤害与死亡事务。"""
import copy
import json
from pathlib import Path

from identity_fishing_regions import contains_row
from intro_protocol import build_generic_event
from native_dungeon_runtime import actor_id
from native_yanwu_runtime import YanwuRuntime
from native_system_chat import build_system_chat
from story_places import SCENES, SCHOOL_SCENES, SHARED_SCENES, TOURS, SYSTEM_STORY_SCENES
from story_pond import FishPond
from story_jiuhua_wave import JiuhuaWave, WAVE_SIZES, dead_in
from story_reports import HallReport
from story_lingyun import LingyunLesson
from story_collection import CollectingDialogue
from story_wudu import LuozangGate, SiyiHall
from static.dungeons.designer_event_protocol import actor_membership, full_data, notify_section

# 事件10210指向私有AreaCfg的300051，同AreaID的300058不是后门。
WATER_REAR_GATE = dict(shape='AREA_SHAPE_RECTANGLE', x=287904, y=309970, half_x=2000, half_y=2000)
# 九华私图 AreaCfg：10102/300035 调查茅屋，10103/300048 见证对决，均在第 0 层。
COTTAGE_SEARCH = dict(shape='AREA_SHAPE_CIRCLE', x=303788, y=298754, radius=358.025848)
TEMPLE_DUEL = dict(shape='AREA_SHAPE_CIRCLE', x=292121, y=266786, radius=200)


def battle_rows(points):
    definitions=json.loads((Path(__file__).parent/'static/jiuhua_story_npcs.json').read_text('utf8'))
    rows=[]
    for slot,tid,x,y,layer in points:
        n=definitions[str(tid)]
        rows.append(dict(boss_id=slot,template_id=tid,name=n['szName'],level=int(n['nLevel']),
            max_hp=int(n['nMAX_HP']),position=dict(x=x,y=y,layer=layer),skills=[],
            original_definition=dict(attributes=n)))
    return rows


def encounter_rows(map_id):
    definitions = json.loads((Path(__file__).parent / 'static/jiuhua_story_npcs.json').read_text('utf8'))
    # 原事件 10200 的目标数量。离线按顺序在九华母图对应的 MonsterGroup / PathPoint 应战。
    front = [(20101002, 282016, 351292), (20101001, 280434, 355529),
             (20101003, 275945, 346420)] * 8
    rear = [(20101002, 269749, 345313), (20101003, 270403, 342284)] * 6
    waves = sorted(front, key=lambda p: -p[2]) + [(20101005, 276294, 346438)]
    waves += sorted(rear, key=lambda p: -p[2]) + [(20101005, 269611, 345143), (20101012, 267499, 338129)]
    if map_id == 10041:
        waves = ([(20101006, 273535, 325019)] * 10 + [(20101007, 276244, 322372)] * 8
                 + [(20101022, 276244, 322372)] + [(20101004, 269234, 316229)] * 6
                 + [(20101016, 268021, 315026)])
    elif map_id == 10043:
        waves = [(tid, 301897, 298663) for tid in (20101030, 20101028)*4] + [(20101029,301509,298420)]
    elif map_id == 10044:
        waves = [(tid,297232,273640) for tid in (20101008,20101009,20101004,20101010)*6+(20101008,20101009)]
        waves += [(20101011,297232,273640)]*3
        waves += [(tid,295568,267289) for tid in (20101008,20101010)*3+(20101008,)] + [(20101013,295132,264809)]
    elif map_id == 10045:
        waves = []
    rows = []
    for number, (tid, x, y) in enumerate(waves, 1):
        attrs = definitions[str(tid)]
        rows.append(dict(boss_id=number, template_id=tid, name=attrs['szName'], level=int(attrs['nLevel']),
                         max_hp=int(attrs['nMAX_HP']), position=dict(x=x, y=y, layer=0),
                         skills=[], original_definition=dict(attributes=attrs)))
    return rows


class StoryDungeon(YanwuRuntime):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.regular_maps = self.maps
        self.regular_attacks = self.attack_provider
        self.regular_intros = self.intros

    def reset(self):
        super().reset()
        self.school_event = None
        self.hangzhou_battle = None
        self.jiuhua_panel = None
        self.jiuhua_wave = None

    @property
    def scene_collection(self):
        if isinstance(self.hangzhou_battle,CollectingDialogue):return self.hangzhou_battle
        if isinstance(self.school_event,CollectingDialogue):
            return self.school_event
        return None

    def scene_loaded(self, map_id):
        from native_school_events import PLANES, MAPS
        ctx = self.context
        event = PLANES.get(ctx['plane_id']) if ctx else None
        if (map_id in SCENES or event) and self.active() and ctx['map_id'] == map_id:
            return []
        self.maps = self.regular_maps
        self.intros = self.regular_intros
        self.attack_provider = self.regular_attacks
        if self.c.instances:
            self.c.instances.school_scene = None
        if event and MAPS[event] == map_id == ctx['map_id'] and ctx['phase'] == 'active':
            from story_school_scenes import start
            self.reset()
            self.maps = self.regular_maps | {map_id}
            self.intros = self.attack_provider = None
            self.instance, self.scene = ctx['id'], self.c.npcs.scene
            self.reference_run_started = self.clock()
            return start(self, event)
        if map_id not in SCENES or map_id==250020 and self.store.state.story_opening.get('quest') not in (2632,2639):
            return super().scene_loaded(map_id)
        self.reset()
        ctx = self.context
        if not ctx or ctx['plane_id'] != SCENES[map_id].plane or ctx['map_id'] != map_id:
            return []
        from native_story_quick_scenes import owner as quick_scene_owner
        if quick_scene_owner(ctx) is not None:
            return []
        if map_id in SYSTEM_STORY_SCENES:
            return []  # 系统位面的怪群由野怪运行时负责。
        self.maps = self.regular_maps | {map_id}
        self.intros = self.attack_provider = None
        self.instance = ctx['id']
        self.scene = self.c.npcs.scene
        self.reference_run_started = self.clock()
        self.tour_finish_at = None
        if map_id==12314:
            from story_modern_shuangyue import ModernShuangyue
            self.school_event = event = ModernShuangyue(self,SCENES[map_id])
            return event.start()
        if map_id==521742:
            from story_wanxiang_strategy import WanxiangStrategy
            self.school_event = event = WanxiangStrategy(self,SCENES[map_id])
            return event.start()
        if map_id==260810:
            from story_wanxiang_cloudsea import WanxiangCloudsea
            self.school_event = event = WanxiangCloudsea(self,SCENES[map_id])
            return event.start()
        if map_id==521743:
            from story_wanxiang_debate import WanxiangDebate
            self.school_event = event = WanxiangDebate(self,SCENES[map_id])
            return event.start()
        if map_id==521744:
            from story_wanxiang_union import WanxiangUnion
            self.school_event = event = WanxiangUnion(self,SCENES[map_id])
            return event.start()
        if map_id==521730:
            from story_wanxiang_daqian import WanxiangDaqian
            self.school_event = event = WanxiangDaqian(self,SCENES[map_id])
            return event.start()
        if map_id==521729:
            from story_wanxiang_yongqing import WanxiangYongqing
            self.school_event = event = WanxiangYongqing(self,SCENES[map_id])
            return event.start()
        if map_id==521728:
            from story_wanxiang_shanhai import WanxiangShanhai
            self.school_event = event = WanxiangShanhai(self,SCENES[map_id])
            return event.start()
        if map_id==521727:
            from story_wanxiang_painting import WanxiangPainting
            self.school_event = event = WanxiangPainting(self,SCENES[map_id])
            return event.start()
        if map_id==521726:
            from story_wanxiang_trial import WanxiangTrial
            self.school_event = event = WanxiangTrial(self,SCENES[map_id])
            return event.start()
        if map_id==521725:
            from story_wanxiang_drunken import WanxiangDrunken
            self.school_event = event = WanxiangDrunken(self,SCENES[map_id])
            return event.start()
        if map_id==521724:
            from story_wanxiang_murder import WanxiangMurder
            self.school_event = event = WanxiangMurder(self,SCENES[map_id])
            return event.start()
        if map_id==521723:
            from story_wanxiang_inquiry import WanxiangInquiry
            self.school_event = event = WanxiangInquiry(self,SCENES[map_id])
            return event.start()
        if map_id==521722:
            from story_wanxiang_visit import WanxiangVisit
            self.school_event = event = WanxiangVisit(self,SCENES[map_id])
            return event.start()
        if map_id in (10302,10303):
            from story_jiangfeng import CaptureJiangfeng,JiangfengTrial
            scene=CaptureJiangfeng if map_id==10303 else JiangfengTrial
            self.school_event=event=scene(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id in (12300,12303,12304,12305):
            from story_tangmen import PuppetTrial,PuppetLesson,SuixingHall,WangyouValley
            scene={12300:PuppetTrial,12303:PuppetLesson,12304:WangyouValley,12305:SuixingHall}[map_id]
            self.school_event=event=scene(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else [self._camp()]
        if map_id==12306:
            from story_tangmen import TangmenJudgment
            self.school_event=TangmenJudgment(self,SCHOOL_SCENES[map_id])
            return [self._camp()]
        if map_id==10305:
            from story_horse_chase import HorseChase
            self.school_event=event=HorseChase(self,SCHOOL_SCENES[map_id])
            return event.start()
        if map_id in (10301,10304):
            from story_shenwei import FlyingBlade,YangjiaAssault
            scene=FlyingBlade if map_id==10301 else YangjiaAssault
            self.school_event=event=scene(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id==10300:
            from story_diqiao import DiqiaoCamp
            self.school_event=event=DiqiaoCamp(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id==10051:
            from story_shenwei import TiandaoCamp
            self.school_event=event=TiandaoCamp(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id == 10508:
            from story_qinchuan_yuquan import YuquanStory
            self.school_event = event = YuquanStory(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 120007:
            from story_yanyun_inn import YanyunInn
            self.school_event = event = YanyunInn(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id in (10317,120005):
            from story_yanyun_town import YanyunReturn,YanyunSweep
            controller = YanyunSweep if map_id==10317 else YanyunReturn
            self.school_event = event = controller(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10319:
            from story_yanyun_reward import YanyunReward
            self.school_event = event = YanyunReward(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10328:
            from story_yanyun_loyal import YanyunLoyal
            self.school_event = event = YanyunLoyal(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 120004:
            from story_yanyun_camp import YanyunCamp
            self.school_event = event = YanyunCamp(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10318:
            from story_cangwu_overlook import CangwuOverlook
            from story_places import BY_QUEST
            story_quest = self.store.state.story_opening.get('quest')
            spec = BY_QUEST[2230][1] if story_quest == 2230 else SHARED_SCENES[map_id]
            self.school_event = event = CangwuOverlook(self,spec)
            return event.start()
        if map_id == 120008:
            from story_yanyun_benma import YanyunBenma
            self.school_event = event = YanyunBenma(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10324:
            from story_yanyun_valley import YanyunValley
            self.school_event = event = YanyunValley(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id==250020 and self.store.state.story_opening['quest']==2639:
            from story_places import TIANWU_RETURN
            from story_tianwu_island import TianwuIsland
            self.school_event = event = TianwuIsland(self,TIANWU_RETURN)
            return event.start()
        if map_id == 250020:
            from story_tianwu_crisis import TianwuCrisis
            self.school_event = event = TianwuCrisis(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13979:
            from story_changsheng_dream import ChangshengDream, STAGES, PARENTS
            from story_places import BY_QUEST
            current = self.store.state.story_opening['quest']
            if current in STAGES:
                qid = current
            elif current in PARENTS:
                qid = STAGES[PARENTS.index(current)]
            else:
                qid = STAGES[-1]
            self.school_event = event = ChangshengDream(self,BY_QUEST[qid][1])
            return [self._camp(),*event.start()]
        if map_id == 13976:
            from story_dongyue_water_dragon import DongyueWaterDragon
            self.school_event = event = DongyueWaterDragon(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13974:
            from story_hangzhou_mist import HangzhouMist
            self.school_event = event = HangzhouMist(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13973:
            from story_hangzhou_cloud import HangzhouCloud
            self.school_event = event = HangzhouCloud(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13972:
            from story_hangzhou_reunion import HangzhouReunion
            self.school_event = event = HangzhouReunion(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13971:
            from story_hangzhou_stealth import HangzhouStealth
            self.school_event = event = HangzhouStealth(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13970:
            from story_hangzhou_puzzle import HangzhouPuzzle
            self.school_event = event = HangzhouPuzzle(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13963:
            from story_changsheng_fog import ChangshengFog
            self.school_event = event = ChangshengFog(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13962:
            from story_changsheng_audience import ChangshengAudience
            self.school_event = event = ChangshengAudience(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13961:
            from story_changsheng_arrival import ChangshengArrival
            self.school_event = event = ChangshengArrival(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13958:
            from story_lixian import LixianStory
            self.school_event = event = LixianStory(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 160107:
            from story_tianwu_fireflies import TianwuFireflies
            self.school_event = event = TianwuFireflies(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 160106:
            from story_tianwu_residents import TianwuResidents
            self.school_event = event = TianwuResidents(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 160105:
            from story_tianwu_cave import TianwuCave
            self.school_event = event = TianwuCave(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 160104:
            from story_tianwu_mystery import TianwuMystery
            self.school_event = event = TianwuMystery(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13895:
            from story_youye_intrigue import YouyeIntrigue
            self.school_event = event = YouyeIntrigue(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13894:
            from story_youye_cemetery import YouyeCemetery
            self.school_event = event = YouyeCemetery(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13893:
            from story_youye_moon import YouyeMoon
            self.school_event = event = YouyeMoon(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13892:
            from story_youye_banquet import YouyeBanquet
            self.school_event = event = YouyeBanquet(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13891:
            from story_youye_jianlong import YouyeJianlong
            self.school_event = event = YouyeJianlong(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13890:
            from story_youye_hall import YouyeHall
            self.school_event = event = YouyeHall(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13889:
            from story_youye_maze import YouyeMaze
            self.school_event = event = YouyeMaze(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13888:
            from story_youye_tour import YouyeTour
            self.school_event = event = YouyeTour(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13887:
            from story_qin_youth import QinYouth
            self.school_event = event = QinYouth(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13884:
            from story_tianlei_departure_end import TianleiDepartureEnd
            self.school_event = event = TianleiDepartureEnd(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13883:
            from story_tianlei_buyun import TianleiBuyun
            self.school_event = event = TianleiBuyun(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13882:
            from story_tianlei_yucheng import TianleiYucheng
            self.school_event = event = TianleiYucheng(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13881:
            from story_tianlei_shenwu import TianleiShenwu
            self.school_event = event = TianleiShenwu(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13880:
            from story_tianlei_yunuan import TianleiYunuan
            self.school_event = event = TianleiYunuan(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13879:
            from story_tianlei_fufeng import TianleiFufeng
            self.school_event = event = TianleiFufeng(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13878:
            from story_tianlei_trial import TianleiTrial
            self.school_event = event = TianleiTrial(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13877:
            from story_tianlei_search import TianleiSearch
            self.school_event = event = TianleiSearch(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13875:
            from story_tianlei_inquiry import TianleiInquiry
            self.school_event = event = TianleiInquiry(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10514:
            from story_qinchuan_council import QinCouncil
            self.school_event = event = QinCouncil(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13874:
            from story_tianlei_blood import TianleiBlood
            self.school_event = event = TianleiBlood(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10513:
            from story_qinchuan_lake import QinLake
            self.school_event = event = QinLake(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13873:
            from story_tianlei_night_raid import TianleiNightRaid
            self.school_event = event = TianleiNightRaid(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10512:
            from story_qinchuan_dragon import QinDragon
            self.school_event = event = QinDragon(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13872:
            from story_tianlei_double import TianleiDouble
            self.school_event = event = TianleiDouble(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10511:
            from story_qinchuan_care import QinCare
            self.school_event = event = QinCare(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13871:
            from story_tianlei_scroll import TianleiScroll
            self.school_event = event = TianleiScroll(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10510:
            from story_qinchuan_summit import SummitStory
            self.school_event = event = SummitStory(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13870:
            from story_tianlei_host import TianleiHost
            self.school_event = event = TianleiHost(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13852:
            from story_tianlei_departure import TianleiDeparture
            self.school_event = event = TianleiDeparture(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10509:
            from story_qinchuan_canglin import CanglinStory
            self.school_event = event = CanglinStory(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13851:
            from story_tianlei_jade import TianleiJade
            self.school_event = event = TianleiJade(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13850:
            from story_tianlei_stranger import TianleiStranger
            self.school_event = event = TianleiStranger(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id in (10502,10503,10504):
            from story_taibai_pavilion import SwordPavilion,YuanYunhe,AltarBattle
            scene_type={10502:SwordPavilion,10503:YuanYunhe,10504:AltarBattle}[map_id]
            self.school_event=event=scene_type(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id==10501:
            from story_taibai_pond import SwordPond
            self.school_event=event=SwordPond(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id==10500:
            from story_taibai import SwordTrial
            self.school_event=SwordTrial(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*self.school_event.start()]
        if map_id==13709:
            from story_zhenwu import SwordAssembly
            self.school_event=event=SwordAssembly(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id==13706:
            from story_zhenwu import LiuChase
            self.school_event=event=LiuChase(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id==13705:
            from story_zhenwu import ChangshengDuel
            self.school_event=event=ChangshengDuel(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id==13703:
            from story_zhenwu_lesson import TiandiLesson
            self.school_event=event=TiandiLesson(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id==13702:
            from story_zhenwu import ShanhaiLibrary
            self.school_event=event=ShanhaiLibrary(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id==13701:
            from story_zhenwu import ZhenwuClouds
            self.school_event=event=ZhenwuClouds(self,SCHOOL_SCENES[map_id])
            return event.start()
        if map_id==13700:
            from story_zhenwu import ZhenwuDojo
            self.school_event=event=ZhenwuDojo(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.directions()]
        if map_id==13900:
            from story_tianxiang import TianxiangValley
            self.school_event=event=TianxiangValley(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.directions()]
        if map_id in (14607,14608):
            from story_shendao_departure import WanderingReturn, AnuanFarewell
            scene = WanderingReturn if map_id==14607 else AnuanFarewell
            self.school_event = event = scene(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==14606:
            from story_shendao_xunying import EagleTrainingGround
            self.school_event = event = EagleTrainingGround(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==14605:
            from story_shendao_fengyu import FengyuHall
            self.school_event = event = FengyuHall(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==14604:
            from story_shendao_cottage import FallingFlowerCottage
            self.school_event = event = FallingFlowerCottage(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==14603:
            from story_shendao_blade_yard import BladeYard
            self.school_event = event = BladeYard(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==14602:
            from story_shendao import SihaiHall
            self.school_event=event=SihaiHall(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()]
        if map_id==13811:
            from story_shaolin_array import LuohanArray
            self.school_event = event = LuohanArray(self,SCHOOL_SCENES[map_id])
            return [self._camp(), *event.start()] if ctx['phase'] == 'active' else [self._camp()]
        if map_id==10757:
            from story_meridians import MeridianGuide
            self.school_event=MeridianGuide(self)
            return []
        if map_id in (11100,11101,11102,11103,11104,11105,11106,11107,11112,11113):
            from story_qingyong import QingyongDehua, QingyongTaining
            from story_lotus_pond import LotusPond
            from story_old_temple import OldTemple
            from story_ni_manor import NiManor
            from story_sanqing import SanqingTemple
            from story_qinglong_pool import QinglongPool
            from story_mountain_ambush import MountainAmbush
            from story_treasure_pavilion import TreasurePavilion
            from story_wanxiang_farewell import WanxiangFarewell
            scene = {11100:QingyongDehua,11101:QingyongTaining,11102:OldTemple,11103:NiManor,11104:QinglongPool,11105:WanxiangFarewell,11106:TreasurePavilion,11107:MountainAmbush,11112:SanqingTemple,11113:LotusPond}[map_id]
            self.school_event = event = scene(self,SHARED_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id == 10800:
            from story_lingfeng_bay import LingfengBay
            self.school_event = event = LingfengBay(self,SHARED_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id == 10801:
            from story_jiangwu_hall import JiangwuHall
            self.school_event = event = JiangwuHall(self,SHARED_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id == 10802:
            from story_tianjue_court import TianjueCourt
            self.school_event = event = TianjueCourt(self,SHARED_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id == 10803:
            from story_dongping_estate import DongpingEstate
            self.school_event = event = DongpingEstate(self,SHARED_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id == 10108:
            from story_chaolu_peak import ChaoluPeak
            self.school_event = event = ChaoluPeak(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10110:
            from story_peacock_estate import PeacockEstate
            self.school_event = event = PeacockEstate(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11312:
            from story_opening import SHARED_STAGES
            stage = SHARED_STAGES['14577']
            self.rows = battle_rows(stage['battle_rows'])
            self.rows[0]['heading'] = stage['enemy_direction']
            self.index = len(ctx['dead'])
            return [self._camp()]
        if map_id in (11302,11309):
            from story_xuhai_jianjue import JianjueInner, JianjueMovie
            scene = JianjueInner if map_id == 11302 else JianjueMovie
            self.school_event = event = scene(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11311:
            from story_xuhai_cangyue import CangyueRace
            self.school_event = event = CangyueRace(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13841:
            from story_shaolin_spring import ShaolinSpring
            self.school_event = event = ShaolinSpring(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id in (13820,13838,13837):
            from story_shaolin_upheaval import ShaolinUpheaval
            self.school_event = event = ShaolinUpheaval(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13821:
            from story_shaolin_rain import ShaolinRain
            self.school_event = event = ShaolinRain(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13822:
            from story_shaolin_nirvana import Nirvana
            self.school_event = event = Nirvana(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13823:
            from story_shaolin_hidden_dragon import HiddenDragon
            self.school_event = event = HiddenDragon(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13824:
            from story_shaolin_mountain import MountainReturn
            self.school_event = event = MountainReturn(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13825:
            from story_shaolin_visitors import ShaolinVisitors
            self.school_event = event = ShaolinVisitors(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13826:
            from story_shaolin_farewell import ShaolinFarewell
            self.school_event = event = ShaolinFarewell(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13840:
            from story_shaolin_memorial import ShaolinMemorial
            self.school_event = event = ShaolinMemorial(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 13839:
            from story_shaolin_courtyard import ShaolinCourtyard
            self.school_event = event = ShaolinCourtyard(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11500:
            from story_kaifeng_bridge import FrostHallAmbush
            self.school_event = event = FrostHallAmbush(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11501:
            from story_kaifeng_inn import KaifengInn
            self.school_event = event = KaifengInn(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11502:
            from story_kaifeng_tianbo import TianboInquiry
            self.school_event = event = TianboInquiry(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11503:
            from story_kaifeng_arena import KaifengArena
            self.school_event = event = KaifengArena(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11504:
            from story_kaifeng_black_street import BlackStreet
            self.school_event = event = BlackStreet(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11505:
            from story_kaifeng_stockade import Stockade
            self.school_event = event = Stockade(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11506:
            from story_kaifeng_deng import DengContest
            self.school_event = event = DengContest(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11507:
            from story_kaifeng_temple import XiangguoTemple
            self.school_event = event = XiangguoTemple(self,SHARED_SCENES[map_id])
            return [*event.start(), event.cue(475)] if event.step == 0 else event.start()
        if map_id == 11508:
            from story_kaifeng_painting import KaifengPainting
            self.school_event = event = KaifengPainting(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11509:
            from story_kaifeng_report import KaifengReport
            self.school_event = event = KaifengReport(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11510:
            from story_kaifeng_palace import KaifengPalace
            self.school_event = event = KaifengPalace(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11303:
            from story_xuhai_snake import SnakeRescue
            self.school_event = event = SnakeRescue(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11310:
            from story_xuhai_bailu import BailuEscort
            self.school_event = event = BailuEscort(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11307:
            from story_xuhai_du_manor import DuManor
            self.school_event = event = DuManor(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11300:
            from story_xuhai_temple import TianlongTemple
            self.school_event = event = TianlongTemple(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 11301:
            from story_xuhai_rooftop import MoonlitDrinking
            self.school_event = event = MoonlitDrinking(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id in (10114,10116):
            from story_jiuhua_finale import BloodTowerInfiltration, JiayinFarewell
            scene = JiayinFarewell if map_id == 10114 else BloodTowerInfiltration
            self.school_event = event = scene(self,SHARED_SCENES[map_id])
            return event.start()
        if map_id == 10112:
            from story_zhegu_ridge import ZheguRidge
            self.school_event = event = ZheguRidge(self,SHARED_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id == 10109:
            from story_yanlai_hut import YanlaiHut
            self.school_event = event = YanlaiHut(self,SHARED_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id in SHARED_SCENES:
            from story_jiangnan import FengqiaoTown,JiangnanCouple,LionSlope
            from story_sword_valley import SwordValley
            from story_feixue_beach import FeixueBeach
            from story_tianquan import TianquanManor
            from story_hangzhou import SwordSeller,ForestEscort,LandTemple,FengheBridge,FenghuangSiege
            from story_tianxing_vault import TianxingVault
            from story_sword_forge import SwordForge
            from story_panlong import PanlongTown
            self.hangzhou_battle = {10910:FengqiaoTown,10903:JiangnanCouple,10912:LionSlope,10911:TianquanManor,10901:SwordValley,10900:FeixueBeach,10703:TianxingVault,10705:SwordForge,10701:PanlongTown,10755:SwordSeller,10753:ForestEscort,10700:LandTemple,10702:FengheBridge,10704:FenghuangSiege}[map_id](self)
            if map_id in (10703,10900,10901,10903,10910,10911,10912) and ctx['phase']=='active':return [self._camp(),*self.hangzhou_battle.start()]
            if map_id==10701 and ctx['phase']=='active':return [self._camp(),self.hangzhou_battle.cue(40852)]
            return [self._camp()]
        if map_id==11901:
            from story_longtou import DragonGate
            self.school_event = event = DragonGate(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id in (11900,11902,11905):
            from story_gaibang import BambooPavilion,EldersHall,JixianHall
            scene = {11900:JixianHall,11902:BambooPavilion,11905:EldersHall}[map_id]
            self.school_event = event = scene(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==11903:
            from story_gaibang_rescue import DragonMouthRescue
            self.school_event = event = DragonMouthRescue(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==11904:
            from story_gaibang_ancestral import AncestralHall
            self.school_event = event = AncestralHall(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==14302:
            from story_wuyue import WuyueAltar
            self.school_event = event = WuyueAltar(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id==14303:
            from story_xihe import XiheValley
            self.school_event = event = XiheValley(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id==14304:
            from story_liusheng import LiushengResidence
            self.school_event = event = LiushengResidence(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id in (14305,14306):
            from story_wudu_finale import LastFarewell,Moonfall
            scene = Moonfall if map_id==14305 else LastFarewell
            self.school_event = event = scene(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id in (14300,14301):
            self.school_event = event = LuozangGate(self) if map_id == 14300 else SiyiHall(self)
            return event.start() if ctx['phase'] == 'active' else []
        if map_id in (13905,13910):
            from story_tianxiang_festival import FlowerFestival,UmbrellaDuel
            scene_class = UmbrellaDuel if map_id==13905 else FlowerFestival
            self.school_event = event = scene_class(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id == 13904:
            from story_miyun import MiyunStory
            self.school_event = event = MiyunStory(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id == 13903:
            from story_bailu import BailuStory
            self.school_event = event = BailuStory(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id == 13902:
            from story_xingluo import XingluoStory
            self.school_event = event = XingluoStory(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id == 13901:
            from story_chonghua import ChonghuaStory
            self.school_event = event = ChonghuaStory(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id == 13560:
            from story_yihua import HuaHaiDream
            self.school_event = event = HuaHaiDream(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id == 13559:
            from story_kunyu import KunyuPursuit
            self.school_event = event = KunyuPursuit(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id == 13558:
            from story_hengxia import HengxiaFarewell
            self.school_event = event = HengxiaFarewell(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id == 13557:
            from story_jinghua import JinghuaStory
            self.school_event = event = JinghuaStory(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id == 13555:
            from story_yushan import YushanStory
            self.school_event = event = YushanStory(self,SCHOOL_SCENES[map_id])
            return [self._camp(),*event.start()] if ctx['phase']=='active' else []
        if map_id in (13550,13551,13552,13553,13554,13556):
            from story_yihua import YihuaRites,YihuaPainting,YihuaPoem,YihuaFlowerSea,YihuaMusicTrial
            scene_class={13550:YihuaRites,13551:YihuaPainting,13552:YihuaPoem,13553:YihuaFlowerSea,13554:YihuaFlowerSea,13556:YihuaMusicTrial}[map_id]
            self.school_event=event=scene_class(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id == 13809:
            self.school_event = event = FishPond(self)
            return event.start() if ctx['phase'] == 'active' else []
        if map_id == 13810:
            from story_shaolin_temple import TempleVisit
            self.school_event = event = TempleVisit(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase'] == 'active' else []
        if map_id==13813:
            from story_shaolin_cliff import CliffMystery
            self.school_event = event = CliffMystery(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==13814:
            from story_shaolin_guests import ShendaoGuests
            self.school_event = event = ShendaoGuests(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==13815:
            from story_shaolin_night import NightVisit
            self.school_event = event = NightVisit(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==13816:
            from story_shaolin_doubt import ShaolinDoubt
            self.school_event = event = ShaolinDoubt(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==13836:
            from story_shaolin_abbot import AbbotReturns
            self.school_event = event = AbbotReturns(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==13818:
            from story_shaolin_discipline import DisciplineTrial
            self.school_event = event = DisciplineTrial(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==13819:
            from story_shaolin_penance import Penance
            self.school_event = event = Penance(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id==13812:
            from story_shaolin_cave import ChanCave
            self.school_event=event=ChanCave(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id == 13827:
            from story_snowbound_temple import SnowboundTemple
            self.school_event = event = SnowboundTemple(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase']=='active' else []
        if map_id in (14600,14601):
            from story_shendao import ShendaoMeeting
            self.school_event = ShendaoMeeting(self,SCHOOL_SCENES[map_id])
            return []
        if map_id in (521721,13952,13960):
            from story_lingyun import SnowFlightLesson
            self.school_event = event = SnowFlightLesson(self) if map_id == 13952 else LingyunLesson(self, SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase'] == 'active' else []
        if map_id in (521720,13959):
            self.school_event = event = HallReport(self,SCHOOL_SCENES[map_id])
            return event.start() if ctx['phase'] == 'active' else []
        if map_id in TOURS:
            tour = TOURS[map_id]
            if self.store.state.story_opening.get('quest') != tour.quest or ctx['phase'] != 'active':
                return []
            return [build_generic_event(0,tour.event,cue) for cue in tour.start]
        self.rows = encounter_rows(map_id)
        self.index = next((i for i,row in enumerate(self.rows)
                           if actor_id(self.instance,row['boss_id']) not in ctx['dead']),len(self.rows))
        if map_id in WAVE_SIZES:
            self.jiuhua_wave = JiuhuaWave(self)
        self.return_at = None
        step = self.store.state.story_opening['bits']
        if step == SCENES[map_id].done:
            return [self._camp()]
        if map_id == 10041:
            hint = ('向大门旁逃出的家仆询问情况。', '清除前院、中庭和后院的敌人。',
                    '向后院的家仆打听孟怀楚的下落。', '从水榭后门上山。')[step]
            packets = [self._camp(), *self._sync_early_jiuhua_panel()]
            if step == 0:
                packets.append(build_generic_event(0, 10210, 547534))
            return [*packets, build_system_chat('【云笈水榭】' + hint, server_time=int(self.store.wall_clock()))]
        if map_id in (10043,10044,10045):
            cue = {10043:81726, 10044:256363, 10045:2032}[map_id]
            if map_id == 10043 and step == 1:
                cue = 72347 if self.index >= 8 else 72978
            if map_id == 10044:
                if step == 1:
                    cue = 465874
                elif self.index >= 29:
                    cue = 256366
            packets = [self._camp(), *self._sync_jiuhua_episode_panel(map_id, step)]
            return [*packets, build_generic_event(0, SCENES[map_id].event, cue)]
        if self.index == len(self.rows):
            return [self._camp()]
        p = self.rows[self.index]['position']
        packets = [self._camp(), *self._sync_early_jiuhua_panel()]
        if self.index == 0 and not ctx['hp']:
            packets.append(build_generic_event(0, 10200, 181510))
        return [*packets, build_system_chat(f"【穿越竹林】前往（{round(p['x']/100)}，{round(p['y']/100)}）迎敌。",
                                  server_time=int(self.store.wall_clock()))]

    def _sync_jiuhua_episode_panel(self, map_id, step):
        counts = [0] * 32
        if map_id == 10043:
            counts[7] = int(step >= 1)  # 调查茅屋
            counts[8] = dead_in(self,0,8)
            counts[11] = int(step == 2)  # 雷震
        elif map_id == 10044:
            combat_complete = step >= 1
            for slot, start, stop in ((19, 0, 26), (20, 26, 29), (23, 29, 36)):
                counts[slot] = stop - start if combat_complete else dead_in(self, start, stop)
            counts[22] = int(combat_complete)  # 莫断天
            counts[24] = int(step == 2)  # 见证对决
        else:
            counts[1] = step  # 燕南飞交谈
        previous = self.jiuhua_panel
        packets = self._sync_jiuhua_panel(counts)
        if map_id == 10044 and step == 1 and previous is not None and not previous[1][22]:
            packets.append(build_generic_event(0, SCENES[map_id].event, 465874))
        return packets

    def _join_jiuhua_event(self, map_id, counts):
        event = SCENES[map_id].event
        instances = self.c.instances
        instances.designer_instance, instances.designer_logic = self.instance, event
        return [full_data(event, self.context['created'], event_ints=counts),
                actor_membership(self.mall.actor, event)]

    def _sync_early_jiuhua_panel(self):
        ctx = self.context
        map_id = ctx['map_id']
        defeated = len(ctx['dead'])
        # 任务面板使用原事件 RegTaskPanel 的整数槽位（从 1 开始编号）。
        counts = [0] * 32
        if map_id == 10042:
            counts[20] = dead_in(self,24,25)
            counts[21] = dead_in(self,0,24)
            counts[23] = dead_in(self,37,38)
            counts[24] = dead_in(self,25,37)
            counts[29] = dead_in(self,38,39)
            section = 1
            if defeated >= 38:
                section = 3
            elif defeated >= 25:
                section = 2
        else:
            step = self.store.state.story_opening['bits']
            counts[14] = int(step >= 3)
            counts[16] = int(step >= 1)
            counts[17] = int(step >= 4)
            for slot, start, stop in ((19, 0, 10), (22, 10, 18), (23, 18, 19),
                                      (24, 19, 25), (25, 25, 26)):
                counts[slot] = stop - start if step >= 2 else dead_in(self, start, stop)
            if step == 0:
                section = 1
            elif step >= 3:
                section = 6
            elif step == 2:
                section = 5
            elif defeated < 10:
                section = 2
            elif defeated < 19:
                section = 3
            elif defeated < 25:
                section = 4
            else:
                section = 7

        return self._sync_jiuhua_panel(counts, section)

    def _sync_jiuhua_panel(self, counts, section=None):
        ctx = self.context
        map_id = ctx['map_id']
        previous = self.jiuhua_panel
        if previous == (section, counts):
            return []
        if self.c.instances.designer_instance != self.instance:
            packets = self._join_jiuhua_event(map_id, counts)
        elif previous is None and not any(counts):
            packets = []
        else:
            packets = [full_data(SCENES[map_id].event, ctx['created'], event_ints=counts)]
        if section is not None and (previous is None or previous[0] != section):
            packets.append(notify_section(section, ctx['created']))
        self.jiuhua_panel = (section, counts)
        return packets

    def _notice(self, text):
        if self.context and self.context['map_id'] in SCENES:
            if text.startswith(('本次话本已通关', '第')):
                return []
        return super()._notice(text)

    def _sample(self):
        sample=super()._sample()
        if sample and self.context['map_id']==10500 and self.school_event.step in self.school_event.combat_steps:
            if not self.school_event.on_platform(sample[0]):return None
        return sample

    def _npc(self,node=None,*,context=None):
        combatant = super()._npc(node,context=context)
        if self.active() and (self.context['map_id'],self.context['plane_id'])==(10324,501327):
            return self.school_event.project_guard(combatant)
        if self.active() and (self.context['map_id'],self.context['plane_id'])==(13892,517292):
            return self.school_event.project_xuan(combatant)
        if self.active() and (self.context['map_id'],self.context['plane_id'])==(13894,517294):
            return self.school_event.project_sisters(combatant)
        return combatant

    def _reset_leash(self,physical):
        if self.jiuhua_wave is not None:
            return self.jiuhua_wave.reset_leash()
        return super()._reset_leash(physical)

    def _retry(self,*,preserve_encounter=False):
        if self.jiuhua_wave is None:
            return super()._retry(preserve_encounter=preserve_encounter)
        return self.jiuhua_wave.retry()

    def school_spawn_cues(self, row):
        if self.context['map_id']!=10503:
            return []
        index=next(i for i,r in enumerate(self.rows) if r['boss_id']==row['boss_id'])
        cue={0:1634,6:892}.get(index)
        return [self.school_event.cue(cue,actor_id(self.instance,row['boss_id']))] if cue else []

    def _spawn(self, row, ground, *, reset_health=False, store_draft=None):
        map_id = self.context['map_id']
        first_jiuhua_spawn = (map_id in (10042, 10043, 10044) and not reset_health
                             and str(actor_id(self.instance, row['boss_id'])) not in self.context['hp'])
        first_school_spawn = str(actor_id(self.instance,row['boss_id'])) not in self.context['hp']
        packets = super()._spawn(row, ground, reset_health=reset_health, store_draft=store_draft)
        if map_id==11312:
            from math import radians
            from npc_protocol import build_npc_turn
            angle = radians(row['heading'])
            self.boss['owned_facing_radians'] = angle
            packets.append(build_npc_turn(self.boss['actor'],angle))
        if self.context['map_id']==10503 and not reset_health:
            if not self.school_event.batch_spans or first_school_spawn:
                packets.extend(self.school_spawn_cues(row))
        if self.context['map_id']==13700 and not reset_health:
            cry={0:9140,5:8987,12:8829}.get(self.index)
            if cry:
                packets.append(self.school_event.cue(cry,self.boss['actor']))
        if self.context['map_id']==14602 and self.index==11 and not reset_health:
            packets.append(self.school_event.cue(38542,self.boss['actor']))
        if self.context['map_id']==10704 and row['template_id']==20104064 and not reset_health:
            packets.append(self.hangzhou_battle.cue(66423,self.boss['actor']))
        if self.context['map_id']==10500 and 'z_factor' in ground:
            self.school_event.z_factor=ground['z_factor']
        if self.hangzhou_battle and 'z_factor' in ground:
            # 地面查询提供比例；同一演员脱战或重生时沿用这次测量。
            self.hangzhou_battle.z_factor=ground['z_factor']
        if map_id == 10042 and not reset_health:
            if first_jiuhua_spawn:
                if self.index == 0:
                    packets.append(build_system_chat('血玲珑拦住去路，认出你是八荒弟子，便命手下将你拦下，冷笑着离去。',
                                                     server_time=int(self.store.wall_clock())))
                cue = {24: 186072, 37: 186075, 38: 186960}.get(self.index)
                if cue:
                    packets.append(build_generic_event(0, 10200, cue))
            packets.append(build_system_chat(f"【穿越竹林】{row['name']}（{self.index + 1}/{len(self.rows)}）",
                                             server_time=int(self.store.wall_clock())))
        if map_id == 10041 and not reset_health:
            packets.append(build_system_chat(f"【云笈水榭】{row['name']}（{self.index + 1}/{len(self.rows)}）",
                                             server_time=int(self.store.wall_clock())))
        if first_jiuhua_spawn:
            cue = {(10043,0):72978, (10043,8):72347, (10044,29):256366}.get((map_id, self.index))
            if cue:
                packets.append(build_generic_event(0, SCENES[map_id].event, cue))
        return packets

    def water_poll(self):
        step = self.store.state.story_opening['bits']
        world = self.c.npcs
        if step == 1:
            return super().poll_replies()
        if step in (0, 2):
            point = world.interaction_point(world.talking) if world.talking else None
            if not point or point['template_id'] != (10101031 if step == 0 else 10101018):
                return []
            hint = ('前往前院迎敌。' if step == 0 else '穿过后门，前往后山（2879，3100）。')
        elif step == 3:
            sample = world._refresh_native_position()
            if (not sample or sample['position'][3] != 0
                    or not contains_row(WATER_REAR_GATE, sample['physical_position'])):
                return []
            hint = '已穿过水榭后门。'
        else:
            return self.c.instances._leave(b'water-story-return:' + str(self.instance).encode())
        state = copy.deepcopy(self.store.state)
        state.story_opening['bits'] = step+1
        self.store._commit(state)
        return [build_system_chat('【云笈水榭】' + hint, server_time=int(self.store.wall_clock()))]

    def before_leave(self):
        packets = super().before_leave()
        if self.hangzhou_battle and self.active():
            if isinstance(self.hangzhou_battle,CollectingDialogue):packets.extend(self.hangzhou_battle.leave())
            packets.append(self.hangzhou_battle.cue(self.hangzhou_battle.stop))
            if self.context['map_id']==10701 and self.context['phase']!='complete':
                packets.append(self.hangzhou_battle.cue(45236))
        event = self.school_event
        if event and self.active():
            packets.extend(event.leave())
        if self.active() and self.context['map_id'] in TOURS and self.c.instances.designer_instance == self.instance:
            tour = TOURS[self.context['map_id']]
            packets.extend(build_generic_event(0,tour.event,cue) for cue in tour.stop)
        return packets

    def poll_replies(self):
        if self.active() and self.context['map_id']==11312 and self.context['phase']=='complete':
            if self.store.state.travel['pending'] or self.boss and self.clock() < self.next_stage:
                return []
            from story_xuhai_tokens import claim_duel_token
            packets = claim_duel_token(self.mall,warn_full=True)
            return [*packets,*self.c.instances._leave(f'xuhai-pang-duel:{self.instance}'.encode())]
        if self.hangzhou_battle and self.active():
            return self.hangzhou_battle.poll(super().poll_replies)
        if self.school_event and self.active() and self.context['map_id'] in (10051,10109,10112,10300,10301,10303,10304,10317,10319,10324,10500,10501,10502,10503,10504,10508,10510,10512,10513,13850,13870,13872,13873,13887,13889,13892,13894,250020,160104,160106,160107,10800,10801,10802,10803,11100,11101,11102,11103,11104,11105,11106,11107,11112,11113,11300,11303,11307,11310,11500,11503,11504,11505,11506,11507,11508,11510,11900,11901,11902,11903,11904,120007,12300,12303,12304,12305,13555,13557,13559,13700,13702,13703,13705,13706,13709,14602,14603,14604,14605,14606,13811,13813,13816,13818,13822,13823,13824,13825,13900,13901,13902,13904,13905,13979,14302,14303,14304,14305):
            return self.school_event.poll(super().poll_replies)
        event = self.school_event
        if event and self.active():
            from native_entry_motion import poll as poll_motion
            return [*poll_motion(self),*event.poll()]
        if self.active() and self.context['map_id'] in TOURS:
            tour = TOURS[self.context['map_id']]
            if self.store.state.story_opening.get('quest') != tour.quest or self.store.state.travel['pending']:
                return []
            finish = []
            if self.context['phase'] == 'active':
                if self.clock() < self.reference_run_started + tour.duration:
                    return []
                if self.tour_finish_at is None:
                    finish = [build_generic_event(0,tour.event,cue) for cue in tour.finish]
                    if tour.finish_delay:
                        self.tour_finish_at = self.clock()+tour.finish_delay
                        return finish
                elif self.clock()<self.tour_finish_at:
                    return []
                state = copy.deepcopy(self.store.state)
                state.story_opening['bits'] = tour.done
                state.travel['instance']['phase'] = 'complete'
                self.store._commit(state)
            return [*finish, *self.c.instances._leave(b'school-tour:' + str(self.instance).encode())]
        if self.active() and self.context['map_id'] == 10041:
            packets = self.water_poll()
            if self.active() and self.jiuhua_panel is not None:
                packets.extend(self._sync_early_jiuhua_panel())
            return packets
        if self.active() and self.context['map_id'] in (10043,10044,10045):
            mid = self.context['map_id']
            packets = self._poll_jiuhua_episode(mid)
            if self.active() and self.jiuhua_panel is not None:
                step = self.store.state.story_opening['bits']
                packets = [*self._sync_jiuhua_episode_panel(mid, step), *packets]
            return packets
        packets = super().poll_replies()
        if self.active() and self.context['map_id'] == 10042 and self.jiuhua_panel is not None:
            packets.extend(self._sync_early_jiuhua_panel())
        if (self.active() and self.context['map_id'] == 10042 and self.context['phase'] == 'complete'
                and self.boss is None and self.index == len(self.rows)):
            if self.return_at is None:
                packets.append(build_generic_event(0, 10200, 187101))
                self.return_at = self.clock() + 6
            elif self.clock() >= self.return_at and not self.store.state.travel['pending']:
                packets.extend(self.c.instances._leave(b'bamboo-story-return:' + str(self.instance).encode()))
        return packets

    def _poll_jiuhua_episode(self, mid):
        scene = SCENES[mid]
        step = self.store.state.story_opening['bits']
        if (mid,step) in ((10043,1),(10044,0)):
            return super().poll_replies()
        if step == scene.done:
            if mid == 10044:
                return []
            if self.return_at is None:
                self.return_at = self.clock() + (9 if mid==10045 else 3)
            if self.clock() >= self.return_at and not self.store.state.travel['pending']:
                return self.c.instances._leave(b'story-return:' + str(self.instance).encode())
            return []
        world = self.c.npcs
        if mid == 10045:
            point = world.interaction_point(world.talking) if world.talking else None
            if not point or point['template_id'] != 10101041:
                return []
            events = (33002,)
        else:
            sample = world._refresh_native_position()
            area = COTTAGE_SEARCH if mid == 10043 else TEMPLE_DUEL
            if (not sample or sample['position'][3] != 0
                    or not contains_row(area, sample['physical_position'])):
                return []
            events = (88395,72978) if mid == 10043 else (465908,)
        state = copy.deepcopy(self.store.state)
        state.story_opening['bits'] = step+1
        self.store._commit(state)
        packets = [build_generic_event(0,scene.event,cue) for cue in events]
        if mid==10044:
            packets.append(build_system_chat('山寺演出结束后，可用退出话本返回九华。',server_time=int(self.store.wall_clock())))
        return packets
