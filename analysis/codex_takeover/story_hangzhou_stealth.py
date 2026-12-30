"""财神阁《潜踪匿影》，原事件 18949。"""
from bisect import bisect_right
from math import cos, hypot, radians

from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks, WaveDialogue
from story_tianlei_dream import change_view, within


MEET, ROOF, ADVICE, BRIEFING, SNEAK, ARCHIVE, BOOK, LOCK, OPEN, LOOT, OUTRO, DONE = range(12)
LOCK_CONFIRM = 1012811305
PATROLS = {6:90006,7:90007,8:90008,9:90009,10:90011,11:90012,12:90010}
GATES = {MEET:'300009',ROOF:'300004',BRIEFING:'300005',ARCHIVE:'300006'}
LINES = {
    MEET:((8,794729,5),(4,794734,0),(11,794738,5),(0,798130,5),(2,794743,0),
          (2,794747,5),(0,798233,5),(4,794752,0),(5,794756,5),(0,798171,5),
          (0,769588,0),(2,794761,0),(0,798218,0),(0,794709,0)),
    ROOF:((0,789135,0),(7,792152,16),(0,798273,15),(0,794897,0),
          (10,792157,15),(0,798311,15),(9,799706,15),(3,792162,16),
          (0,798245,16),(.5,789155,0)),
    ADVICE:((3,792137,5),(0,798256,5),(1,792142,0),(4,792146,5),
            (0,798276,5),(0,798360,0)),
    BRIEFING:((2,794900,0),(2,794904,0),(.5,794918,0),(0,798305,0),
              (2,794928,0),(1,798253,5),(.5,794911,0)),
    ARCHIVE:((3,781897,0),(5,794500,0),(1,798286,0),(1,794547,0),(.5,798288,0)),
    OUTRO:((0,798341,0),(3,798345,0),(0,799698,0),(3,798318,0),
           (5,794624,0),(3,794147,0)),
}
MOVES = {MEET:{798218:{5:90020},794709:{5:90005}}, ROOF:{792162:{15:90016,16:90015}}}


def checkpoint(stage,step):
    if step < SNEAK:
        return stage['areas'][GATES.get(step,'300004')]
    if step==SNEAK:
        return stage['areas']['300005']
    if step==ARCHIVE:
        return stage['areas']['300006']
    if step==LOCK:
        return stage['areas']['300007']
    obj = stage['objects'][0 if step==BOOK else 1 if step==OPEN else 2]
    return dict(x=obj['position'][0],y=obj['position'][1],layer=obj['layer'])


class HangzhouStealth(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.objects = dict(zip((BOOK,OPEN,LOOT),(StoryObject(**obj) for obj in self.stage['objects']),strict=True))
        self.patrols = {}
        self.patrol_at = None
        self.sight = cos(radians(self.stage['sight']['front_angle']/2))
        points = dungeon.c.npcs.points
        points['5']['story_steps'] = range(BRIEFING+1)
        points['15']['story_steps'] = (ROOF,)
        points['16']['story_steps'] = (ROOF,)
        points['13']['story_steps'] = (LOCK,)
        for slot,path in PATROLS.items():
            key = str(slot)
            points[key]['story_steps'] = (SNEAK,)
            route = self.stage['tracks'][str(path)]
            self.patrols[key] = SceneTracks(dungeon,{key:route+route[-2::-1]})
        if self.step in (ROOF,ADVICE,BRIEFING):
            x,y,z,layer,*_ = self.stage['tracks']['90005'][-1]
            points['5'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def message(self,text):
        return build_system_chat('【潜踪匿影】'+text,server_time=int(self.d.store.wall_clock()))

    def hint(self):
        name = {MEET:'往前查看财神阁内的动静',ROOF:'上屋顶偷听',BRIEFING:'到屋檐下与秦妙手会合',
                SNEAK:'避开守卫，前往存放铁积木的密室',BOOK:'阅读文书簿籍',
                LOCK:'依字条解开箱锁',OPEN:'打开箱子',LOOT:'拾取三块铁积木'}.get(self.step)
        if name is None:
            return []
        p = self.stage['areas']['300006'] if self.step==SNEAK else checkpoint(self.stage,self.step)
        return [self.message(f"{name}（{round(p['x']/100)}，{round(p['y']/100)}）。")]

    def start(self):
        return [*self._panel_packets(None,None,[0]*32),self.cue(793985),self.cue(793990),*self.hint()]

    def collection_finished(self,step):
        if step==BOOK:
            return [self.cue(794888),self.cue(798324),*self.hint()]
        return self.hint()

    def choose_lock(self,req):
        d = self.d
        world = d.c.npcs
        actor = req['npc']
        point = world.interaction_point(actor)
        if (self.step!=LOCK or d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0
                or req['params'] or world.talking!=actor or not point
                or (point['instance_id'],point['template_id'])!=(13,10128113)):
            return [build_npc_function_response(actor,LOCK_CONFIRM,error=-1)]
        self.advance()
        return [build_npc_function_response(actor,LOCK_CONFIRM,error=0),build_npc_leave_talk(actor),
                self.cue(798333),*self.hint()]

    def sneak(self):
        d = self.d
        now = d.clock()
        if self.patrol_at is None:
            self.patrol_at = now
        sample = d._sample()
        packets = []
        for slot,track in self.patrols.items():
            times = track.times[slot]
            elapsed = (now-self.patrol_at) % times[-1]
            packets.extend(track.poll(elapsed))
            if sample is None:
                continue
            point = d.c.npcs.points[slot]
            x,y,_,layer = sample[0]
            if layer!=point['layer']:
                continue
            leg = bisect_right(times,elapsed)-1
            a,b = track.routes[slot][leg:leg+2]
            dx,dy = x-point['x'],y-point['y']
            fx,fy = b[0]-a[0],b[1]-a[1]
            distance = hypot(dx,dy)
            forward = dx*fx+dy*fy >= distance*hypot(fx,fy)*self.sight
            limit = self.stage['sight']['front_range' if forward else 'rear_range']
            if distance<=limit:
                return [self.message('被守卫发现了，回到廊下再试。'),
                        *change_view(d,checkpoint(self.stage,SNEAK),self.cue(798305),(self.cue(699289),))]
        if sample is not None and within(self.stage['areas']['300006'],sample[0]):
            self.advance()
        return packets

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'hangzhou-stealth:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return self.cancel()
        if self.next_line:
            deadline = self.next_line
            due = self.play_due()
            if due is not None:
                return due
            self.next_line = deadline
            self.advance()
            self.next_line = 0
            return self.hint()
        if step in self.objects:
            return self.collect()
        if step==LOCK:
            return []
        if step==SNEAK:
            return self.sneak()
        if step in GATES:
            sample = d._sample()
            if sample is None or not within(checkpoint(self.stage,step),sample[0]):
                return []
        return self.begin_lines(LINES[step],MOVES.get(step,{}))

    def leave(self):
        return [*CollectingDialogue.leave(self),self.cue(699289)]
