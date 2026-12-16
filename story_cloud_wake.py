"""雪衣沼泽苏醒的公共场景演出与任务进度。"""
import copy

from identity_fishing_regions import contains_row
from intro_protocol import build_generic_event
from quest_protocol import build_events
from static.dungeons.designer_event_protocol import actor_membership, fresh_full_data


EVENT = 18711
WAKE_AREA = dict(shape='AREA_SHAPE_CIRCLE',x=244086,y=122374,radius=1000)
# Common_53268703 的 HS、HSF、HSZ 准备、景深、播放及收尾回调。
WAKE_CUES = ((762587,762600,762614,762629),
             (762591,762603,762618,762633),
             (762595,762606,762622,762637))
# 原回调未携带时间轴，离线给播放及淡出各自保留完整时段。
PREPARE_SECONDS = .5
PLAY_SECONDS = 15
RESTORE_SECONDS = .5


class SwampWake:
    def __init__(self,quick):
        self.quick = quick
        self.scene = None

    def _cues(self,*numbers):
        return [build_generic_event(0,EVENT,number) for number in numbers]

    def _leave(self,*numbers):
        self.scene = None
        return [*self._cues(*numbers),actor_membership(self.quick.mall.actor,EVENT,leave=True)]

    def cancel(self):
        if self.scene is None:
            return []
        cues = (762609,) if self.step==1 else ()
        if self.step<3:
            cues += (self.variant[3],762640,762655)
        return self._leave(*cues,762661,762672,761422)

    def poll(self,row):
        quick = self.quick
        c = quick.c
        store = quick.mall.store
        travel = store.state.travel
        world = c.npcs
        valid = (row.get('quest')==16501 and row['bits']==0 and c.scene_ready
                 and c.travel.location['map_id']==world.map_id==10046
                 and not travel['pending'] and not travel['instance'] and store.state.powers[0][0]>0)
        if self.scene is not None and (not valid or self.scene!=world.scene):
            return self.cancel()
        if not valid:
            return []
        now = quick.clock()
        if self.scene is None:
            sample = world._refresh_native_position()
            if not sample or sample['position'][3]!=0 or not contains_row(WAKE_AREA,sample['physical_position']):
                return []
            self.scene = world.scene
            self.variant = WAKE_CUES[c.profile['_role_gender']]
            self.step = 1
            self.next_at = now+PREPARE_SECONDS
            return [fresh_full_data(EVENT,int(now)), actor_membership(quick.mall.actor,EVENT),
                    *self._cues(762577,*self.variant[:2])]
        if now<self.next_at:
            return []
        if self.step==1:
            self.step = 2
            self.next_at = now+PLAY_SECONDS
            return self._cues(762609,self.variant[2])
        if self.step==2:
            self.step = 3
            self.next_at = now+RESTORE_SECONDS
            return self._cues(self.variant[3],762640,762655)
        state = copy.deepcopy(store.state)
        state.story_opening['bits'] = 1
        store._commit(state)
        return [*self._leave(762661,762672),build_events([(1,(16501,0,1,None))])]
