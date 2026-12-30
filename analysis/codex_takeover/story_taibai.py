"""太白沉剑之试。"""
from bisect import bisect_left

from native_system_chat import build_system_chat
from story_dialogue import SceneDialogue,ScenePath,approach


class SwordTrial(SceneDialogue):
    batch_spans=((1,0,5),(7,5,10),(13,10,15))
    combat_steps=(*range(1,6),*range(7,12),*range(13,18),20)
    speeches={
        0:((15.549,5758,None),),
        6:((6.15,8184,None),),
        12:((4,8213,None),),
        18:((5,318177,None),(1,329729,None),(5,329734,'189')),
        21:((10,6839,None),(5,9994,'owner'),(2,332423,'owner'),(2,329983,None)),
        23:((2.575,329987,None),(3,6855,None),(2,332413,'15'),(2,332409,'189'),
            (19.234,6862,None),(2,327658,None),(19.865,327668,None),(0,316866,None),
            (0,331347,None),(5,331091,None)),
    }
    panels={1:336031,7:336034,13:336037,20:336040}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SCHOOLS
        from story_dungeon import battle_rows
        self.stage=SCHOOLS[1]['stages']['3606']
        dungeon.rows=battle_rows(self.stage['combat_points'])
        dungeon.index=bisect_left(self.combat_steps,self.step)
        from story_school_step_wave import SchoolStepWave
        self.wave=SchoolStepWave(dungeon,self.batch_spans,{},combat_steps=self.combat_steps)
        self.path=None
        self.outside=False
        self.ready_at=dungeon.clock()+5 if self.step==0 else 0
        for slot,after in (('189',20),('15',23)):
            if self.step>=after:
                x,y,_,layer,*_=self.stage['actor_paths'][slot][-1]
                dungeon.c.npcs.points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        if self.step==self.spec.done:return []
        packets=[self.cue(331336)]
        if self.step==0:packets.append(self.cue(336028))
        elif self.step in self.combat_steps:
            first=max(k for k in self.panels if k<=self.step)
            packets.append(self.cue(self.panels[first]))
        return packets

    def on_platform(self,physical):
        x,y,layer,radius=self.stage['arena']
        return physical[3]==layer and (physical[0]-x)**2+(physical[1]-y)**2<=radius**2

    def poll(self,combat):
        if self.d.store.state.travel['pending']:return []
        return self.wave.cleanup()+self._poll(combat)

    def _poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:return []
        step=self.step
        if step==self.spec.done:return d.c.instances._leave(b'taibai-trial:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return combat()
        world=d.c.npcs
        if step in self.combat_steps:
            packets=combat()
            if self.step!=step:return packets
            if not d._sample():
                if not self.outside:
                    self.outside=True
                    packets.append(build_system_chat('【沉剑之试】回到剑坪（2714，3402）继续比试。',server_time=int(d.store.wall_clock())))
                return packets
            self.outside=False
            if self.wave.active(step) is None:
                packets.extend(approach(self,self.stage['approaches']))
            else:
                self.z_factor=d.entry_sample(d.scene,d.mall.actor,d.context['map_id'])['z_factor']
                previous=d.boss
                try:
                    for node in d.dungeon_units.values():
                        if node['hp'][0]>0:
                            d.boss=node
                            packets.extend(approach(self,self.stage['approaches']))
                finally:
                    d.boss=previous
            return packets
        if step in (19,22):
            slot='189' if step==19 else '15'
            if self.path is None:self.path=ScenePath(self,slot)
            packets=self.path.poll(self.stage['actor_paths'][slot])
            if self.step!=step:
                self.path=None
                if step==19:packets.extend((self.cue(318217),self.cue(323250),self.cue(336040)))
            return packets
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            return []
        if step==0:
            sample=d._sample()
            if not sample or not self.on_platform(sample[0]) or d.clock()<self.ready_at:return []
        lines=[]
        for duration,cue,slot in self.speeches[step]:
            actor=world.owner if slot=='owner' else world.points[slot]['actor'] if slot else 0
            if slot and slot!='owner' and actor not in world.visible:return []
            lines.append((duration,[self.cue(cue,actor)]))
        return self.dialogue(lines)

    def leave(self):
        return [self.cue(331339)]
