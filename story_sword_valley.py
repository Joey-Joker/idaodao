"""唐二与铸神谷。原事件19002的八块面板、人物巡路和剑碑。"""
from native_system_chat import build_system_chat
from static.dungeons.designer_event_protocol import full_data
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import ScenePath
from story_hangzhou import HangzhouEncounter
from story_places import SWORD_VALLEY


class SwordValley(HangzhouEncounter,CollectingDialogue):
    spec=SWORD_VALLEY
    stop=334104
    panels=()
    # 起止进度均含在内。第三项为原面板的计数槽。
    waves=((1,4,3),(5,14,6),(16,20,8),(21,32,1),(33,33,2),(37,45,10),
           (47,50,13),(51,51,14),(53,66,15),(68,73,24),(74,74,16))
    combat_steps=tuple(step for first,last,_ in waves for step in range(first,last+1))
    objectives=((14,334080),(33,334083),(35,334084),(45,334085),(66,334086),
                (74,334089),(77,334087),(79,334088))
    objects={76:StoryObject(40001,10105503,'剑碑',(160854,288793,20482),268,900201,2000,250)}
    areas={15:(140701,272402,3298.507568),46:(161524,281064,3895.879883),
           67:(170040,284310,1000),78:(151389,280525,1000)}
    # 列出原巡路在各幕中使用的起止点，第二个下标同 Python 切片。
    walks={0:{1052:(0,None)},15:{k:(0,None) for k in (1073,1074,1076,1156,1157)},
           34:{1127:(0,3),1154:(0,None)},36:{1127:(2,None)},
           46:{1131:(0,None),1133:(0,None)},75:{1153:(0,9)},77:{1153:(8,None)}}
    camera_actors={0:1052,34:1127,46:1131,67:1146,75:1153}
    speeches={
        0:((0,335574,0),(3,335577,0),(0,242044,0)),
        15:((2.583,335516,1082),(4,334138,0),(2.205,314621,1080)),
        34:((0,229021,0),(2,229025,0),(0,229043,0)),
        35:((3.836,335520,1127),(8.231,335281,1155),(3.43,335285,1127)),
        46:((0,205399,0),(1,205403,0),(5.175,320150,1133),(10.947,320156,1132),
            (0,203356,0),(4,288697,0),(4,294544,0)),
        52:((4,292973,0),),67:((0,335414,0),(1,335417,0),(17.6,322770,0),(0,335426,0)),
        75:((0,307337,0),(1,307341,0),(0,307363,0)),
        77:((4,335180,0),(4.21,335186,1153),(0,335190,1153),(2,335196,0),
            (6,335202,0),(2.599,335208,1153),(2.496,335218,1153),(4,335274,0)),
    }

    def __init__(self,dungeon):
        super().__init__(dungeon)
        self.paths={}
        self.running=None
        self.panel_state=None
        for stage,actors in self.walks.items():
            for slot,(first,end) in actors.items():
                k=str(slot)
                route=self.stage['actor_paths'][k][first:end]
                if stage<=self.step:
                    pos=route[0 if stage==self.step else -1]
                    dungeon.c.npcs.points[k].update(x=pos[0],y=pos[1],layer=pos[3])

    def start(self):
        return [self.cue(335447)]

    def progress(self):
        step=self.step
        cue=next(c for last,c in self.objectives if step<=last)
        counts=[0]*32
        for first,last,slot in self.waves:
            counts[slot-1]=max(0,min(step,last+1)-first)
        counts[27],counts[17]=int(step>35),int(step>76)
        if self.panel_state==(cue,counts):return []
        changed=self.panel_state is None or cue!=self.panel_state[0]
        self.panel_state=(cue,counts)
        data=full_data(self.spec.event,self.d.context['created'],event_ints=counts)
        return [data,self.cue(cue)] if changed else [data]

    def follow(self,step):
        world=self.d.c.npcs
        packets=[]
        for slot,(walk,route) in self.paths.items():
            if walk.finished:continue
            before=walk.leg
            first=walk.ready_at is None and before==1 and step not in (36,77)
            packets+=walk.poll(route,advance=False)
            points=([route[0]] if first else [])+([route[walk.leg-1]] if walk.leg>before else [])
            for point in points:
                if point[7]:
                    line=self.stage['path_dialogue'][str(point[7])]
                    name=world.points[slot]['definition']['name']
                    packets.append(build_system_chat(f'【{name}】{line}',server_time=int(self.d.store.wall_clock())))
        return packets

    def collection_finished(self,step):
        return []

    def poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:return []
        packets=self.progress()
        step=self.step
        if step==self.spec.done:return [*packets,*d.c.instances._leave(f'sword-valley:{d.instance}'.encode())]
        if d.store.state.powers[0][0]<=0:return [*packets,*self.cancel(),*combat()]
        if step in self.combat_steps:return [*packets,*self.fight(combat)]
        if step==76:return [*packets,*self.collect()]
        world=d.c.npcs
        if self.running!=step:
            if step in self.areas:
                cx,cy,radius=self.areas[step]
                sample=d._sample()
                if not sample or sample[0][3] or (sample[0][0]-cx)**2+(sample[0][1]-cy)**2>radius**2:return packets
            if step==35:
                qi=world.points['1155']['actor']
                if world.talking!=qi or not world.interaction_point(qi):return packets
            camera=self.camera_actors.get(step)
            if camera and world.points[str(camera)]['actor'] not in world.visible:return packets
            speech=self.speeches.get(step,())
            if any(slot and world.points[str(slot)]['actor'] not in world.visible for _,_,slot in speech):return packets
            self.running=step
            self.paths={str(k):(ScenePath(self,str(k)),self.stage['actor_paths'][str(k)][a:b])
                        for k,(a,b) in self.walks.get(step,{}).items()}
            lines=[(delay,[self.cue(cue,world.points[str(slot)]['actor'] if slot else 0)]) for delay,cue,slot in speech]
            if lines:packets+=self.dialogue(lines)
        elif self.next_line:
            due=self.play_due()
            if due is None:self.next_line=0
            else:packets+=due
        # 唐二在剑碑前回应叶知秋的千里传音，话说完后才离去。
        if step!=77 or not self.next_line:packets+=self.follow(step)
        if not self.next_line and all(w.finished for w,_ in self.paths.values()):self.advance()
        return packets
