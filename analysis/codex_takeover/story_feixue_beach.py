"""江南飞雪滩，协助齐落梅解围。"""
from story_dialogue import ScenePath
from story_jiangnan import JiangnanBattle
from story_places import FEIXUE_BEACH


class FeixueBeach(JiangnanBattle):
    objective_steps={7:19}
    kill_slots={20105529:2,20105530:3,20105535:4,20105533:5,20105564:6}
    spec=FEIXUE_BEACH
    stop=268045
    combat_steps=(*range(1,8),*range(10,15),16,17)
    panels=((7,259927),(14,90760),(17,94884))

    def __init__(self,dungeon):
        super().__init__(dungeon)
        self.retreat=ScenePath(self,'1086')
        self.depart=ScenePath(self,'1090')

    def start(self):
        packets=[self.cue(259072)]
        if self.step==0:packets.append(self.cue(259333))
        return packets

    def scene_poll(self,combat):
        d=self.d
        step=self.step
        if d.store.state.travel['pending']:return []
        if step==self.spec.done:return d.c.instances._leave(f'feixue:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:return combat()
        if step in self.combat_steps:return self.fight(combat)
        if step==9:return self.retreat.poll(self.stage['1086_path'])
        if step==19:return self.depart.poll(self.stage['1090_path'])
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            return []
        world=d.c.npcs
        if step==0:
            sample=d._sample()
            if not sample:return []
            x,y,_,layer=sample[0]
            if layer or abs(x-77693)>4358.442871 or abs(y-227460)>5009.722168:return []
            qi=world.points['1086']['actor']
            guard=world.points['1060']['actor']
            if qi not in world.visible or guard not in world.visible:return []
            return self.dialogue([(1,[self.cue(258858),self.cue(258854)]),(5,[self.cue(239370,guard)]),
                (4,[self.cue(229772,qi)]),(2,[self.cue(271756),self.cue(270506)]),(0,[self.cue(90703,qi)])])
        if step==8:
            qi=world.points['1086']['actor']
            if qi not in world.visible:return []
            return self.dialogue([(7,[self.cue(93554)]),(1,[self.cue(263483,qi)]),
                                  (3,[self.cue(227082)]),(3,[self.cue(283716)])])
        if step==15:
            return self.dialogue([(2,[self.cue(281925)]),(2,[self.cue(281937)]),(2,[self.cue(281947)])])
        if step==18:
            qi=world.points['1090']['actor']
            if self.shown!=step:
                self.shown=step
                return [self.cue(282359)]
            if world.talking!=qi or not world.interaction_point(qi):return []
            return self.dialogue([(3,[self.cue(95010)]),(3,[self.cue(283734)]),(3,[self.cue(254983,qi)])])
        if step!=20:raise ValueError(f'未知的飞雪滩桥段 {step}')
        return self.dialogue([(4,[self.cue(254991)])])
