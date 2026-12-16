"""杭州主线《夜照天星》，天星阁守卫与秘库失图。"""
from math import hypot

from native_system_chat import build_system_chat
from story_hangzhou import HangzhouEncounter
from story_places import TIANXING_VAULT


class TianxingVault(HangzhouEncounter):
    spec=TIANXING_VAULT
    stop=143362
    combat_steps=(*range(1,8),*range(9,16),17,18,*range(20,59))
    panels=((7,210420),(15,210068),(18,210071),(34,18782),(47,18788),(58,18794))
    # 每项为原Common回调、说话人物实例和原Chat气泡或字幕时长。
    dialogue_steps={
        0:((59640,9777,5),(59646,9797,8),(174524,9806,7),(59652,9797,9),(59658,9806,5),
           (59664,9797,7),(59670,9806,4),(59676,9797,9),(59682,9806,6),(59688,9796,15),
           (59694,9796,5),(59700,9796,5),(94385,10001,5),(94390,9797,2),(210635,9777,5),
           (94396,9797,5),(174537,10001,5)),
        8:((210051,9806,5),),
        16:((210633,10001,5),),
        19:((210645,9806,7),(210654,9796,0),(210151,9797,2),(210154,9796,5),
            (210168,0,.5),(210171,9796,8),(210613,9796,5)),
        59:((210466,0,1),(210477,10010,5.6),(210485,10003,2.8),(210490,10010,2.5),
            (210495,10003,7.3),(210500,10010,1),(210505,10003,7.2),(210510,10010,4.3),
            (210515,10003,1.2),(210520,10011,1.6),(210525,10003,5.1),(210532,0,1.8),
            (210535,9804,4.2),(210540,0,.5),(210547,0,1),(210555,0,73),(210563,0,.5)),
        60:((210579,10013,7.6),(210582,0,3),(210585,10013,6.3),(210589,0,7),
            (210592,10013,2.8),(210595,0,3),(210598,10013,3.4)),
    }
    directions={
        0:(21497,'随莫川进庄，到阁前（3109，1130）听商会商议。'),
        19:(210136,'回到阁前（3109，1130），听黄金生决定是否开启秘库。'),
        59:(60574,'到秘库前（3109，1130）保护黄金生。'),
        60:(210563,'与燕南飞（3104，1148）交谈，查明图谱下落。'),
    }

    def start(self):
        return [self.cue(206937),self.cue(206943)]

    def poll(self,combat):
        d=self.d
        step=self.step
        if d.store.state.travel['pending']:return []
        if step==self.spec.done:return d.c.instances._leave(f'tianxing:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:return combat()
        if step in self.combat_steps:return self.fight(combat)
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            return []
        if step in self.directions and self.shown!=step:
            self.shown=step
            panel,hint=self.directions[step]
            return [self.cue(panel),build_system_chat('【夜照天星】'+hint,server_time=int(d.store.wall_clock()))]
        world=d.c.npcs
        if step in (0,19,59):
            sample=d._sample()
            if not sample:return []
            x,y,_,layer=sample[0]
            if layer or hypot(x-310852,y-113003)>2000:return []
        if step==60:
            yan=world.points['10013']['actor']
            if world.talking!=yan or not world.interaction_point(yan):return []
        lines=self.dialogue_steps[step]
        actors={slot:world.points[str(slot)]['actor'] for _,slot,_ in lines if slot}
        if any(actor not in world.visible for actor in actors.values()):return []
        return self.dialogue([(delay,[self.cue(cue,actors[slot] if slot else 0)]) for cue,slot,delay in lines])
