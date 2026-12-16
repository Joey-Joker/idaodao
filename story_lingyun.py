from identity_fishing_regions import contains_row
from native_system_chat import build_system_chat
from story_dialogue import SceneDialogue
from story_places import LINGYUN,SNOW_FLIGHT,QINGLIAN
from travel_state import school_flight_career


class FlightLesson(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        self.speaking = False
        self.panel_step = None

    def start(self):
        return [*self._sync_panel(), self.hint()]


# 万象丹青阁和长生梦笔生花原 AreaCfg 300004，均在第0层。
LINGYUN_INTRO_AREA = dict(shape='AREA_SHAPE_CIRCLE', x=194297, y=192163, radius=300)
QINGLIAN_INTRO_AREA = dict(shape='AREA_SHAPE_CIRCLE', x=164120, y=273809, radius=300)


class LingyunLesson(FlightLesson):
    panel_slots = (6, 2, 3, 4)

    def __init__(self, dungeon, spec=LINGYUN):
        super().__init__(dungeon, spec)

    def hint(self):
        hints = (('去梦笔生花找李青莲。','听听师兄有何吩咐。','尝试施展四段大轻功！','飞至大荒台，寻找李青莲。')
                 if self.spec==QINGLIAN else ('去丹青阁找云中君。','听听阁主有何吩咐。','尝试施展四段大轻功！','飞至摘星亭，寻找云中君。'))
        return build_system_chat('【一飞冲天】'+hints[self.step],server_time=int(self.d.store.wall_clock()))

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == self.spec.done:
            return d.c.instances._leave(b'lingyun:'+str(d.instance).encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        step = self.step
        panels = self._sync_panel()
        packets = self._poll_stage()
        if self.step != step:
            panels.extend(self._sync_panel())
        return [*panels, *packets]

    def _poll_stage(self):
        d = self.d
        world = d.c.npcs
        if self.step == 0:
            sample = world._refresh_native_position()
            area = QINGLIAN_INTRO_AREA if self.spec == QINGLIAN else LINGYUN_INTRO_AREA
            if (not sample or sample['position'][3] != 0 or world.points['5']['actor'] not in world.visible
                    or not contains_row(area, sample['physical_position'])):
                return []
            self.advance()
            return [self.hint()]
        if self.step == 1:
            if self.speaking:
                packets = self.play_due()
                if packets is not None:
                    return packets
                self.advance()
                self.speaking=False
                profile,_ = d.c.prepare_identity_profile(d.store.state)
                return [*d.c.sync_shenbing_profile(profile),self.hint()]
            actor = world.points['5']['actor']
            if actor not in world.visible:
                return []
            self.speaking = True
            # Common_162569678 的自述与云中君的 Chat 37077–37085。
            lines = ((6,(693834,693863,784923)),(5,(784929,)),(3,(693767,)),(4,(784935,)),
                     (3,(789313,)),(12,(784940,)),(5,(784945,)),(18,(789320,)),(2,(789325,)),
                     (15,(694081,789339)),(2,(784955,)),(10,(784959,)),(2,(784964,)),
                     (10,(784968,)),(4,(784973,)),(4,(784977,)),(3,(693846,785005,793044)))
            if self.spec==QINGLIAN:
                # Common_154454508，李青莲的Chat 2409585至2409596及玩家回应。
                lines=((9,(693834,693863,784923)),(4,(784929,)),(3,(785027,693767,)),(11,(784935,)),
                       (3,(784940,)),(2,(784945,)),(9,(694081,784950)),(2,(784955,)),(8,(784959,)),
                       (2,(784964,)),(9,(784968,)),(4,(784973,)),(4,(784977,)),(0,(693846,785005)))
            return self.dialogue([(duration,[self.cue(number,actor) for number in cues])
                                  for duration,cues in lines])
        if self.step == 3 and self.speaking:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            return []
        if self.step == 3 and world.talking == world.points['6']['actor'] and world.interaction_point(world.talking):
            if self.spec==QINGLIAN:
                self.speaking=True
                actor=world.talking
                return self.dialogue([(3,[self.cue(769459),self.cue(693973,actor)]),(3,[self.cue(693977)]),
                                      (5,[self.cue(693980,actor)]),(9,[self.cue(693988)]),(6,[self.cue(793005)])])
            self.advance()
            return [self.cue(769459)]
        return []

    def leave(self):
        return [self.cue(652744)]


# 雪衣轻功场景 13952 的 AreaCfg 300002，位于第0层。
SNOW_CEMETERY = dict(shape='AREA_SHAPE_CIRCLE', x=299225, y=280039, radius=500)


class SnowFlightLesson(FlightLesson):
    panel_slots = (2, 3, 4)

    def __init__(self, dungeon):
        super().__init__(dungeon, SNOW_FLIGHT)

    def hint(self):
        hints=('等咒哥查看经脉。','召唤妹妹，试用四段大轻功。','飞至血衣墓场，寻找信娘与咒哥。')
        return build_system_chat('【一飞冲天】'+hints[self.step],server_time=int(self.d.store.wall_clock()))

    def poll(self):
        d=self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:return []
        if self.step==self.spec.done:
            return d.c.instances._leave(b'snow-flight:'+str(d.instance).encode())
        packets = self._sync_panel()
        if self.step == 1:
            return packets
        world=d.c.npcs
        if self.speaking:
            due = self.play_due()
            if due is not None:
                return [*packets, *due]
            self.advance()
            self.speaking=False
            packets.extend(self._sync_panel())
            if self.step==1:
                profile,_=d.c.prepare_identity_profile(d.store.state)
                return [*packets, *d.c.sync_shenbing_profile(profile), self.cue(694650), self.hint()]
            return [*packets, self.cue(692013)]
        slots=('2','3') if self.step==0 else ('4','5')
        xin,zhou=(world.points[s]['actor'] for s in slots)
        if xin not in world.visible or zhou not in world.visible:
            return packets
        if self.step==0:
            lines=((7,693905,zhou),(3,693908,xin),(6,693919,0),(4,694624,xin),(3,693936,0),
                   (11,693946,xin),(3,693938,0),(12,693949,xin),(3,693940,0),(13,693952,xin),
                   (6,693942,0),(0,318916,0),(5,693955,xin),(3,693944,0))
        else:
            sample=world._refresh_native_position()
            if (not sample or sample['position'][3] != 0
                    or not contains_row(SNOW_CEMETERY, sample['physical_position'])):
                return packets
            lines=((3,693973,xin),(3,693977,0),(6,693980,xin),(3,693988,0),(10,693984,zhou),(5,693991,0))
        self.speaking=True
        return [*packets, *self.dialogue([(duration,[self.cue(cue,actor)]) for duration,cue,actor in lines])]

    def leave(self):
        return [self.cue(692013)]


def require_snow_sister(state,scope):
    sister=state.get('career_sister_owner',{})
    entity=sister.get('entity')
    if not entity or sister['pending'] or entity['hp'][0]<=0 or tuple(sister['scope'])!=tuple(scope):
        raise ValueError('请先召唤妹妹，再施展雪衣大轻功。')


def credit_flight(proposed,status,stage,changes,*,career=None):
    # 技能服务只在本位面实际发出飞行移动的 DEFAULT 阶段调用。进度与技能回执同笔落盘。
    instance=proposed.travel['instance']
    lesson = {13952:(SNOW_FLIGHT,1),13960:(QINGLIAN,2),521721:(LINGYUN,2)}.get(instance['map_id'])
    if lesson:
        progress, key = proposed.story_opening, 'bits'
        scene,training=lesson
        if instance['plane_id']!=scene.plane or progress.get('quest')!=scene.quest or progress[key]!=training:
            return False
    else:
        if career is None or school_flight_career(instance) != career or instance['school_flight'] != 1:
            return False
        progress, key, training = instance, 'school_flight', 1
    if stage == 1 or stage == status.get('lingyun_stage',0)+1:
        status['lingyun_stage'] = stage
        if stage == 3:
            current,maximum = proposed.powers[1]
            # 起步10，四段依次消耗50、100、200、220。初始上限520不足以连用。
            if maximum < 580 and current < 220:
                changes[1] = proposed.powers[1] = (min(220,maximum,current+580-maximum),maximum)
        if stage == 4:
            progress[key] = training+1
            return True
    return False
