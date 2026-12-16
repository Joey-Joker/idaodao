"""神威捉拿江风、刑堂公审。"""
import math

from native_dungeon_packets import build_unit_dead
from native_system_chat import build_system_chat
from static.dungeons.designer_event_protocol import full_data
from story_dialogue import SceneDialogue,ScenePath,SceneTracks,SchoolBattle
from story_opening import SCHOOLS


class CaptureJiangfeng(SchoolBattle):
    combat_steps=(4,)
    speeches={}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        self.routes=self.stage['actor_paths']
        self.walks={}
        self.last_count=None
        for k,route in self.routes.items():
            index=0
            if k=='316' and self.step>=2:index=3 if self.step<=3 else -1
            if k=='385' and self.step>=2:index=1 if self.step<=3 else 2 if self.step<=5 else -1
            if k not in ('316','385') and self.step>=(6 if k=='671' else 2):index=-1
            x,y,_,layer,*_=route[index]
            dungeon.c.npcs.points[k].update(x=x,y=y,layer=layer)

    def start(self):
        return [self.cue(362349)]

    def poll(self,combat):
        packets=super().poll(combat)
        count=int(self.step>=5)
        if self.last_count==count or self.d.store.state.travel['pending']:return packets
        self.last_count=count
        slots=[0]*32
        slots[1]=count
        return [full_data(self.spec.event,self.d.context['created'],event_ints=slots),*packets]

    def words(self,who,line):
        return build_system_chat(f'【{who}】{line}',server_time=int(self.d.store.wall_clock()))

    def scene(self,step):
        d=self.d
        world=d.c.npcs
        if step in (1,3,5):
            routes=self.routes
            if step==1:
                tracks={k:v for k,v in routes.items() if k not in ('316','385','671')}
                tracks.update({'316':routes['316'][:4],'385':routes['385'][:2]})
            elif step==3:tracks={'316':routes['316'][3:],'385':routes['385'][1:3]}
            else:tracks={'385':routes['385'][2:],'671':routes['671']}
            if not self.walks:self.walks={k:ScenePath(self,k) for k in tracks}
            packets=[]
            for k,route in tracks.items():
                walk=self.walks[k]
                if not walk.finished:packets+=walk.poll(route,advance=False)
            if all(w.finished for w in self.walks.values()):
                self.advance()
                self.walks.clear()
            return packets
        if step==0:
            sample=d._sample()
            if not sample or sample[0][3] or math.dist(sample[0][:2],(147401,283123))>3800:return []
            if world.points['316']['actor'] not in world.visible:return []
            return self.dialogue([(2,[self.cue(256398),self.cue(362561)]),(3,[self.cue(73650)]),
                (2,[self.words('捉拿江风','屋檐上传来一阵脚步声，是江风！')])])
        if step==2:
            if not {world.points[k]['actor'] for k in ('385','316')}<=world.visible:return []
            return self.dialogue([(6.8,[self.words('江风','要事？！当我是三岁小孩么！杀了你之后，你江爷爷就要远走高飞啦！')]),
                (3,[self.cue(257384),self.cue(73840)]),(7.7,[self.words('韩莹莹',self.stage['guard_line'])]),
                (3,[self.cue(255702)]),(5.6,[self.cue(256405),self.words('江风','就凭你？！今天都是你坏我好事！老子死也要拉你垫背！')])])
        if step==6:
            if world.points['385']['actor'] not in world.visible:return []
            return self.dialogue([(6,[self.words('韩莹莹','我这就将这叛徒押见堡主，你可与我一同前往观看公审。')]),(5,[self.cue(362541)])])
        raise ValueError(f'未知的捉拿江风桥段 {step}')

    def leave(self):
        return [self.cue(341749)]


class JiangfengTrial(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        stage=SCHOOLS[2]['stages']['1871']
        self.speeches=stage['speeches']
        self.scene_start=None
        self.after_stab=0
        self.offsets=[0.]
        for speech in self.speeches:self.offsets.append(self.offsets[-1]+sum(row[2] for row in speech))
        routes=stage['actor_paths']
        self.tracks={}
        for k,route in routes.items():
            # 殿中人物原路自开审计时。追凶者、刺客、报信人及受令弟子各自从相应对白出发。
            when=3 if k in ('106','107') else 4 if k=='393' else 5 if k in (
                '105','122','123','124','125','126','127','128','129') else 1
            if k=='107':
                start=stage['ambush_origin']
                victim=routes['112'][0]
                offset=self.offsets[1]
                route=[[*start,450,0,0],[*victim[:4],450,6,0],*route]
            else:offset=self.offsets[when-1]
            self.tracks.setdefault(offset,{})[k]=route
        self.tracks={offset:SceneTracks(dungeon,group) for offset,group in self.tracks.items()}

    def start(self):
        return [self.cue(75007),self.cue(114885)]

    def poll(self):
        d=self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:return []
        step=self.step
        if step==7:
            slots=[0]*32
            slots[9]=1
            return [full_data(self.spec.event,d.context['created'],event_ints=slots),
                    *d.c.instances._leave(f'jiangfeng-trial:{d.instance}'.encode())]
        world=d.c.npcs
        if step==0:
            sample=d._sample()
            master=world.points['391']
            if (not sample or sample[0][3]!=master['layer'] or master['actor'] not in world.visible
                    or math.dist(sample[0][:2],(master['x'],master['y']))>500):return []
            self.advance()
            return []
        if self.scene_start is None:self.scene_start=d.clock()-self.offsets[step-1]
        elapsed=d.clock()-self.scene_start
        packets=[]
        for offset,track in self.tracks.items():
            if elapsed>=offset:packets+=track.poll(elapsed-offset)
        if d.clock()<self.after_stab:return packets
        if self.next_line:
            if step==2 and len(self.lines)==1 and d.clock()>=self.next_line:
                self.advance()
            due=self.play_due()
            if due is not None:
                if step==2 and due and not self.lines:
                    self.after_stab=self.next_line
                    self.next_line=0
                return [*packets,*due]
            self.advance()
            self.next_line=0
            return packets
        if step==6:return [*packets,*self.dialogue([(5,[self.cue(115422)])])]
        speech=self.speeches[step-1]
        actors={slot:world.points[str(slot)]['actor'] for _,slot,_ in speech}
        if not set(actors.values())<=world.visible:return packets
        lines=[]
        for cue,slot,delay in speech:
            line=[self.cue(cue,actors[slot])]
            if cue==115185:line.append(build_unit_dead(actors[112],timestamp=int(d.store.wall_clock())))
            lines.append((delay,line))
        return [*packets,*self.dialogue(lines)]

    def leave(self):
        return [self.cue(109353)]
