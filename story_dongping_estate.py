"""杭州《东平涤荡》，原事件18013。"""
from identity_fishing_regions import contains_row
from story_dialogue import SceneDialogue, SceneTracks


OBSERVE, WATCH, DESCEND, APPROACH, CONFRONT, ALLIES, CHALLENGE, MOVIE, MOVE_AWAY, AFTERMATH, FLEE, DEPART, DONE = range(13)
GATES = {OBSERVE:'300778',DESCEND:'300133'}
TRACKS = {
    APPROACH:{10265:90245,10266:90246},
    ALLIES:{10267:90247,10268:90248,10269:90249},
    MOVE_AWAY:{55248:90250,55247:90251,55249:90252,10266:90253,10265:90255},
    FLEE:{55246:90254},
}
LINES = {
    WATCH: ((8,4399,0),(1,327,0),(3,341,10265),(3,358,10265),(0,345,10265),(4,366,0),(0,334,0)),
    CONFRONT: ((1,2688,0),(3,2698,10265),(7,394,0),(3,381,10265),(1,4835,0),
               (3,2706,10266),(4,390,0),(4,3109,0)),
    CHALLENGE: ((1,2803,0),(4,3821,10267),(4,3828,10268),(1,4192,0),
                (1,4419,0),(3,4196,10265),(2,4203,0),(1,4819,0)),
    AFTERMATH: ((0,4682,0),(0,4668,0),(1,4638,0),(0,3738,0),(1,3168,0),
                (4,3192,55249),(4,3203,55247),(4,3213,55249),(4,3221,55247),
                (4,3229,55248),(3,3238,0),(4,3244,55247),(4,3460,55249)),
    DEPART: ((0,3482,0),(5,3478,0),(0,3487,0)),
}


class DongpingEstate(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.areas = stage['areas']
        self.movie_seconds = stage['movie_seconds']
        paths = stage['tracks']
        self.tracks = {step:SceneTracks(dungeon,{str(slot):paths[str(route)] for slot,route in entries.items()})
                       for step,entries in TRACKS.items()}
        self.started = self.panel = None

        points = dungeon.c.npcs.points
        points['10265']['story_steps'] = range(OBSERVE,AFTERMATH)
        points['10266']['story_steps'] = range(OBSERVE,AFTERMATH)
        for slot in ('10267','10268','10269'):
            points[slot]['story_steps'] = range(OBSERVE,MOVE_AWAY)
        for slot in ('55247','55248','55249'):
            points[slot]['story_steps'] = range(MOVE_AWAY,DONE)
        points['55246']['story_steps'] = (AFTERMATH,FLEE)
        for step,track in self.tracks.items():
            if step >= self.step:
                continue
            for slot,route in track.routes.items():
                x,y,z,layer,*_ = route[-1]
                points[slot].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def start(self):
        step = self.step
        section = 3 if step<DESCEND else 1
        counts = [0,0,int(step>=DESCEND),int(step>=APPROACH),*([0]*28)]
        state = section,counts
        if self.panel==state:
            return []
        previous,self.panel = self.panel,state
        return self._panel_packets(section,previous[0] if previous else None,counts)

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step==DONE:
            return d.c.instances._leave(f'dongping-estate:{d.instance}'.encode())
        packets = [*self.start(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        if step in GATES:
            area = self.areas[GATES[step]]
            sample = d._sample()
            if sample:
                x,y,z,layer = sample[0]
                # 屋顶与楼下的原区域都标为第0层，以原落点高程区分两者。
                if (layer==area['layer'] and contains_row(area,(x,y,z))
                        and (step!=DESCEND or abs(z-area['z'])<=600)):
                    self.advance()
            return packets
        if step in self.tracks:
            track = self.tracks[step]
            if self.started is None:
                self.started = d.clock()
            elapsed = d.clock()-self.started
            packets.extend(track.poll(elapsed))
            if elapsed>=max(times[-1] for times in track.times.values()):
                self.advance()
                self.started = None
            return packets
        if self.lines or self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return packets
        if step==MOVIE:
            return [*packets,*self.dialogue([(1,[self.cue(4233)]),(self.movie_seconds,[self.cue(4213)])])]
        world = d.c.npcs
        lines = LINES[step]
        if any(world.points[str(slot)]['actor'] not in world.visible for _,_,slot in lines if slot):
            return packets
        return [*packets,*self.dialogue([(delay,[self.cue(number,world.points[str(slot)]['actor'] if slot else 0)])
                                        for delay,number,slot in lines])]

    def leave(self):
        return [self.cue(2099)]


def reentry(step,stage):
    area = stage['areas']['300778' if step<=DESCEND else '300133']
    return area['x'],area['y'],area['layer']
