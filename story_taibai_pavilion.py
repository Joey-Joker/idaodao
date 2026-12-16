"""太白追剑主线，弑剑阁、元允河及古祭坛。"""
from math import hypot

from story_dialogue import SchoolBattle,ScenePath


class SwordPavilion(SchoolBattle):
    batch_spans=((1,0,5),(7,5,11),(14,11,21),(25,21,36),
                 (41,36,46),(52,46,56),(63,56,66))
    combat_steps=(*range(1,6),*range(7,13),*range(14,24),*range(25,40),
                  *range(41,51),*range(52,62),*range(63,73))
    panels={1:347350,7:347353,14:347356,25:347359,41:347362,52:347365,63:347368}
    speeches={0:((5.5,347338),(0,347350)),6:((2,1436),),13:((3,1458),),
              24:((7.32,1476),),40:((4.5,1490),),51:((11,1508),),
              62:((7,1520),),73:((7,1532),)}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        self.path=ScenePath(self,'168')
        if self.step==76:
            x,y,_,layer,*_=self.stage['arrival'][-1]
            dungeon.c.npcs.points['168'].update(x=x,y=y,layer=layer)

    def start(self):
        if self.step in self.combat_steps:
            return [self.cue(self.panels[max(n for n in self.panels if n<=self.step)])]
        if self.step==74:return [self.cue(347371)]
        if self.step in (75,76):return [self.cue(347581)]
        return []

    def scene(self,step):
        d=self.d
        if step==75:return self.path.poll(self.stage['arrival'])
        world=d.c.npcs
        messenger=world.points['168']['actor']
        if messenger not in world.visible:return []
        if step==74:
            sample=d._sample()
            if not sample:return []
            x,y,_,layer=sample[0]
            if layer or hypot(x-334800,y-378000)>650:return []
            return self.dialogue([(1,[self.cue(336279,messenger)]),(1,[self.cue(342395)])])
        if step!=76:raise ValueError(f'未知的弑剑阁桥段 {step}')
        if world.points['113']['actor'] not in world.visible:return []
        return self.dialogue([(12.5,[self.cue(347565,messenger),self.cue(5177)]),
                              (1,[self.cue(339573),self.cue(344744)]),(2.62,[self.cue(340420)]),
                              (4,[self.cue(339577),self.cue(335237)]),(3,[self.cue(344812)])])

    def leave(self):
        return [self.cue(344934)]


class YuanYunhe(SchoolBattle):
    batch_spans=((2,0,6),(9,6,13),(17,13,18))
    combat_steps=(*range(2,8),*range(9,16),*range(17,23))
    speeches={8:((4.5,123),),16:((8.878,149),)}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        self.path=None
        if self.step==24:
            x,y,_,layer,*_=self.stage['actor_paths']['126'][-1]
            dungeon.c.npcs.points['126'].update(x=x,y=y,layer=layer)

    def start(self):
        if 9<=self.step<=15:return [self.cue(1535)]
        if 17<=self.step<=22:return [self.cue(1541)]
        return []

    def scene(self,step):
        world=self.d.c.npcs
        if step in (1,23):
            slot='278' if step==1 else '126'
            if self.path is None:self.path=ScenePath(self,slot)
            packets=self.path.poll(self.stage['actor_paths'][slot])
            if self.step!=step:self.path=None
            return packets
        if step==0:
            actor=world.points['278']['actor']
            if actor not in world.visible:return []
            return self.dialogue([(2,[self.cue(1515)]),(1,[self.cue(1523,actor)])])
        if step!=24:raise ValueError(f'未知的元允河桥段 {step}')
        actor=world.points['126']['actor']
        if actor not in world.visible:return []
        return self.dialogue([(2,[self.cue(1361,actor)]),(4,[self.cue(1365)]),(5,[self.cue(1371)])])

    def leave(self):
        return []


class AltarBattle(SchoolBattle):
    batch_spans=((2,0,4),)
    combat_steps=(2,3,4,5,8)
    speeches={}

    def start(self):
        if self.step==0:return [self.cue(42653)]
        if 2<=self.step<=5:return [self.cue(42661)]
        if self.step==8:return [self.cue(53859)]
        if self.step==11:return [self.cue(63213)]
        return []

    def scene(self,step):
        from story_places import ALTAR_SUMMIT
        d=self.d
        world=d.c.npcs
        def voice(cue,slot):
            return self.cue(cue,world.points[str(slot)]['actor'])
        if step==0:
            sample=d._sample()
            if not sample:return []
            x,y,_,layer=sample[0]
            if layer or hypot(x-315777,y-291522)>3054.308594:return []
            self.advance()
            return []
        if step==1:
            if world.points['277']['actor'] not in world.visible:return []
            return self.dialogue([(1.8,[self.cue(68310)]),(3,[voice(68336,277)]),(3,[voice(68344,278)]),
                (4.6,[self.cue(68352),voice(68358,277)]),(5,[voice(68368,278)]),(4.5,[voice(68378,277)]),
                (4.8,[voice(68398,278)]),(4,[voice(68412,277)]),(3,[self.cue(68420)]),
                (1.67,[voice(68426,278)]),(3.2,[voice(68454,277)])])
        if step==6:
            return self.dialogue([(5.48,[voice(68466,367)]),(5.145,[voice(68474,369)]),(4,[voice(68482,367)]),
                (3.3,[self.cue(81513),self.cue(68502),voice(80783,367)]),(1,[voice(68582,367)]),
                (1,[self.cue(68534),voice(68590,369)]),(2,[voice(68598,369)]),(2.5,[self.cue(68540),self.cue(68548)])])
        if step==7:
            p=d.context['location']
            # Travel.poll_replies 允许在原目标10000范围内保存落地采样。
            if ((p['map_id'],p['layer'])!=(ALTAR_SUMMIT['map_id'],ALTAR_SUMMIT['layer'])
                    or hypot(p['x']-ALTAR_SUMMIT['x'],p['y']-ALTAR_SUMMIT['y'])>=10000):
                import uuid
                return d.c.travel.change_instance(dict(ALTAR_SUMMIT),dict(d.context,location=dict(ALTAR_SUMMIT)),
                    uuid.uuid4().hex+uuid.uuid4().hex,replace_instance=True)
            if world.points['373']['actor'] not in world.visible:return []
            return self.dialogue([(2,[self.cue(81129)]),(1.45,[voice(53807,373)]),(3.2,[voice(53817,374)]),
                (3.2,[voice(53827,374)]),(2,[voice(53837,373)]),(8.5,[voice(53845,374)]),
                (2,[self.cue(53853),self.cue(53859)])])
        if step==9:
            return self.dialogue([(3.5,[self.cue(78225,d.boss['actor'] if d.boss else 0)])])
        if step==10:
            if world.points['370']['actor'] not in world.visible:return []
            return self.dialogue([(1.8,[self.cue(80793)]),(3,[voice(56362,370)]),
                (3,[self.cue(56371),voice(56378,372)]),(6,[self.cue(81555),voice(57585,371)]),
                (9.4,[self.cue(78593),self.cue(81552),voice(57594,373)]),
                (6.5,[self.cue(61839),voice(57603,371)]),(3,[voice(63207,372)]),
                (6,[voice(63162,370)]),(2,[self.cue(63213)])])
        if step!=11:raise ValueError(f'未知的古祭坛桥段 {step}')
        p=world.interaction_point(world.talking) if world.talking else None
        if not p or (p['instance_id'],p['template_id'])!=(373,20103048):return []
        self.advance()
        return [self.cue(80761,p['actor'])]

    def leave(self):
        return [self.cue(42673)]
