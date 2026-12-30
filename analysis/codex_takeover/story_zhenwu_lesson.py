"""真武16302。一云子破阵示范、弟子演练重华技、沿隐仙道下山。"""
import copy
import math

from native_dungeon_packets import build_unit_dead
from native_item_effects import build_power_sync
from native_system_chat import build_system_chat
from skill_protocol import build_cast_visual_probe
from story_dialogue import SceneDialogue


def defeated(row,index,slot,expected_slot):
    # 演练三十人期间最低位记录本段有无杀意技实际命中。
    bits=row['bits']
    if 2<=bits<62:
        expected_index=(bits-2)//2
        increment=2
    elif 64<=bits<88:
        expected_index=30+bits-64
        increment=1
    else:
        raise ValueError('当前桥段没有待击败的隐仙道敌人')
    if row['quest']!=30613 or index!=expected_index or slot!=expected_slot:
        raise ValueError('隐仙道击败目标与当前进度不符')
    row['bits']+=increment


class TiandiLesson(SceneDialogue):
    opening=((0,48),(5,60),(3.2,1377),(6.018,413),(3,82),(6.546,941),(4.538,947))
    lesson=((3,647),(9.004,653),(0,770))
    descent=((5,190),(7,195),(0,530))

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SCHOOLS
        from story_dungeon import battle_rows
        dungeon.rows=battle_rows(SCHOOLS[0]['stages']['30613']['combat_points'])
        if self.step==62 and not dungeon.context['dead']:
            # 三十人均败而未用授招命中。重新入场只陪练最后一人，保留此前成果。
            self.grant_training(60)
        bits=self.step
        dungeon.index=min(54,30+bits-64) if bits>=64 else max(0,(bits-2)//2)
        self.announced=None

    def grant_training(self,bits):
        d=self.d
        state=copy.deepcopy(d.store.state)
        current,maximum=state.powers[4]
        pair=(max(500,current),maximum)
        state.powers[4]=pair
        state.story_opening['bits']=bits
        d.store._commit(state)
        d.effect.powers[4]=pair

    def directions(self):
        bits=self.step
        if bits==0:hint='前往太极道场（2048，3116），看一云子演示天地不仁。'
        elif bits==1:hint='听一云子传授真武杀意技。'
        elif 2<=bits<62:
            p=self.d.rows[(bits-2)//2]['position']
            instruction='已用天地不仁命中。' if bits%2 else '用天地不仁命中一名滋事者。'
            hint=f'{instruction}前往（{round(p["x"]/100)}，{round(p["y"]/100)}），教训毛贼与剑痞。'
        elif bits==62:hint='尚需用天地不仁命中。回到入口再练最后一人。'
        elif bits==63:hint='沿隐仙道追赶其余滋事者。'
        elif 64<=bits<88:
            p=self.d.rows[30+bits-64]['position']
            hint=f'前往（{round(p["x"]/100)}，{round(p["y"]/100)}），驱逐下山途中的滋事者。'
        else:return []
        if hint==self.announced:return []
        self.announced=hint
        return [build_system_chat('【天地不仁】'+hint,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        packets=self.directions()
        if 2<=self.step<62 and not self.step%2:
            packets.extend((self.cue(1143),build_power_sync(self.d.store.actor,{4:self.d.store.state.powers[4]})))
        return packets

    def poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:return []
        bits=self.step
        if bits in (62,self.spec.done):
            return [*self.directions(),*d.c.instances._leave(b'tiandi-lesson:'+str(d.instance).encode())]
        if 2<=bits<62 or 64<=bits<88:return [*self.directions(),*combat()]
        if d.store.state.powers[0][0]<=0:return []
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            if bits==1:
                self.grant_training(2)
                self.next_line=0
                return [d.c.active[0].learn_packet,*self.start()]
            self.advance()
            self.next_line=0
            return self.directions()
        if bits==88:
            cue=(1383,1381,1379)[d.c.profile['_role_gender']]
            return self.dialogue(((5.8,[self.cue(cue)]),))
        if bits==63:return self.dialogue([(delay,[self.cue(cue)]) for delay,cue in self.descent])
        world=d.c.npcs
        master=world.points['115']['actor']
        if master not in world.visible:return self.directions()
        if bits==1:
            return self.dialogue([(delay,[self.cue(cue,master if cue==653 else 0)]) for delay,cue in self.lesson])
        sample=world._refresh_native_position()
        if not sample or world.position[3]!=0:return self.directions()
        x,y=sample['physical_position'][:2]
        if (x-204747)**2+(y-311596)**2>650**2:return self.directions()
        crowd=[p['actor'] for p in world.points.values() if p['instance_id']>=1000970]
        if not {world.points['452']['actor'],*crowd}<=world.visible:return self.directions()
        lines=[(delay,[self.cue(cue,master if cue in (413,941,947) else 0)]) for delay,cue in self.opening]
        d.flow=(d.flow+1)&65535
        direction=math.atan2(311596-313253,204747-201121)
        lines.extend(((2,[build_cast_visual_probe(18117001,master,d.flow,routine=0x101,
                        caster_direction=direction,targets=crowd)]),
                      (1,[build_unit_dead(actor,timestamp=int(d.store.wall_clock())) for actor in crowd]),
                      (0,[self.cue(1130)])))
        return self.dialogue(lines)

    def leave(self):
        return [self.cue(770)]
