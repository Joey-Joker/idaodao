"""杭州淬剑谷的求见、修钥、两轮来袭和燕南飞收尾。"""
from math import hypot

from native_system_chat import build_system_chat
from story_dialogue import ScenePath
from story_hangzhou import HangzhouEncounter
from story_places import SWORD_FORGE


class SwordForge(HangzhouEncounter):
    spec=SWORD_FORGE
    stop=3091
    panels=()
    combat_steps=(*range(3,18),*range(19,49),50)
    hints={0:'去谷口（3141，1786）求见孔雀。',1:'向孔雀（3151，1785）出示受损的秘钥。',
           2:'前往锻造处（3070，1730）等候修钥。',51:'回到锻造处看看孔雀。',
           53:'与燕南飞（3077，1732）商议下一步。'}

    def __init__(self,dungeon):
        super().__init__(dungeon)
        self.walk=ScenePath(self,'10037')
        if self.step==53:
            x,y,_,layer,*_=self.stage['yan_path'][-1]
            dungeon.c.npcs.points['10037'].update(x=x,y=y,layer=layer)

    def poll(self,combat):
        d=self.d
        world=d.c.npcs
        step=self.step
        if d.store.state.travel['pending']:return []
        if step==self.spec.done:return d.c.instances._leave(f'sword-forge:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:return combat()
        if step in self.combat_steps:return self.fight(combat)
        if step==52:return self.walk.poll(self.stage['yan_path'])
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            return []
        if step in self.hints and self.shown!=step:
            self.shown=step
            return [build_system_chat('【淬剑之殇】'+self.hints[step],server_time=int(d.store.wall_clock()))]
        if step in (0,2,51):
            sample=d._sample()
            if not sample:return []
            x,y,_,layer=sample[0]
            cx,cy=(314146,178579) if step==0 else (307027,173035)
            if layer or hypot(x-cx,y-cy)>1000:return []
        if step in (1,53):
            slot='10005' if step==1 else '10037'
            actor=world.points[slot]['actor']
            if world.talking!=actor or not world.interaction_point(actor):return []
        speakers={0:(10004,10005),2:(10039,10008),18:(10038,10039),49:(10036,10038,10039),51:(10037,)}
        if any(world.points[str(slot)]['actor'] not in world.visible for slot in speakers.get(step,())):return []
        def say(cue,slot):return self.cue(cue,world.points[str(slot)]['actor'])
        if step==0:
            return self.dialogue([(4.8,[self.cue(9869),self.cue(65)]),(5,[self.cue(1843)]),
                (5,[self.cue(1844)]),(4,[say(75,10004)]),(4,[self.cue(1849),self.cue(79)]),
                (5,[say(84,10004)]),(8,[self.cue(89)]),(6,[say(95,10004)]),(5,[self.cue(100)]),
                (3,[say(105,10004)]),(5,[say(110,10005)]),(5,[self.cue(124)]),
                (4,[say(129,10005),say(9895,10005)]),(4,[self.cue(138)]),(4,[say(143,10005)]),
                (3,[self.cue(1860),say(8195,10005)]),(.5,[self.cue(1863)])])
        if step==1:return self.dialogue([(5,[say(3130,10005),self.cue(32)])])
        if step==2:
            return self.dialogue([(2,[self.cue(2266)]),(5,[say(3355,10039)]),
                (8,[self.cue(2294),self.cue(2298),say(3154,10008)]),(7,[self.cue(7306),self.cue(2316)]),
                (6,[self.cue(2320),say(9733,10008)])])
        if step==18:return self.dialogue([(6,[say(9743,10039)]),(4,[say(9747,10038)])])
        if step==49:
            return self.dialogue([(1.8,[self.cue(9854)]),(2,[self.cue(9810),say(9813,10039)]),
                (4,[say(9819,10036)]),(2,[self.cue(9821),say(9826,10036)]),(5.6,[say(9832,10039)]),
                (5.6,[say(9837,10036)]),(2,[say(3285,10039)]),(1.4,[say(8122,10038),self.cue(8126)]),
                (6,[say(3291,10036)]),(5,[self.cue(3297)]),(4.5,[say(3303,10036)]),(.5,[self.cue(3313)])])
        if step==51:return self.dialogue([(1.8,[self.cue(3051)])])
        if step!=53:raise ValueError(f'未知的淬剑谷桥段 {step}')
        return self.dialogue([(9,[self.cue(5619),say(5631,10037)]),(4,[self.cue(3067)]),
            (7,[say(3073,10037)]),(7,[say(3079,10037)]),(.5,[self.cue(3091)])])
