"""天香《白鹭为洲》18023 的引路、古筝演出和返程。"""
from identity_fishing_regions import contains_row
from story_dialogue import SceneDialogue, SceneTracks


# AreaCfg 240683924 的300861。两处原触发标记重叠，开场采用第一处。
INTRO_AREA = dict(shape='AREA_SHAPE_CIRCLE',x=160793,y=88398,radius=300)

# Common_164893669 的原镜头时长恰好覆盖约61.578秒琴曲。
RECITAL = ((9.8,174),(9.8,463),(9.8,467),(9.8,471),(11.8,475),(11.8,479))


class BailuStory(SceneDialogue):
    panel_slots = (2,)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SCHOOLS

        self.panel_step = None
        self.walk = None
        self.route = SCHOOLS[7]['stages'][str(spec.quest)]['guide_path']
        points = dungeon.c.npcs.points
        points['2464']['story_steps'] = (0,)
        points['2462']['story_min_progress'] = 1

    def start(self):
        return [*self._sync_panel(step=int(self.step>=2)),self.cue(527)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==self.spec.done:
            return d.c.instances._leave(f'tianxiang-bailu:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []

        step = self.step
        movement = []
        if step==0 and self.walk is not None:
            elapsed = d.clock()-self.walk_started
            movement = self.walk.poll(elapsed)
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*movement,*due]
            if step==0 and elapsed<self.walk.times['2464'][-1]:
                return movement
            self.advance()
            self.next_line = 0
            return [*movement,*self._sync_panel(step=int(self.step>=2))]

        world = d.c.npcs
        if step==0:
            sample = d._sample()
            actor = world.points['2464']['actor']
            if (not sample or sample[0][3]!=0 or not contains_row(INTRO_AREA,sample[0][:3])
                    or actor not in world.visible):
                return []
            self.walk = SceneTracks(d,{'2464':self.route})
            self.walk_started = d.clock()
            return self.dialogue(((9.17,[self.cue(318,actor)]),(2,[self.cue(197)]),(6.019,[self.cue(202,actor)])))
        if step==1:
            return self.dialogue([(seconds,[self.cue(cue)]) for seconds,cue in RECITAL])
        return self.dialogue(((5,[self.cue(234)]),(.5,[self.cue(267),self.cue(254)]),(0,[self.cue(238)])))

    def leave(self):
        return [self.cue(112)]
