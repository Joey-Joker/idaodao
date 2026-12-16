"""盘龙镇黑巾众、钱宅战斗与密钥下落。"""
from native_system_chat import build_system_chat
from story_dialogue import ScenePath
from story_hangzhou import HangzhouEncounter
from story_places import PANLONG_TOWN


class PanlongTown(HangzhouEncounter):
    spec=PANLONG_TOWN
    stop=39980
    combat_steps=(*range(1,23),25,*range(27,45),*range(48,72),*range(73,78))
    panels=((22,18941),(25,19661),(44,19671),(71,19840),(77,19976))
    # 阶段24的洪麟从屋顶落地；上官与金玉使各自在原步点停下与玩家交谈。
    paths={24:('9765',0,None),45:('9986',0,2),47:('9986',1,None),
           78:('9985',0,4),80:('9985',3,None)}
    speeches={
        0:((3,43444),(6,43476),(0,18941)),
        23:((5,186989),(2,186996),(9,187003),(5,187007),(0,187012)),
        26:((0,19671),),
        46:((2,61212),(2,61219),(4,61223),(5,61228),(6,61232),
            (2,61236),(6,61241),(2,61245),(6,61249),(4,61257),(0,61271)),
        72:((10,187064),),
        79:((8,33587),),
        81:((0,60229),(4,34971)),
    }
    speakers={186989:'9765',61223:'9986',61232:'9986',61241:'9986',61249:'9986',33587:'9985'}

    def __init__(self,dungeon):
        super().__init__(dungeon)
        self.movement=None
        for start,end,slot,index in ((46,47,'9986',1),(79,80,'9985',3)):
            if start<=self.step<=end:
                x,y,_,layer,*_=self.stage['npc_paths'][slot][index]
                dungeon.c.npcs.points[slot].update(x=x,y=y,layer=layer)

    def poll(self,combat):
        d=self.d
        step=self.step
        if d.store.state.travel['pending']:return []
        if step==self.spec.done:return d.c.instances._leave(b'panlong-town:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return combat()
        if step in self.combat_steps:return self.fight(combat)
        if step in self.paths:
            slot,start,end=self.paths[step]
            route=self.stage['npc_paths'][slot][start:end]
            packets=[]
            if self.movement is None:
                self.movement=ScenePath(self,slot)
                if step==45:packets.append(self.cue(186951))
                if step==78:packets.append(self.cue(39757))
            packets.extend(self.movement.poll(route))
            if self.step!=step:self.movement=None
            return packets
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            self.last_panel={0:18941,23:19661,26:19671,46:19840,72:19976}.get(step)
            return []
        world=d.c.npcs
        slot={46:'9986',79:'9985'}.get(step)
        if slot:
            guide=world.points[slot]
            if world.talking!=guide['actor'] or not world.interaction_point(guide['actor']):
                if self.shown==step:return []
                self.shown=step
                name='上官小仙' if step==46 else '金玉使'
                hint=f"【盘龙惩凶】前往（{round(guide['x']/100)}，{round(guide['y']/100)}），与{name}交谈。"
                packets=[build_system_chat(hint,server_time=int(d.store.wall_clock()))]
                if step==79 and guide['actor'] in world.visible:packets.append(self.cue(57572,guide['actor']))
                return packets
        lines=[]
        for duration,cue in self.speeches[step]:
            speaker=self.speakers.get(cue)
            actor=world.points[speaker]['actor'] if speaker else 0
            if actor and actor not in world.visible:
                if step==23 and self.shown!=step:
                    self.shown=step
                    return [self.cue(19661),build_system_chat('【盘龙惩凶】前往镇北（2471，1597），查看屋顶上的洪麟。',server_time=int(d.store.wall_clock()))]
                return []
            lines.append((duration,[self.cue(cue,actor)]))
        return self.dialogue(lines)
