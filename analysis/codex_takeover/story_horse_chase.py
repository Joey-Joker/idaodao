"""神威驿站借马与原事件15007的追逐。进度以骑手实际经过的路径点为准。"""
import copy
import math

from common_motion_protocol import append_events
from native_buff_protocol import build_buff_add,build_buff_remove
from native_items import EquipmentItem,build_update
from npc_protocol import build_npc_function_response,build_npc_leave_talk
from skill_behavior_protocol import with_behavior
from skill_movement_protocol import MovePoint,build_move_event
from skill_protocol import build_cast_visual_probe
from static.dungeons.designer_event_protocol import full_data
from story_dialogue import SceneDialogue,SceneTracks
from story_places import HORSE_CHASE


def rider_function(inst,req):
    state=inst.mall.store.state
    npc,fn=req['npc'],req['function_id']
    point=inst.npcs.interaction_point(npc) if inst.npcs.talking==npc else None
    slot,template,step={1010206400:(771,10102064,0),1010201401:(749,10102014,16)}[fn]
    ctx=inst.context
    if (not inst.gameplay or req['params'] or not ctx or ctx['phase']!='active'
            or (inst.npcs.map_id,ctx['map_id'],ctx['plane_id'])!=(10305,10305,HORSE_CHASE.plane)
            or state.story_opening.get('quest')!=HORSE_CHASE.quest or state.story_opening['bits']!=step
            or state.travel['pending'] or state.powers[0][0]<=0
            or not point or (point['instance_id'],point['template_id'])!=(slot,template)):
        return [build_npc_function_response(npc,fn,error=-1)]
    draft=copy.deepcopy(state)
    draft.story_opening['bits']=step+1
    if step==16:draft.travel['instance']['phase']='complete'
    inst.mall.store._commit(draft)
    inst.npcs.talking=None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc)]


def route_times(route):
    elapsed=[0.]
    for a,b in zip(route,route[1:]):
        elapsed.append(elapsed[-1]+a[6]+math.dist(a[:3],b[:3])/b[4])
    return elapsed


