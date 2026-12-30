"""神威地鞘营。原事件 15002 的教学、守营和金鼓暗号。"""
from bisect import bisect_left
import copy
import math

import entity_protocol as wire
from native_item_effects import build_power_sync
from native_system_chat import build_system_chat
from skill_protocol import build_cast_visual_probe
from static.dungeons.designer_event_protocol import full_data
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import ScenePath


class DiqiaoCamp(CollectingDialogue):
    batch_spans=((21,8,22),(37,22,40))
    combat_steps = (*range(2,18,2), *range(21,35), *range(37,55), 56, 64)
    drums = (
        StoryObject(40002,10106024,'金鼓',(164141,263175,16172),331,900202,2000,200),
        StoryObject(40003,10106026,'金鼓',(163822,261962,16170),0,900202,2000,200),
    )
    areas = {0:(171669,262548,500),20:(163882,258910,2000),36:(165492,253276,1481.517578),
             57:(165249,249202,191.621994),58:(164261,262743,519.145325),
             62:(165249,249202,191.621994),65:(165249,249202,191.621994)}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS
        stage=SCHOOLS[2]['stages']['1909']
        dungeon.rows=battle_rows(stage['combat_points'])
        self.routes=stage['actor_paths']
        self.entities={}
        self.objects={}
        self.walks={}
        if self.step in (1,19):
            x,y,_,layer,*_=self.routes['330'][1 if self.step==1 else -1]
            dungeon.c.npcs.points['330'].update(x=x,y=y,layer=layer)
        self.reported_capture=False
        self.panel=None
        self.shown=None
        if self.step==18 and not dungeon.context['dead']:
            self.practice(16)
        dungeon.index=bisect_left(self.combat_steps,self.combat_step())
        from story_school_step_wave import SchoolStepWave
        self.wave=SchoolStepWave(dungeon,self.batch_spans,{},combat_steps=self.combat_steps,
            fallback_index=lambda step:bisect_left(self.combat_steps,step&~1 if 2<=step<18 else step)
                if (step&~1 if 2<=step<18 else step) in self.combat_steps else None)

    def combat_step(self):
        return self.step & ~1 if 2<=self.step<18 else self.step

    def practice(self,step):
        d=self.d
        state=copy.deepcopy(d.store.state)
        current,maximum=state.powers[4]
        state.powers[4]=max(current,min(500,maximum)),maximum
        state.story_opening['bits']=step
        d.store._commit(state)
        d.effect.powers[4]=state.powers[4]
        return build_power_sync(d.store.actor,{4:state.powers[4]})

    def defeated(self,row,slot):
        step=row['bits']
        teaching=2<=step<18
        if (row['quest']!=self.spec.quest or (step & ~1 if teaching else step)!=self.combat_steps[self.d.index]
                or self.d.rows[self.d.index]['boss_id']!=slot):
            raise ValueError('地鞘营击败目标与当前桥段不符')
        row['bits']+=2 if teaching else 1

    def advance(self):
        step=self.step
        if step==59 or step==62:
            state=copy.deepcopy(self.d.store.state)
            if step==62:
                state.story_opening['bits']=self.spec.done
                state.travel['instance']['phase']='complete'
            else:
                state.story_opening['bits']=60 if self.entity.instance==40003 else 63
            self.d.store._commit(state)
            self.d.c.npcs.talking=None
        else:
            super().advance()
            if step==65:self.reported_capture=True

    def handle(self,mid,inner):
        if self.step==59 and mid==wire.ACTIVATE_REQ:
            selected=wire.decode_activate(inner,self.d.mall.actor)
            for actor in selected:
                if actor in self.entities:
                    if len(selected)!=1 or (self.finish_at is not None and actor!=self.entity.actor):
                        return [wire.build_activate_notify(actor,self.d.mall.actor,-1)]
                    self.objects[59],self.entity=self.entities[actor]
                    break
        return super().handle(mid,inner)

    def collection_finished(self,step):
        chosen=self.objects.pop(step)
        packets=[wire.build_leave(actor) for actor,(obj,_) in self.entities.items() if obj!=chosen]
        self.entities.clear()
        return packets

    def leave(self):
        packets=self.cancel()
        return [*packets,*(wire.build_leave(actor) for actor in self.entities),self.cue(341459)]

    def start(self):
        if 2<=self.step<18:
            return [build_power_sync(self.d.store.actor,{4:self.d.store.state.powers[4]})]
        return []

    def progress(self):
        step=self.step
        counts=[0]*32
        for slot,threshold in ((1,2),(3,19),(4,21),(5,35),(6,37),(9,57),(10,58),(11,60),(18,66)):
            counts[slot-1]=int(step>=threshold)
        counts[6]=len(self.wave.completed_rows(22,32))
        counts[7]=len(self.wave.completed_rows(32,40))
        counts[16]=int(step==65 or self.reported_capture)
        section=next(cue for end,cue in ((1,108623),(18,108626),(20,108627),(35,108628),(36,108629),
            (56,108630),(57,108631),(60,108632),(62,108634),(64,108633),(66,108635)) if step<=end)
        if step==66 and not counts[16]:section=108634
        if self.panel==(counts,section):return []
        self.panel=counts,section
        return [full_data(self.spec.event,self.d.context['created'],event_ints=counts),self.cue(section)]

    def poll(self,combat):
        if self.d.store.state.travel['pending']:return []
        return self.wave.cleanup()+self._poll(combat)

    def _poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:return []
        step=self.step
        packets=self.progress()
        if step in (18,self.spec.done):
            if step==18:packets.append(build_system_chat('【地鞘遭袭】再找韩思思演练，用星河倒卷命中最后一名援军。',server_time=int(d.store.wall_clock())))
            return [*packets,*d.c.instances._leave(f'diqiao:{d.instance}'.encode())]
        if d.store.state.powers[0][0]<=0:
            return [*packets,*self.cancel(),*combat()]
        key=self.combat_step()
        if key in self.combat_steps:
            if key!=self.shown:
                self.shown=key
                p=d.rows[d.index]['position']
                hint=f"【地鞘遭袭】前往（{round(p['x']/100)}，{round(p['y']/100)}）迎敌。"
                if key<18 and not step%2:hint+='用星河倒卷命中西夏援军。'
                packets.append(build_system_chat(hint,server_time=int(d.store.wall_clock())))
            return [*packets,*combat()]
        if step==59:
            if not self.entities:
                for obj in self.drums:
                    entity=self.create_entity(obj)
                    self.entities[entity.actor]=obj,entity
                    packets.append(wire.build_enter(entity))
            elif self.finish_at is not None:
                packets+=self.collect()
            return packets
        if self.next_line:
            due=self.play_due()
            if due is not None:return [*packets,*due]
            walkers={0:('330',),1:('330',),35:('131',),36:('705','706'),55:('707',),63:('710',)}.get(step)
            if walkers:
                self.next_line=0
                self.walks={slot:ScenePath(self,slot) for slot in walkers}
            else:
                self.advance()
                self.next_line=0
                return packets
        if step==61 and not self.walks:self.walks={'709':ScenePath(self,'709')}
        if self.walks:
            for slot,walk in self.walks.items():
                route=self.routes[slot]
                if step==0:route=route[:2]
                if step==1:route=route[1:]
                if not walk.finished:packets+=walk.poll(route,advance=False)
            if all(walk.finished for walk in self.walks.values()):
                if step==1:
                    learned=self.practice(2)
                    self.walks.clear()
                    return [*packets,learned,d.c.active[0].learn_packet]
                self.advance()
                self.walks.clear()
                if step==36:packets.extend([self.cue(316695),self.cue(97989)])
                if step==61:packets.append(self.cue(79467))
            return packets
        if step in self.areas:
            sample=d._sample()
            x,y,r=self.areas[step]
            if not sample or sample[0][3]!=0 or math.dist(sample[0][:2],(x,y))>r:return packets
        world=d.c.npcs
        slot={0:'330',1:'330',19:'330',35:'131',36:'706',55:'707',57:'708',60:'709',62:'708',63:'710',65:'708'}.get(step)
        actor=world.points[slot]['actor'] if slot else 0
        if slot and actor not in world.visible:return packets
        lines={
            0:((6.6,349192),),1:((1,73953),(6,74759),(4,346851),(1,74781)),
            19:((4,100346),(0,100354)),20:((0,108628),),35:((5,74901),(0,74913)),
            36:((1,76454),(2,364645)),55:((0,108471),(4,341252),(3,105351)),
            57:((5,75935),(5,75986),(4,75993),(0,75940)),58:((4,364005),),
            60:((0,102973),(0,364636),(2,364616),(3,81319),(0,323045)),
            62:((6,96376),(5,96382),(4,96388),(6,96394),(5,314286)),
            63:((0,102970),(0,364594),(2,364632),(0,319360),(5,331875)),
            65:((6,79810),(4,357413),(6,79847),(6,332454)),
        }[step]
        speech=[(delay,[self.cue(cue,actor)]) for delay,cue in lines]
        if step==1:
            from native_dungeon_packets import build_unit_dead
            trainees=[world.points[str(slot)]['actor'] for slot in (678,679,680,681,682)]
            if not set(trainees)<=world.visible:return packets
            d.flow=(d.flow+1)&65535
            speech.insert(1,(2,[build_cast_visual_probe(15400001,actor,d.flow,routine=0x101,targets=trainees)]))
            speech.insert(2,(1,[build_unit_dead(a,timestamp=int(d.store.wall_clock())) for a in trainees]))
        return [*packets,*self.dialogue(speech)]
