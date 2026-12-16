"""九华《进入内庄》，原事件12110。"""
from math import dist

from story_dialogue import SceneDialogue, SceneTracks


ARRIVE, GREET, FOLLOW, DOOR, MOVIE, SEEK, REPORT, DONE = range(8)
DOOR_POINT = (104262, 356296, 32716)
SEEK_POINT = (106299, 346543, 30829)
MOVIE_SECONDS = 127.5  # 最末条原字幕609从118.5秒起显示9秒。
GREETING = (
    (1.608,11476,984),(2.149,11479,984),(8.536,11495,984),(0,12940,984),
    (4.863,11535,984),(12.92,11539,987),(0,12944,987),(7.413,11543,984),
    (8.772,11547,987),(1.029,11551,988),(9.797,11555,984),(1.844,11559,985),
    (8.757,11563,984),(0,12903,984),(0.584,11567,987),(1.909,11571,986),
    (1.822,11575,985),(35.888,11579,984),(0,12908,984),(1.552,11583,985),
    (3.21,11587,988),(3,11592,0),
)


def reentry(step, stage):
    if step >= SEEK:
        return (*SEEK_POINT[:2], 0)
    if step >= DOOR:
        return (*DOOR_POINT[:2], 0)
    x,y,_,layer,*_ = stage['routes']['90197'][-1]
    return x,y,layer


class PeacockEstate(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_opening import SHARED_STAGES

        paths = SHARED_STAGES[str(spec.quest)]['routes']
        self.follow_point = paths['90199'][-1][:3]
        self.arrival = paths['90197'][-1][:3]
        self.tracks = {
            GREET: SceneTracks(dungeon, {slot:paths[group] for slot,group in (('984','90197'),('986','90198'),('987','90196'))}),
            FOLLOW: SceneTracks(dungeon, {'988':paths['90199']}),
            MOVIE: SceneTracks(dungeon, {slot:paths[group] for slot,group in (('1004','90200'),('1005','90201'),('1006','90202'))}),
            SEEK: SceneTracks(dungeon, {slot:paths[group] for slot,group in (('1011','90203'),('1009','90204'),('1010','90205'))}),
        }
        self.started = None
        self.panel = None
        world = dungeon.c.npcs
        for slot in ('984','985','986','987'):
            world.points[slot]['story_steps'] = range(ARRIVE, MOVIE + 1)
        world.points['988']['story_steps'] = range(ARRIVE, MOVIE + 1)
        world.points['1007']['story_steps'] = (DOOR, MOVIE)
        world.points['1008']['story_steps'] = (SEEK, REPORT, DONE)
        for slot in ('1009','1010','1011'):
            world.points[slot]['story_steps'] = (SEEK, REPORT)
        for step, track in self.tracks.items():
            if self.step > step:
                self.finish_track(track)

    def finish_track(self, track):
        world = self.d.c.npcs
        for slot, route in track.routes.items():
            x,y,z,layer,*_ = route[-1]
            world.points[slot].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))
            if slot in world.height_details:
                height = world.height_details[slot]
                height.update(physical_z=z,wire_z=round(z/height['z_factor']))
                world.heights[slot] = height['wire_z']

    def sync_panel(self):
        state = (1 + int(self.step >= FOLLOW) + int(self.step >= SEEK),
                 [int(self.step >= FOLLOW),int(self.step >= SEEK),int(self.step == DONE),*([0]*29)])
        if self.panel == state:
            return []
        previous,self.panel = self.panel,state
        return self._panel_packets(state[0],previous[0] if previous else None,state[1])

    def start(self):
        packets = self.sync_panel()
        if self.step == ARRIVE:
            packets.append(self.cue(11367))
        if self.step == DOOR:
            packets.append(self.cue(11662))
        return packets

    def advance(self):
        track = self.tracks.get(self.step)
        super().advance()
        if track:
            self.finish_track(track)
        self.started = None

    def near(self, point):
        sample = self.d._sample()
        return sample and sample[0][3] == 0 and dist(sample[0][:3],point) <= 1000

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        packets = self.sync_panel()
        step = self.step
        if step == DONE:
            return [*packets,*d.c.instances._leave(f'peacock-estate:{d.instance}'.encode())]
        if d.store.state.powers[0][0] <= 0:
            return packets
        world = d.c.npcs
        track = self.tracks.get(step)
        elapsed = 0
        if track and (step != GREET or self.next_line):
            if self.started is None:
                self.started = d.clock()
            elapsed = d.clock()-self.started
            packets.extend(track.poll(elapsed))
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.start()]
        if step == ARRIVE:
            if self.near(self.arrival):
                self.advance()
        elif step == GREET:
            actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in GREETING if slot}
            if set(actors.values()) <= world.visible:
                packets.extend(self.dialogue([(duration,[self.cue(code,actors.get(slot,0))])
                                              for duration,code,slot in GREETING]))
        elif step == FOLLOW:
            if elapsed >= max(times[-1] for times in track.times.values()) and self.near(self.follow_point):
                self.advance()
                packets.extend(self.start())
        elif step == DOOR:
            actor = world.points['988']['actor']
            if actor in world.visible and self.near(DOOR_POINT):
                packets.extend(self.dialogue([(0.5,[self.cue(12006)]),(3,[self.cue(11699)]),
                    (3,[self.cue(12018)]),(1.261,[self.cue(12021,actor)]),(1,[self.cue(11972)]),
                    (5,[self.cue(12028)]),(3,[self.cue(12033)]),(3,[self.cue(11778)]),(0.5,[self.cue(11804)])]))
        elif step == MOVIE:
            packets.extend(self.dialogue([(1,[self.cue(12321),self.cue(12888),self.cue(12895)]),
                                          (MOVIE_SECONDS,[self.cue(12326)]),(0.5,[self.cue(12341)])]))
        elif step == SEEK:
            actor = world.points['1008']['actor']
            if world.talking == actor and world.interaction_point(actor):
                self.advance()
        elif step == REPORT:
            actor = world.points['1008']['actor']
            if actor in world.visible:
                packets.extend(self.dialogue([(1.154,[self.cue(11799,actor)]),(17.64,[self.cue(12416,actor)]),
                    (5,[self.cue(12428)]),(7.898,[self.cue(12422,actor)]),(5,[self.cue(12878)])]))
        return packets

    def leave(self):
        return [self.cue(12854)]
