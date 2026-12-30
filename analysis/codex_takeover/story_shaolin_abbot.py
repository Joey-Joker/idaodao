"""少林《方丈出关》原事件18536。"""
from identity_fishing_regions import contains_row
from story_dialogue import SceneDialogue, SceneTracks


HISTORY, BLOOD, DISCIPLE, DONE = range(7,11)
HALL = dict(shape='AREA_SHAPE_CIRCLE',x=173261,y=232347,radius=300)
LINES = {
    HISTORY: ((12.5,670444,9),(8.5,670448,9),(13.5,670452,9),(12.5,670456,9),
              (15,670460,9),(2.6,670464,7),(11.5,670469,7),(12.5,670473,7),(2,670480,5),
              (9.5,670485,7),(9.5,670489,7),(9.5,670493,7),(9.5,670497,7),(2,670504,8),
              (9.5,670509,7),(8.5,670513,7),(2,670517,5),(2,670520,8),(6.5,670524,7),
              (8.5,670528,7),(2,670532,5),(2,670535,8)),
    BLOOD: ((0,670542,0),(0,670551,0),(2.5,670556,10),(0,670578,0),(7.5,670583,12),
            (7.5,670588,13),(7.5,670592,13),(3,670597,0),(8.5,670600,14),
            (8.5,670604,14),(8.5,670608,14),(3,670612,7)),
    DISCIPLE: ((0,670619,0),(3,670622,11),(0,670626,0),(3,670631,7),(6,670635,11),
               (3,670639,0),(5,670644,0),(8,670647,12),(3,670652,0),
               (7.5,657686,7),(7.5,670321,7),(5.5,670325,7),(2,657690,12),
               (2,657693,13),(2,657728,14),(3,657734,0),(5,670330,0)),
}


class AbbotReturns(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SCHOOLS

        stage = SCHOOLS[6]['stages'][str(spec.quest)]
        room = dungeon.c.npcs.points
        for slot in ('10','12','13','14'):
            room[slot]['story_steps'] = (BLOOD,DISCIPLE)
        room['11']['story_steps'] = (DISCIPLE,)
        room['5']['story_steps'] = room['8']['story_steps'] = (HISTORY,BLOOD)
        previous = stage['overlook_tracks']
        arrivals = stage['arrival_tracks']
        if self.step>HISTORY:
            for slot,path in previous.items():
                x,y,_,layer = path[-1][:4]
                room[slot].update(x=x,y=y,layer=layer)
        if self.step>BLOOD:
            for slot,path in arrivals.items():
                if slot=='11':
                    continue
                x,y,_,layer = path[-1][:4]
                room[slot].update(x=x,y=y,layer=layer)
        self.routes = {HISTORY:previous,
                       BLOOD:{**stage['departure_tracks'],**{s:p for s,p in arrivals.items() if s!='11'}},
                       DISCIPLE:{'11':arrivals['11']}}
        self.walk = None
        self.panel = None

    def sync_panel(self):
        step = self.step
        section = 1 if step == HISTORY else 2
        counts = [0]*32
        for slot,completed in ((3,BLOOD),(4,DISCIPLE),(5,DONE)):
            counts[slot-1] = int(step>=completed)
        current = section,counts
        if current == self.panel:
            return []
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        self.panel = current
        return packets

    def start(self):
        return [*self.sync_panel(),self.cue(657451),self.cue(657446)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0] <= 0:
            return []
        step = self.step
        if step == DONE:
            return d.c.instances._leave(f'shaolin-abbot:{d.instance}'.encode())
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            self.next_line = 0
            self.walk = None
            return self.sync_panel()
        world = d.c.npcs
        routes = self.routes[step]
        if self.walk is None:
            sample = world._refresh_native_position()
            if (not sample or sample['position'][3]!=0 or not contains_row(HALL,sample['physical_position'])
                    or not {world.points[s]['actor'] for s in routes} <= world.visible):
                return []
            self.walk = SceneTracks(d,routes)
            self.started = d.clock()
        elapsed = d.clock()-self.started
        motion = self.walk.poll(elapsed)
        if elapsed < max(t[-1] for t in self.walk.times.values()):
            return motion
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values()) <= world.visible:
            return motion
        return [*motion,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                        for duration,cue,slot in lines])]

    def leave(self):
        return [self.cue(648909)]