class HorseChase(SceneDialogue):
    # 镜头与喊话取自 Common_16229212，沿原路的弯道、跳跃和援军出现处分段播放。
    cues={1:(80862,53204,63001,58268),2:(64019,67546),3:(45620,),4:(45628,),5:(45636,),
          6:(45644,),7:(45650,),8:(45658,),9:(45664,),10:(45674,45682),11:(45690,),
          12:(45700,),13:(45728,)}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SCHOOLS
        stage=SCHOOLS[2]['stages']['19402']
        self.route=stage['ride_path']
        self.pursuit=stage['pursuit_paths']
        self.tracks=SceneTracks(dungeon,{k:[[*p[:5],*p[6:]] for p in route] for k,route in self.pursuit.items()})
        self.times_rider=route_times(self.route)
        self.departure=None
        self.issued=None
        self.riding=False
        self.buff=None
        self.loan_page=None

    def start(self):
        panel=72807 if self.step>=16 else 71765
        counts=[0]*32
        counts[1]=int(self.step>=1)
        counts[4]=int(self.step==self.spec.done)
        return [self.cue(159),full_data(self.spec.event,self.d.context['created'],event_ints=counts),self.cue(panel)]

    def speed(self,value=None):
        from native_career_speed_owner import KEY,decode,encode
        d=self.d
        base,=(p for p in d.c.roles.scene_packets if len(p)==32 and p[4:8]==b'\0\0\r\xa3' and p[22]==11)
        original=decode(base)
        skill_state=d.c.active[0].entry_skills.state or {}
        marker=skill_state.get('status',{}).get(KEY)
        walk,back=marker['effective'] if marker and marker['scope'][2]==d.scene else (original['walk'],original['back'])
        return encode(base,d.mall.actor,walk if value is None else value,back)

    def mount(self):
        from equipment_state import active_container
        from native_mount_status import source_status_parameters
        from native_shared_buff_resources import definition
        from role_fashion_projection import role_fashion_equipment
        d=self.d
        self.riding=True
        state=d.store.state
        equipment=role_fashion_equipment(state,now=d.store.wall_clock())
        packets=[]
        if not equipment[29]:
            self.loan_page=active_container(state.cultivation.get('equipment',{}))
            # 原小灰马作为此次借马的外观，只向该角色投影当前装备栏。
            horse=EquipmentItem(4013001,d.instance,29,0,container=self.loan_page,flags=1)
            packets.append(build_update([horse]))
        skills=d.c.active[0].entry_skills
        active=(skills.state or {}).get('buffs',{}).get(str(d.mall.actor),{})
        if '11017' not in active:
            skills.serial=(skills.serial+1)&0xffffffff
            self.buff=skills.serial
            packets.append(build_buff_add(d.mall.actor,11017,d.mall.actor,self.buff,0,run_forever=True,
                statuses=source_status_parameters(11017,definition(11017))))
        return packets

    def dismount(self):
        if not self.riding:return []
        self.riding=False
        self.issued=None
        d=self.d
        packets=[self.speed()]
        if self.buff is not None:
            packets.append(build_buff_remove(d.mall.actor,11017,self.buff))
            self.buff=None
        if self.loan_page is not None:
            worn=[v for v in d.store.state.equipped if (v.container,v.position)==(self.loan_page,29)]
            packets.append(build_update(worn,clear=[] if worn else [(self.loan_page,29)]))
            self.loan_page=None
        return packets

    def poll(self):
        d=self.d
        if d.store.state.travel['pending']:return []
        step=self.step
        if step==self.spec.done:
            counts=[0]*32
            counts[1]=counts[4]=1
            return [full_data(self.spec.event,d.context['created'],event_ints=counts),
                    *d.c.instances._leave(f'horse-chase:{d.instance}'.encode())]
        if step in (0,16):return []
        if d.store.state.powers[0][0]<=0:return self.dismount()
        if step==15:
            if self.next_line:
                due=self.play_due()
                if due is not None:return due
                self.advance()
                self.next_line=0
                return [self.cue(45792),self.cue(72807)]
            return [*self.dismount(),*self.dialogue([(4,[self.cue(45734)]),(4,[self.cue(45742)]),
                                                      (3,[self.cue(45748)])])]
        sample=d.entry_sample(d.scene,d.mall.actor,10305)
        if not sample:return []
        xyz=sample['physical_position']
        wire=sample['position']
        if not wire[2] or not xyz[2]:return []
        dest=self.route[step-1]
        packets=[] if self.riding else self.mount()
        if self.departure is None:
            elapsed=self.times_rider[max(0,step-2)]
            self.departure=d.clock()-elapsed
            slots=[0]*32
            slots[1]=1
            packets.append(full_data(self.spec.event,d.context['created'],event_ints=slots))
        packets+=self.tracks.poll(d.clock()-self.departure)
        if wire[3]==dest[3] and math.dist(xyz,dest[:3])<=100:
            self.advance()
            self.issued=None
            return packets
        if self.issued==step:return packets
        factor=xyz[2]/wire[2]
        direction=math.atan2(dest[1]-xyz[1],dest[0]-xyz[0])
        end=MovePoint(dest[0],dest[1],round(dest[2]/factor),dest[3])
        start=MovePoint(*map(round,wire))
        d.flow=(d.flow+1)&65535
        cast=build_cast_visual_probe(1108001,d.mall.actor,d.flow,routine=0x101,caster_direction=direction)
        cast=with_behavior(cast,dest[5])
        self.issued=step
        return [*packets,*(self.cue(c) for c in self.cues.get(step,())),self.speed(dest[4]),
                append_events(cast,[build_move_event((start,end),direction)])]

    def leave(self):
        return [*self.dismount(),self.cue(45792),self.cue(31664)]
