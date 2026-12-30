"""少林般若堂前，原事件18514的拜见、争辩与护送。"""
from math import dist

from identity_fishing_regions import contains_row
from story_dialogue import SceneDialogue, SceneTracks


MEET, RECOUNT, LU, LINGKU, CHENZHOU, LINGJING, DISPUTE, ORDERS, READY, ESCORT, ROOM, DONE = range(12)
AREAS = {
    MEET: dict(shape='AREA_SHAPE_CIRCLE',x=161045,y=232359,radius=300),
    DISPUTE: dict(shape='AREA_SHAPE_CIRCLE',x=159399,y=232368,radius=300),
    READY: dict(shape='AREA_SHAPE_CIRCLE',x=166824,y=235172,radius=300),
}
CONTACTS = {ORDERS:'17', ROOM:'15'}

# NPCQuestYell 使用原台词表 PopTime，自述使用原回调中的持续时间。
DIALOGUE = {
    MEET: ((0,649137,0),(14.096,649196,12),(8.026,649762,14),(8.02,649765,13),
           (2,649768,12),(0,650226,0),(4,649771,0),(2.954,649773,12),
           (4,649776,0),(4.656,649778,13)),
    RECOUNT: ((0,649899,0),(0,650233,0),(8,649792,0),(5.039,649795,13),(8,649799,0),
              (2,649802,14),(11,649806,0),(4.304,649809,13)),
    LU: ((3,649824,0),(0,650239,0),(2,649832,0),(10.026,649828,6),
         (0,650565,0),(3.286,649835,13)),
    LINGKU: ((8,649839,7),(9,649843,7),(2,649847,14)),
    CHENZHOU: ((6.33,649855,12),(6.736,649851,14),(4,650183,0)),
    LINGJING: ((4,650180,0),),
    DISPUTE: ((0,658360,0),(10.234,649966,7),(18.533001,649969,6),(7.286,649972,7),
              (10.757,650634,6),(5.581,649978,7),(3.45,649981,6),(0,650263,0),
              (7.64,649994,14),(0,658413,0),(3.039,650004,13),(8.613,650008,14)),
    ORDERS: ((8.778,650012,17),(1.537,650016,13),(14.042,650024,14),(3.758,650028,13),
             (6.426,650032,12),(6.874,650036,14),(11.498,650040,12),(4.912,650044,14),
             (0,650571,0),(4,650360,0),(0,650621,0)),
    READY: ((2,650507,0),(0,650501,0),(3.122,650510,25),(3.168,650553,16),(0,650524,0)),
    ROOM: ((4.17,650126,15),(2,650130,0),(15.674,650133,15),(2.925,650137,16),
           (9.869,650141,15),(4,650145,0),(5,650560,0)),
}


class ShendaoGuests(SceneDialogue):
    panel_slots = (1,3,4,5,6,7,9,16,13,14,15)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SCHOOLS

        self.panel_step = None
        self.tracks = None
        step = self.step
        stage = SCHOOLS[6]['stages'][str(spec.quest)]
        self.routes = {RECOUNT:stage['approach_routes'],DISPUTE:stage['debate_routes'],
                       ESCORT:stage['escort_routes']}
        points = dungeon.c.npcs.points
        for slot in ('6','7','8','9','10','11'):
            points[slot]['story_steps'] = range(MEET,ORDERS)
        for slot in ('12','13','14'):
            points[slot]['story_steps'] = range(MEET,READY)
        for slot in ('15','16'):
            points[slot]['story_steps'] = range(READY,DONE)
        points['17']['story_steps'] = (ORDERS,)
        points['25']['story_steps'] = (READY,)
        for movement in (RECOUNT,DISPUTE,ESCORT):
            if step > movement:
                for slot,route in self.routes[movement].items():
                    x,y,_,layer = route[-1][:4]
                    points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        return [*self._sync_panel(),self.cue(650612),self.cue(650616)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == DONE:
            return d.c.instances._leave(f'shaolin-guests:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            self.next_line = 0
            self.tracks = None
            return self._sync_panel()
        world = d.c.npcs
        if step in CONTACTS:
            actor = world.points[CONTACTS[step]]['actor']
            if world.talking != actor or not world.interaction_point(actor):
                return []
        if step in AREAS:
            if self.tracks is None:
                sample = world._refresh_native_position()
                if (not sample or sample['position'][3] != 0
                        or not contains_row(AREAS[step],sample['physical_position'])):
                    return []
        if step in self.routes:
            routes = self.routes[step]
            if self.tracks is None:
                if not {world.points[slot]['actor'] for slot in routes} <= world.visible:
                    return []
                if step == ESCORT:
                    sample = world._refresh_native_position()
                    if (not sample or sample['position'][3] != 0
                            or not contains_row(AREAS[READY],sample['physical_position'])):
                        return []
                self.tracks = SceneTracks(d,routes)
                self.started = d.clock()
            elapsed = d.clock()-self.started
            motion = self.tracks.poll(elapsed)
            if elapsed < max(times[-1] for times in self.tracks.times.values()):
                return motion
            if step == ESCORT:
                sample = world._refresh_native_position()
                if (not sample or sample['position'][3] != 0
                        or any(dist(sample['physical_position'],route[-1][:3]) >= 400 for route in routes.values())):
                    return motion
                self.advance()
                self.tracks = None
                return [*motion,*self._sync_panel()]
        else:
            motion = []
        lines = DIALOGUE[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values()) <= world.visible:
            return motion
        return [*motion,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in lines])]

    def leave(self):
        return [self.cue(cue) for cue in (650565,650524,650581,648909)]
