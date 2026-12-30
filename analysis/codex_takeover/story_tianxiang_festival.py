"""天香花朝节前的试伞与放灯。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


DUEL_ENTRY = dict(shape='AREA_SHAPE_CIRCLE',x=182209,y=138384,radius=300)


class UmbrellaDuel(SceneDialogue):
    panel_slots = (2,)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[7]['stages'][str(spec.quest)]
        self.path = stage['guide_path']
        self.trainee, = battle_rows(stage['combat_points'])
        # 唐青铃在原表是天香人物，仅切磋时投影为可交战阵营。
        self.trainee['original_definition']['attributes'].update(dwGang='9',dwAttitude='2')
        self.wave = SceneWave(dungeon,radians(269))
        self.panel_step = None
        self.fighting = False
        self.walk = None
        point = dungeon.c.npcs.points['2477']
        point['story_steps'] = (0,1,3)
        if self.step>=2:
            point.update(x=self.path[-1][0],y=self.path[-1][1])

    def start(self):
        return self.sync_panel()

    def sync_panel(self):
        packets = self._sync_panel(step=int(self.step>=3))
        fighting = self.step==2
        if fighting!=self.fighting:
            packets.append(self.d._camp([self.trainee] if fighting else ()))
            self.fighting = fighting
        return packets

    def defeated(self,row,slot):
        if (row['quest'],row['bits'],slot)!=(self.spec.quest,2,2477):
            raise ValueError('香伞玄机战斗与当前阶段不符')
        row['bits']=3

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==self.spec.done:
            return d.c.instances._leave(f'tianxiang-umbrella:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        step = self.step
        if step==2:
            if not d.dungeon_units:
                sample = d._sample()
                if sample:
                    packets.extend(self.wave.spawn([self.trainee],sample[1][2]))
            return packets
        if d.dungeon_units:
            packets.extend(build_npc_leave(actor) for actor in d.dungeon_units)
            d.dungeon_units.clear()
        if step==0:
            sample = d._sample()
            if sample and sample[0][3]==0 and contains_row(DUEL_ENTRY,sample[0][:3]):
                self.advance()
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return packets

        world = d.c.npcs
        actor = world.points['2477']['actor']
        if step==1:
            now = d.clock()
            if self.walk is None:
                self.walk = SceneTracks(d,{'2477':self.path})
                self.walk_started = now
            elapsed = now-self.walk_started
            packets.extend(self.walk.poll(elapsed))
            if elapsed<self.walk.times['2477'][-1]:
                return packets
        if actor not in world.visible:
            return packets
        # Common_143387124 的原对白、断伞演出与五秒倒计时。
        lines = ((3,56,actor),(3,61,0)) if step==1 else (
            (2,128,actor),(2,137,actor),(2,143,0),(3,149,actor),(7,155,actor),(5,159,0))
        return [*packets,*self.dialogue([(duration,[self.cue(cue,who)]) for duration,cue,who in lines])]

    def leave(self):
        packets = [self.cue(182)]
        if self.step==2:
            packets.append(self.d._camp(()))
        return packets


class FlowerFestival(SceneDialogue):
    def start(self):
        # 原首镜1.8秒，字幕1003于39.5秒开始并持续3秒。
        return self.dialogue(((1.8,[self.cue(32),self.cue(918),self.cue(58)]),
                              (42.5,[self.cue(267)]),
                              (.5,[self.cue(273),self.cue(925),self.cue(241)])))

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==self.spec.done:
            return d.c.instances._leave(f'tianxiang-festival:{d.instance}'.encode())
        due = self.play_due()
        if due is not None:
            return due
        self.advance()
        return []

    def leave(self):
        return [self.cue(354)]
