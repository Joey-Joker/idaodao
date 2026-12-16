"""少林《夜访空寺》，原事件18515。"""
from bisect import bisect_right
from math import atan2, cos, dist, sin

from identity_fishing_regions import contains_row
from native_air_fact import project
from npc_protocol import build_npc_leave
from skill_movement_protocol import MovePoint, build_big_jump_path
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks


MEET, CROSS, WATCH, PLAN, CLIMB, WINDOW, INSIDE = range(7)
BOOKS, BOOKS_LINE, NOTES, NOTES_LINE, JAR, JAR_LINE, TRACK, FINAL, DONE = range(7,16)

# 原 AreaCfg 第0层的会合、窥探、商议、侧窗和避让区，第1层的阁内入口。
STOPS = {
    MEET: (121898,144554,0),
    WATCH: (145830,156779,0),
    PLAN: (145851,155523,0),
    WINDOW: (151821,152751,0),
    INSIDE: (155223,152725,1),
}
HIDING = (145062,155950,0)
CLIMB_START = (146183,154937,51315)
CLIMB_LANDING = (151821,152751,53183)
GUARDS = ('3','4','5','6','7','8','9','11','12')

# 原回调对白时间取脚本及台词表。NPC气泡中的参数用当前位面演员RID。
LINES = {
    MEET: ((5,649154,0),(0,658171,0),(4,658166,0),(4,658177,0),
           (3,658186,2),(0,658180,0)),
    WATCH: ((0,649585,0),(4,649591,0),(2,649595,0),(0,649603,0),(2,649714,0)),
    PLAN: ((0,649675,0),(4,649191,0),(0,649681,0)),
    WINDOW: ((0,649651,0),(4,649647,0),(0,649657,0),(4,649643,0)),
    INSIDE: ((0,649724,0),(0,649698,0),(4,649225,0),(0,658299,0)),
    BOOKS_LINE: ((4,658224,0),),
    NOTES_LINE: ((4,658268,0),),
    FINAL: ((4,649544,0),(8,649547,15),(4,649551,0),(3,658523,0),
            (2,658525,15),(5,649566,0)),
}
CHECKPOINTS = (
    (3,CROSS),(4,WATCH),(5,PLAN),(7,CLIMB),(9,WINDOW),(10,INSIDE),
    (11,BOOKS),(13,BOOKS_LINE),(15,NOTES_LINE),(17,JAR_LINE),(20,DONE),
)
SECTIONS = (MEET,CROSS,WATCH,PLAN,CLIMB,WINDOW,INSIDE,BOOKS,NOTES,JAR,TRACK)


def in_area(sample, area):
    x,y,layer = area
    return sample['position'][3] == layer and contains_row(
        dict(shape='AREA_SHAPE_CIRCLE',x=x,y=y,radius=300),sample['physical_position'])


