"""太白沉剑池原事件18001。以实际击败及剑履山河命中推进教学。"""
import copy
import math

from native_dungeon_packets import build_unit_dead
from native_item_effects import build_power_sync
from native_system_chat import build_system_chat
from skill_protocol import build_cast_visual_probe
from story_dialogue import SceneDialogue,ScenePath


class SwordPond(SceneDialogue):
    batch_spans=((1,0,10),(12,10,20))
    # 双数与其后一位表示同一名剑客，低位保存本轮是否已用剑履山河命中。
    def combat_index(self,step):
        if 1<=step<=10:return step-1
        if 12<=step<=21:return step-2
        if 24<=step<50:return 20+(step-24)//2
        return None

    def defeated(self,row,slot):
        step=row['bits']
        if (row['quest']!=self.spec.quest or self.combat_index(step)!=self.d.index
                or slot!=self.d.rows[self.d.index]['boss_id']):
            raise ValueError('沉剑池击败目标与当前桥段不符')
        row['bits']+=2 if step>=24 else 1

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS
        stage=SCHOOLS[1]['stages']['3612']
        self.paths=stage['actor_paths']
        dungeon.rows=battle_rows(stage['combat_points'])
        self.path=None
        self.hint_step=None
        if self.step==50 and not dungeon.context['dead']:
            self.practice(48)
        # 重新进入时不复活已完成的刺客或剑客。
        idx=self.combat_index(self.step)
        dungeon.index=idx if idx is not None else sum(n<self.step for n in (*range(1,11),*range(12,22),*range(24,50,2)))
        from story_school_step_wave import SchoolStepWave
        self.wave=SchoolStepWave(dungeon,self.batch_spans,{},fallback_index=self.combat_index)
        if self.step>=53:
            x,y,_,layer,*_=self.paths['269'][-1]
            dungeon.c.npcs.points['269'].update(x=x,y=y,layer=layer)

    def practice(self,step):
        d=self.d
        state=copy.deepcopy(d.store.state)
        current,maximum=state.powers[4]
        state.powers[4]=(max(current,min(500,maximum)),maximum)
        state.story_opening['bits']=step
        d.store._commit(state)
        d.effect.powers[4]=state.powers[4]
        return build_power_sync(d.store.actor,{4:state.powers[4]})

    def start(self):
        step=self.step
        if step==0:return [self.cue(345233)]
        if 1<=step<=10:return [self.cue(345216)]
        if 11<=step<=21:return [self.cue(345223)]
        if step in (22,23):return [self.cue(345226)]
        if 24<=step<50:
            return [self.cue(345236),build_power_sync(self.d.store.actor,{4:self.d.store.state.powers[4]})]
        return []

    def hint(self):
        step=self.step
        if self.hint_step==step:return []
        self.hint_step=step
        if step==51:
            guide=self.d.c.npcs.points['50']['actor']
            return [self.cue(345599,guide)]
        if step==50:
            words='尚需用剑履山河命中。回到入口可继续与最后一名剑客演练。'
        else:
            p=self.d.rows[self.d.index]['position']
            words=f"前往（{round(p['x']/100)}，{round(p['y']/100)}）迎敌。"
            if 24<=step<50 and not step%2:words+='用剑履山河命中剑客。'
        return [build_system_chat('【守护剑池】'+words,server_time=int(self.d.store.wall_clock()))]

    def poll(self,combat):
        if self.d.store.state.travel['pending']:return []
        return self.wave.cleanup()+self._poll(combat)

    def _poll(self,combat):
        d=self.d
        step=self.step
        if d.store.state.travel['pending']:return []
        if step in (50,self.spec.done):
            return [*(self.hint() if step==50 else []),*d.c.instances._leave(b'taibai-sword-pond:'+str(d.instance).encode())]
        if d.store.state.powers[0][0]<=0:return combat()
        if self.combat_index(step) is not None:return [*self.hint(),*combat()]
        if step in (52,54):
            slot='269' if step==52 else '61'
            if self.path is None:self.path=ScenePath(self,slot)
            packets=self.path.poll(self.paths[slot])
            if self.step!=step:self.path=None
            return packets
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            if step==23:
                packet=self.practice(24)
                self.next_line=0
                return [packet,d.c.active[0].learn_packet]
            self.advance()
            self.next_line=0
            return []
        world=d.c.npcs
        master=world.points['50']['actor']
        jin=world.points['269']['actor']
        if step in (0,23,51):
            sample=d._sample()
            if not sample:return []
            x,y,radius={0:(354300,342400,1000),23:(358400,336000,650),51:(362281,335760,454.142334)}[step]
            physical=sample[0]
            if (physical[3]!=0 or math.hypot(physical[0]-x,physical[1]-y)>radius):
                return self.hint() if step==51 and master in world.visible else []
        if step==0:lines=[(5.27,[self.cue(3387)])]
        elif step==11:lines=[(3.43,[self.cue(3392)])]
        elif step==22:lines=[(2,[self.cue(5096)])]
        elif step==23:
            crowd=[p['actor'] for p in world.points.values() if p['template_id']==20103030]
            if not {master,*crowd}<=world.visible:return []
            d.flow=(d.flow+1)&65535
            lines=[(13.935,[self.cue(3400)]),(6,[self.cue(331912)]),
                   (2,[build_cast_visual_probe(16400000,master,d.flow,routine=0x101,targets=crowd)]),
                   (1,[build_unit_dead(a,timestamp=int(d.store.wall_clock())) for a in crowd]),
                   (8.633,[self.cue(21960,master),self.cue(344885)]),(5,[self.cue(345591)])]
        elif step==51:
            if master not in world.visible:return []
            lines=[(2.228,self.hint()),(8.1,[self.cue(341757)])]
        elif step==53:
            if not {master,jin,world.points['61']['actor']}<=world.visible:return []
            lines=[(delay,[self.cue(cue,actor)]) for delay,cue,actor in (
                (1,36,0),(4.46,342016,jin),(5.47,342023,jin),(4.104,341795,master),
                (3,342884,master),(3.66,341831,jin),(1,343933,0),(2.7,341837,master),
                (3,341843,jin),(2.159,341849,master),(1,341857,world.points['61']['actor']),
                (1,341863,0),(4,341871,0))]
        elif step==55:
            if not {master,jin}<=world.visible:return []
            lines=[(delay,[self.cue(cue,actor)]) for delay,cue,actor in (
                (1,341883,master),(4,344048,0),(8.985,341905,master),(5.93,341911,jin),
                (9.678,341917,master),(7.46,341923,jin),(2,341929,master),(4,341947,master))]
        else:raise ValueError(f'未知的沉剑池桥段 {step}')
        return self.dialogue(lines)

    def leave(self):
        return [self.cue(333743)]
