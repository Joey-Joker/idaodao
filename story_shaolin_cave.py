"""佛洞禅心。灵境的打坐教学和原NPC功能树。"""
import copy

from identity_fishing_regions import contains_row
from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response,build_npc_leave_talk
from story_dialogue import SceneDialogue
from story_places import CHAN_CAVE


# 八条回答路径各有不同的原对话文本，末项都触发事件组11。
FAREWELLS={2013004905,2013004907,2013004910,2013004912,2013004916,2013004918,2013004921,2013004923}

# 佛洞 AreaCfg 300003 为寻僧区，300002 为靠近和打坐区域，均在第0层。
FIND_MONK = dict(shape='AREA_SHAPE_CIRCLE', x=121449, y=224031, radius=300)
MEDITATION_AREA = dict(shape='AREA_SHAPE_CIRCLE', x=122520, y=225757, radius=400)


def answer(inst,req):
    npc,function=req['npc'],req['function_id']
    state=inst.mall.store.state
    ctx=inst.context
    point=inst.npcs.interaction_point(npc)
    if (not inst.gameplay or not ctx or (ctx['plane_id'],ctx['map_id'],ctx['phase'])!=(CHAN_CAVE.plane,13812,'active')
            or state.story_opening.get('quest')!=CHAN_CAVE.quest or state.story_opening['bits']!=3
            or state.travel['pending'] or state.powers[0][0]<=0 or inst.npcs.talking!=npc or not point
            or (point['template_id'],point['instance_id'])!=(20130049,2) or req['params']):
        return [build_npc_function_response(npc,function,error=-1)]
    packets=[build_npc_function_response(npc,function,error=0)]
    if function in FAREWELLS:
        updated=copy.deepcopy(state)
        updated.story_opening['bits']=4
        inst.mall.store._commit(updated)
        inst.npcs.talking=None
        packets.append(build_npc_leave_talk(npc))
    return packets


class ChanCave(SceneDialogue):
    # 靠近与打坐面板共用第4槽，进入打坐后按第二个目标计数。
    panel_slots = (2, 4, 4, 6)
    lines_by_step={
        0:((0,657135,0),(5,657140,0),(0,657143,0)),
        1:((0,657107,0),(2,656870,0),(11.072,656873,2),(0,653690,0)),
        2:((0,657095,0),(3.09,656997,2),(9,656881,0),(2,656999,2),(7,656890,0),(3,657001,0),
           (4,656898,0),(0,657184,0),(4,657003,2),(5,657006,0),(13.594,657008,2),
           (4,657011,0),(9.992,657014,2),(0,657187,0),(2,657017,0),(0,657098,0),(4.282,657056,2)),
        4:((6.149,657116,2),(5,657123,0)),
    }

    def __init__(self, dungeon, scene):
        super().__init__(dungeon, scene)
        self.seated_minute = False
        self.panel_step = None

    def hint(self):
        text=('到佛洞深处（1214，2240）寻找灵境。','走近灵境（1225，2258）。',
              '在灵境身边打坐六十秒，听他讲禅。','与灵境交谈，回答佛理。')[self.step]
        return build_system_chat('【佛洞禅心】'+text,server_time=int(self.d.store.wall_clock()))

    def start(self):
        return [*self._sync_panel(), self.cue(649226), self.cue(649231), *([self.hint()] if self.step<4 else [])]

    def poll(self):
        d=self.d
        if d.store.state.travel['pending']:return []
        if self.step==CHAN_CAVE.done:return d.c.instances._leave(b'chan-cave:'+str(d.instance).encode())
        step = self.step
        panels = self._sync_panel()
        packets = self._poll_stage()
        if self.step != step and self.step < CHAN_CAVE.done:
            panels.extend(self._sync_panel())
        return [*panels, *packets]

    def _poll_stage(self):
        d = self.d
        if self.step==3:return []
        world=d.c.npcs
        monk=world.points['2']['actor']
        if self.step==2 and not self.seated_minute:
            story=d.c.calendar.force_quick.story
            sample=world._refresh_native_position()
            if sample and sample['position'][3] == 0 and contains_row(MEDITATION_AREA, sample['physical_position']):
                self.seated_minute=story.meditated(d.store.state.story_opening,{'target':60},instance=d.instance)
            else:
                story.meditation=None
            if story.meditation is None:
                if self.next_line:
                    self.next_line=0
                    self.lines.clear()
                    return [self.cue(657098),self.hint()]
                return []
        if d.store.state.powers[0][0]<=0:return []
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            if self.step==2 and not self.seated_minute:return []
            self.advance()
            self.next_line=0
            return [self.hint()] if self.step<4 else []
        if monk not in world.visible:return []
        if self.step in (0,1):
            sample=world._refresh_native_position()
            area = FIND_MONK if self.step == 0 else MEDITATION_AREA
            if (not sample or sample['position'][3] != 0
                    or not contains_row(area, sample['physical_position'])):
                return []
        return self.dialogue([(delay,[self.cue(cue,monk if slot else 0)]) for delay,cue,slot in self.lines_by_step[self.step]])

    def leave(self):
        return [self.cue(657098),self.cue(648909)]