class NightVisit(CollectingDialogue):
    objects = {
        BOOKS: StoryObject(40009,12000012,'散落的经书',(156766,154851,52527),270,900202,3000,200,layer=1),
        NOTES: StoryObject(40014,12000014,'经书碎片',(155069,155302,52527),270,900202,3000,200,layer=1),
        JAR: StoryObject(40015,12000015,'被翻乱的药罐',(155008,155948,52527),270,900202,3000,200,layer=1),
        TRACK: StoryObject(40012,12000013,'特殊的打斗痕迹',(153744,156719,50721),270,900201,1000,200),
    }

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SCHOOLS

        stage = SCHOOLS[6]['stages'][str(spec.quest)]
        self.crossing = stage['crossing']
        self.guided_walk = SceneTracks(dungeon,{'15':stage['guide_walk']})
        self.guide_start = None
        self.patrols = {
            slot:SceneTracks(dungeon,{slot:route+route[-2::-1]})
            for slot,route in stage['patrol'].items()
        }
        self.patrol_start = dungeon.clock()
        self.jump_started = self.detected = False
        self.panel = None
        world = dungeon.c.npcs
        world.points['2']['story_steps'] = (MEET,CROSS)
        world.points['14']['story_steps'] = range(WATCH,WINDOW)
        world.points['15']['story_steps'] = range(WINDOW,DONE)
        if self.step >= BOOKS:
            self.place_guide(-1 if self.step >= TRACK else 0)

    def sync_panel(self):
        step = self.step
        section = bisect_right(SECTIONS,step)
        counts = [0]*32
        for slot,when in CHECKPOINTS:
            counts[slot-1] = int(step>=when)
        current = section,counts
        if self.panel == current:
            return []
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        self.panel = current
        return packets

    def start(self):
        return [*self.sync_panel(),self.cue(649128),self.cue(649320)]

    def patrol(self):
        elapsed = self.d.clock()-self.patrol_start
        packets = []
        headings = {}
        for slot,track in self.patrols.items():
            times = track.times[slot]
            phase = elapsed % times[-1]
            packets.extend(track.poll(phase))
            leg = bisect_right(times,phase)-1
            start,end = track.routes[slot][leg:leg+2]
            headings[slot] = atan2(end[1]-start[1],end[0]-start[0])
        return packets,headings

    def spotted(self,sample,headings):
        world = self.d.c.npcs
        x,y,z = sample['physical_position']
        layer = sample['position'][3]
        for slot in GUARDS:
            guard = world.points[slot]
            if guard['actor'] not in world.visible or layer != guard['layer']:
                continue
            height = world.height_details[slot]['physical_z']
            dx,dy = x-guard['x'],y-guard['y']
            heading = headings.get(slot,guard['heading'])
            # 原武僧模板20130070前方警戒800，背面500。
            front = dx*cos(heading)+dy*sin(heading) >= 0
            if dist((dx,dy,z-height),(0,0,0)) <= (800 if front else 500):
                return True
        return False

    def jump(self,sample,step):
        d = self.d
        scope = d.mall.actor,d.context['map_id'],d.scene,d.instance
        air = project({'scope':scope},sample).get('original_native_is_air')
        position = sample['physical_position']
        layer = sample['position'][3]
        start = self.crossing[0][:3] if step == CROSS else CLIMB_START
        if dist(position,start) <= 1000 and (layer==0 if step==CROSS else layer in (0,1)):
            if air is False:
                self.jump_started = False
            if air is True and not self.jump_started:
                self.jump_started = True
                if step == CROSS:
                    scale = sample['z_factor']
                    route = [MovePoint(*sample['position']),*(MovePoint(x,y,round(z/scale),floor)
                              for x,y,z,floor in self.crossing[1:])]
                    aim = atan2(route[-1].y-route[0].y,route[-1].x-route[0].x)
                    return [build_big_jump_path(d.mall.actor,route,aim,move_type=0,direction_sync=1)]
        landing = self.crossing[-1][:3] if step == CROSS else CLIMB_LANDING
        radius = 1000 if step == CROSS else 300
        if self.jump_started and air is False and layer == 0 and dist(position,landing) <= radius:
            self.advance()
            self.jump_started = False
            return [*self.sync_panel(),*([self.cue(658476)] if step==CROSS else [])]
        return []

    def place_guide(self,endpoint):
        world = self.d.c.npcs
        point = world.points['15']
        x,y,_,layer = self.guided_walk.routes['15'][endpoint][:4]
        point.update(x=x,y=y,layer=layer)
        world.heights.pop('15',None)
        world.height_details.pop('15',None)
        actor = point['actor']
        if actor in world.visible:
            world.visible.remove(actor)
            return [build_npc_leave(actor)]
        return []

    def collection_finished(self,step):
        return self.sync_panel()

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == DONE:
            return d.c.instances._leave(f'shaolin-night:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return self.cancel()
        world = d.c.npcs
        motion,headings = self.patrol() if WATCH <= step <= INSIDE else ([],{})
        sample = world._refresh_native_position()
        if WATCH <= step <= INSIDE:
            if not sample:
                return motion
            if self.spotted(sample,headings):
                if not self.detected:
                    self.detected = True
                    self.jump_started = False
                    return [*motion,self.cue(651464),self.cue(651469),self.cue(658520)]
                return motion
            if self.detected:
                if not in_area(sample,HIDING):
                    return motion
                self.detected = False
                motion.append(self.cue(658506))
        if step == JAR_LINE:
            if self.guide_start is None:
                self.guide_start = d.clock()
                duration = self.guided_walk.times['15'][-1]
                return [*self.guided_walk.poll(0),*self.dialogue((
                    (max(duration,4),[self.cue(658283)]),(4,[self.cue(658293)])))]
            motion.extend(self.guided_walk.poll(d.clock()-self.guide_start))
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*motion,*due]
            self.advance()
            self.next_line = 0
            if step == INSIDE:
                motion.extend(self.place_guide(0))
            return [*motion,*self.sync_panel()]
        if step in self.objects:
            return self.collect()
        if step in (CROSS,CLIMB):
            return [*motion,*self.jump(sample,step)] if sample else motion
        if step in STOPS and (not sample or not in_area(sample,STOPS[step])):
            return motion
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values()) <= world.visible:
            return motion
        return [*motion,*self.dialogue([(seconds,[self.cue(cue,actors.get(slot,0))])
                                       for seconds,cue,slot in lines])]

    def leave(self):
        return [*super().leave(),*(self.cue(cue) for cue in (658180,658299,658506,658248,648909))]
